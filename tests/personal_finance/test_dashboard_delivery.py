"""Offline tests of Telegram PNG uploads and Finance delivery sequencing."""

import json
import logging
from base64 import b64decode
from collections.abc import Iterator
from datetime import timedelta
from pathlib import Path
from unittest.mock import Mock, patch

import pytest
from requests import Response
from requests.exceptions import ReadTimeout

from personal_finance.application import (
    DashboardRenderingStatus,
    FinanceRunStatus,
    MediaDeliveryStatus,
    PersonalFinanceApplicationService,
)
from personal_finance.dashboards import DashboardKind, DashboardRenderer
from personal_finance.delivery import PersonalFinanceTelegramDelivery
from personal_finance.history.observation_factory import create_daily_observations
from personal_finance.history.repository import (
    MarketHistoryStorageError,
    SQLiteMarketObservationRepository,
)
from telegram.transport import TelegramPhoto, TelegramTransport
from tests.personal_finance.test_market_history import (
    COLLECTED_AT,
    REPORT_DATE,
    _rates,
    _ratio_result,
)
from tests.test_telegram_transport import _response

PNG = b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0"
    "lEQVR42mP8/x8AAwMCAO+jfWQAAAAASUVORK5CYII="
)
TOKEN = "synthetic-media-token"
CHAT = "-100000002"


def _photos(count: int) -> tuple[TelegramPhoto, ...]:
    return tuple(
        TelegramPhoto(f"photo-{i}.png", PNG, f"Caption {i}") for i in range(count)
    )


def _message(i: int = 1) -> dict[str, object]:
    return {"message_id": i, "photo": [{"file_id": str(i), "width": 1, "height": 1}]}


@pytest.fixture
def media_post() -> Iterator[Mock]:
    with patch("telegram.transport.requests.Session.post", autospec=True) as post:
        yield post


def test_single_photo_uses_explicit_destination_and_multipart(media_post: Mock) -> None:
    media_post.return_value = _response({"ok": True, "result": _message()})
    photo = _photos(1)[0]
    assert TelegramTransport(TOKEN).send_photo(f" {CHAT} ", photo)
    session, url = media_post.call_args.args
    assert (
        url.endswith("/sendPhoto")
        and session.verify is True
        and session.trust_env is False
    )
    assert media_post.call_args.kwargs == {
        "data": {"chat_id": CHAT, "caption": photo.caption},
        "files": {"photo": (photo.filename, PNG, "image/png")},
        "timeout": 10.0,
        "allow_redirects": False,
    }
    media_post.assert_called_once()


@pytest.mark.parametrize("size", (2, 3))
def test_album_uses_ordered_json_attachment_references(
    media_post: Mock, size: int
) -> None:
    media_post.return_value = _response(
        {"ok": True, "result": [_message(i) for i in range(size)]}
    )
    assert TelegramTransport(TOKEN).send_media_group(CHAT, _photos(size))
    req = media_post.call_args
    assert (
        req.args[1].endswith("/sendMediaGroup")
        and req.kwargs["data"]["chat_id"] == CHAT
    )
    assert json.loads(req.kwargs["data"]["media"]) == [
        {"type": "photo", "media": f"attach://photo{i}", "caption": f"Caption {i}"}
        for i in range(size)
    ]
    assert req.kwargs["files"] == {
        f"photo{i}": (f"photo-{i}.png", PNG, "image/png") for i in range(size)
    }
    media_post.assert_called_once()


@pytest.mark.parametrize(
    ("response", "album"),
    [
        (_response({}, 500), False),
        (_response({"ok": False, "description": "synthetic secret"}), True),
        (_response({"ok": True, "result": {"message_id": True}}), False),
        (_response({"ok": True, "result": [_message()]}), True),
        (_response({"ok": True, "result": [_message(), "malformed"]}), True),
        (_response({"ok": True, "result": [_message(), _message()]}), False),
    ],
)
def test_media_failure_is_sanitized_and_never_retried(
    media_post: Mock, caplog: pytest.LogCaptureFixture, response: Response, album: bool
) -> None:
    media_post.return_value = response
    transport = TelegramTransport(TOKEN)
    sent = (
        transport.send_media_group(CHAT, _photos(2))
        if album
        else transport.send_photo(CHAT, _photos(1)[0])
    )
    assert not sent
    assert "synthetic secret" not in caplog.text and TOKEN not in caplog.text
    media_post.assert_called_once()


def test_ambiguous_album_timeout_filters_url_and_never_retries(
    media_post: Mock, caplog: pytest.LogCaptureFixture
) -> None:
    logger = logging.getLogger("urllib3.connectionpool")

    def timeout(*args: object, **kwargs: object) -> Response:
        logger.debug("POST /bot%s/sendMediaGroup", TOKEN)
        raise ReadTimeout(f"synthetic details /bot{TOKEN}/sendMediaGroup")

    media_post.side_effect = timeout
    with caplog.at_level(logging.DEBUG, logger=logger.name):
        assert not TelegramTransport(TOKEN).send_media_group(CHAT, _photos(2))
    assert "timed out" in caplog.text and TOKEN not in caplog.text
    media_post.assert_called_once()


def test_png_limits_and_album_cardinality(media_post: Mock) -> None:
    with pytest.raises(ValueError, match="PNG"):
        TelegramPhoto("photo.png", b"invalid")
    with pytest.raises(ValueError, match="dimensions"):
        TelegramPhoto("too-wide.png", PNG[:16] + (10_000).to_bytes(4, "big") + PNG[20:])
    with pytest.raises(ValueError, match="2 to 10"):
        TelegramTransport(TOKEN).send_media_group(CHAT, _photos(1))
    media_post.assert_not_called()


@pytest.mark.parametrize(
    (
        "images",
        "failed_chart",
        "text_ok",
        "media_ok",
        "status",
        "rendering",
        "delivery",
    ),
    [
        (
            3,
            False,
            True,
            True,
            FinanceRunStatus.SUCCESS,
            DashboardRenderingStatus.RENDERED,
            MediaDeliveryStatus.SENT,
        ),
        (
            2,
            False,
            True,
            True,
            FinanceRunStatus.SUCCESS,
            DashboardRenderingStatus.RENDERED,
            MediaDeliveryStatus.SENT,
        ),
        (
            1,
            False,
            True,
            True,
            FinanceRunStatus.SUCCESS,
            DashboardRenderingStatus.RENDERED,
            MediaDeliveryStatus.SENT,
        ),
        (
            0,
            False,
            True,
            True,
            FinanceRunStatus.SUCCESS,
            DashboardRenderingStatus.INSUFFICIENT_HISTORY,
            MediaDeliveryStatus.NOT_ATTEMPTED,
        ),
        (
            2,
            True,
            True,
            True,
            FinanceRunStatus.DEGRADED,
            DashboardRenderingStatus.PARTIAL,
            MediaDeliveryStatus.SENT,
        ),
        (
            0,
            True,
            True,
            True,
            FinanceRunStatus.DEGRADED,
            DashboardRenderingStatus.FAILED,
            MediaDeliveryStatus.NOT_ATTEMPTED,
        ),
        (
            3,
            False,
            False,
            True,
            FinanceRunStatus.FAILED,
            DashboardRenderingStatus.RENDERED,
            MediaDeliveryStatus.NOT_ATTEMPTED,
        ),
        (
            3,
            False,
            True,
            False,
            FinanceRunStatus.DEGRADED,
            DashboardRenderingStatus.RENDERED,
            MediaDeliveryStatus.FAILED,
        ),
        (
            1,
            False,
            True,
            False,
            FinanceRunStatus.DEGRADED,
            DashboardRenderingStatus.RENDERED,
            MediaDeliveryStatus.FAILED,
        ),
    ],
)
def test_finance_sends_text_first_and_records_partial_outcomes(
    images: int,
    failed_chart: bool,
    text_ok: bool,
    media_ok: bool,
    status: FinanceRunStatus,
    rendering: DashboardRenderingStatus,
    delivery: MediaDeliveryStatus,
    media_post: Mock,
) -> None:
    feature = Mock()
    feature.evaluate.return_value = _ratio_result()
    repo = Mock(spec=SQLiteMarketObservationRepository)
    repo.list_observations.return_value = ()
    renderer = Mock(spec=DashboardRenderer)
    renderer.render.side_effect = [
        (
            ValueError("synthetic render failure")
            if failed_chart and i == 0
            else PNG if i < images + int(failed_chart) else None
        )
        for i in range(3)
    ]
    media_post.side_effect = [
        _response({"ok": text_ok}),
        _response(
            {
                "ok": media_ok,
                "result": (
                    _message() if images == 1 else [_message(i) for i in range(images)]
                ),
            }
        ),
    ]
    app = PersonalFinanceApplicationService(
        gold_silver_ratio_feature=feature,
        delivery=PersonalFinanceTelegramDelivery(
            TelegramTransport(TOKEN), chat_id=CHAT
        ),
        observation_repository=repo,
        dashboard_renderer=renderer,
        clock=lambda: COLLECTED_AT,
    )
    result = app.run(REPORT_DATE)
    assert result.status is status
    assert result.dashboard_rendering_status is rendering
    assert result.media_delivery_status is delivery
    posts = media_post.call_args_list
    assert posts[0].args[1].endswith("/sendMessage")
    assert "Gold: $3,780.67" in posts[0].kwargs["data"]["text"]
    assert posts[0].kwargs["data"]["chat_id"] == CHAT
    if text_ok and images:
        assert len(posts) == 2 and posts[1].kwargs["data"]["chat_id"] == CHAT
        assert (
            posts[1]
            .args[1]
            .endswith("/sendPhoto" if images == 1 else "/sendMediaGroup")
        )
        filenames = [file[0] for file in posts[1].kwargs["files"].values()]
        expected_kinds = tuple(DashboardKind)[
            int(failed_chart) : images + int(failed_chart)
        ]
        assert filenames == [f"{kind.value}.png" for kind in expected_kinds]
    else:
        assert len(posts) == 1


@pytest.mark.parametrize("failed_method", ["save", "list_observations"])
def test_history_failure_does_not_attempt_media(
    failed_method: str, media_post: Mock
) -> None:
    repo = Mock(spec=SQLiteMarketObservationRepository)
    getattr(repo, failed_method).side_effect = MarketHistoryStorageError("synthetic")
    renderer = Mock(spec=DashboardRenderer)
    feature = Mock()
    feature.evaluate.return_value = _ratio_result()
    media_post.return_value = _response({"ok": True})
    app = PersonalFinanceApplicationService(
        gold_silver_ratio_feature=feature,
        observation_repository=repo,
        dashboard_renderer=renderer,
        delivery=PersonalFinanceTelegramDelivery(
            TelegramTransport(TOKEN), chat_id=CHAT
        ),
        clock=lambda: COLLECTED_AT,
    )
    result = app.run(REPORT_DATE)
    assert result.status is FinanceRunStatus.SUCCESS
    assert (
        result.dashboard_rendering_status
        is DashboardRenderingStatus.HISTORY_UNAVAILABLE
    )
    renderer.render.assert_not_called()
    media_post.assert_called_once()


def test_sqlite_history_renders_real_album_without_retrieving_missing_live_rate(
    tmp_path: Path, media_post: Mock
) -> None:
    repo = SQLiteMarketObservationRepository(
        tmp_path / "data" / "history.db", repository_root=tmp_path / "checkout"
    )
    prior_day = REPORT_DATE - timedelta(days=1)
    prior_time = COLLECTED_AT - timedelta(days=1)
    prior = _ratio_result()
    baseline = prior.ratio
    from dataclasses import replace

    earlier = replace(
        prior,
        ratio=replace(
            baseline,
            calculated_at=prior_time,
            gold=replace(baseline.gold, timestamp=prior_time),
            silver=replace(baseline.silver, timestamp=prior_time),
        ),
    )
    usd, eur = _rates()
    repo.save(create_daily_observations(prior_day, prior_time, earlier, usd, eur))
    feature = Mock()
    feature.evaluate.return_value = prior
    rates = Mock()
    from personal_finance.currency.provider import CurrencyRateError

    rates.get_rate.side_effect = [
        replace(usd, effective_date=REPORT_DATE, rate=usd.rate + 1),
        CurrencyRateError("synthetic unavailable"),
    ]
    media_post.side_effect = [
        _response({"ok": True}),
        _response({"ok": True, "result": [_message(i) for i in (1, 2, 3)]}),
    ]
    app = PersonalFinanceApplicationService(
        gold_silver_ratio_feature=feature,
        currency_rate_provider=rates,
        observation_repository=repo,
        dashboard_renderer=DashboardRenderer(),
        delivery=PersonalFinanceTelegramDelivery(
            TelegramTransport(TOKEN), chat_id=CHAT
        ),
        clock=lambda: COLLECTED_AT,
    )
    result = app.run(REPORT_DATE)
    assert result.status is FinanceRunStatus.SUCCESS
    assert result.media_delivery_status is MediaDeliveryStatus.SENT
    assert "EUR/INR: Unavailable" in media_post.call_args_list[0].kwargs["data"]["text"]
    assert all(
        data[1].startswith(PNG[:8])
        for data in media_post.call_args.kwargs["files"].values()
    )
