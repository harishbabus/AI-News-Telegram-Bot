from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import cast
from unittest.mock import Mock, call, patch

import pytest

from personal_finance.commodities.feature import (
    AcceptedGoldSilverRatio,
    RejectedGoldSilverRatio,
)
from personal_finance.commodities.freshness import (
    QuoteFreshnessAssessment,
    QuoteFreshnessIssue,
)
from personal_finance.commodities.models import (
    CommodityPrice,
    CommoditySymbol,
    GoldSilverRatio,
)
from personal_finance.commodities.result_formatter import (
    format_gold_silver_ratio_result,
)
from personal_finance.delivery import PersonalFinanceTelegramDelivery
from personal_finance.report import compose_personal_finance_report
from personal_finance.settings import (
    PersonalFinanceConfigurationError,
    load_personal_finance_settings,
)
from telegram.transport import TelegramTransport
from tests.types import ArticleFactory

FINANCE_DESTINATION = "-100000001"
NEWS_DESTINATION = "-100000002"
TOKEN = "synthetic-shared-delivery-token"


@pytest.fixture
def finance_env() -> dict[str, str]:
    return {
        "BOT_TOKEN": TOKEN,
        "PERSONAL_FINANCE_CHAT_ID": FINANCE_DESTINATION,
        "FINANCE_GOLD_SILVER_MAX_QUOTE_AGE_SECONDS": "60",
        "FINANCE_GOLD_SILVER_MAX_TIMESTAMP_SKEW_SECONDS": "0",
        "FINANCE_GOLD_SILVER_MAX_FUTURE_TOLERANCE_SECONDS": "0",
    }


@pytest.mark.parametrize("destination", [FINANCE_DESTINATION, "@synthetic_finance"])
@pytest.mark.parametrize("accepted", [True, False])
def test_valid_report_is_sent_once_and_returns_transport_result(
    destination: str, accepted: bool
) -> None:
    transport = Mock(spec=TelegramTransport)
    transport.send_message.return_value = accepted
    delivery = PersonalFinanceTelegramDelivery(transport, chat_id=f" {destination} ")
    report = " COMMODITIES 🪙\n\n  Gold: <$0.01 & details\n"
    transport.send_message.assert_not_called()
    assert destination not in repr(delivery)

    assert delivery.send_report(report) is accepted

    transport.send_message.assert_called_once_with(
        chat_id=destination, message=report, parse_mode=None
    )


@pytest.mark.parametrize("destination", [None, "", " \t\n", 123])
def test_invalid_destination_fails_before_delivery(destination: object) -> None:
    transport = Mock(spec=TelegramTransport)
    with pytest.raises(ValueError, match="Telegram destination"):
        PersonalFinanceTelegramDelivery(transport, chat_id=cast(str, destination))
    transport.send_message.assert_not_called()


def test_no_public_destination_override() -> None:
    transport = Mock(spec=TelegramTransport)
    delivery = PersonalFinanceTelegramDelivery(transport, chat_id=FINANCE_DESTINATION)
    with pytest.raises(TypeError, match="chat_id"):
        delivery.send_report("Report", chat_id=NEWS_DESTINATION)  # type: ignore[call-arg]
    transport.send_message.assert_not_called()


@pytest.mark.parametrize(
    ("report", "error", "description"),
    [
        ("", ValueError, "nonblank"),
        (" \t\n", ValueError, "nonblank"),
        (None, TypeError, "string"),
        ("x" * 4001, ValueError, "4000 UTF-16 units"),
        ("x" * 3999 + "🪙", ValueError, "4000 UTF-16 units"),
        ("x\ud800", ValueError, "valid Unicode"),
    ],
    ids=[
        "empty",
        "blank",
        "non-string",
        "bmp-over",
        "supplementary-over",
        "invalid-unicode",
    ],
)
def test_invalid_report_does_not_invoke_transport(
    report: object, error: type[Exception], description: str
) -> None:
    transport = Mock(spec=TelegramTransport)
    delivery = PersonalFinanceTelegramDelivery(transport, chat_id=FINANCE_DESTINATION)
    with pytest.raises(error, match=description):
        delivery.send_report(cast(str, report))
    transport.send_message.assert_not_called()


@pytest.mark.parametrize(
    "report",
    ["x" * 4000, "x" * 3998 + "🪙", "🪙" * 2000],
    ids=["bmp", "mixed", "supplementary"],
)
def test_exact_message_limit_is_inclusive(report: str) -> None:
    transport = Mock(spec=TelegramTransport)
    transport.send_message.return_value = True
    delivery = PersonalFinanceTelegramDelivery(transport, chat_id=FINANCE_DESTINATION)

    assert delivery.send_report(report) is True
    transport.send_message.assert_called_once_with(
        chat_id=FINANCE_DESTINATION, message=report, parse_mode=None
    )


def test_bound_instances_share_transport_without_destination_leakage() -> None:
    transport = Mock(spec=TelegramTransport)
    transport.send_message.side_effect = [False, True, True]
    finance = PersonalFinanceTelegramDelivery(transport, chat_id=FINANCE_DESTINATION)
    other = PersonalFinanceTelegramDelivery(transport, chat_id="@synthetic_other")
    with patch.dict(
        "os.environ",
        {"CHAT_ID": NEWS_DESTINATION, "PERSONAL_FINANCE_CHAT_ID": NEWS_DESTINATION},
    ):
        assert finance.send_report("Failed report") is False
        assert other.send_report("Other report") is True
        assert finance.send_report("Next Finance report") is True

    assert transport.send_message.call_args_list == [
        call(chat_id=FINANCE_DESTINATION, message="Failed report", parse_mode=None),
        call(chat_id="@synthetic_other", message="Other report", parse_mode=None),
        call(
            chat_id=FINANCE_DESTINATION, message="Next Finance report", parse_mode=None
        ),
    ]


def _report(*, available: bool) -> str:
    timestamp = datetime(2026, 12, 4, tzinfo=UTC)
    gold = CommodityPrice(
        CommoditySymbol.GOLD,
        Decimal("0.001"),
        "USD",
        "troy ounce",
        timestamp,
        "Test & source",
    )
    silver = CommodityPrice(
        CommoditySymbol.SILVER,
        Decimal("1"),
        "USD",
        "troy ounce",
        timestamp,
        gold.source,
    )
    age = timedelta() if available else timedelta(minutes=1)
    ratio = GoldSilverRatio(gold, silver, timestamp + age)
    issues = (
        ()
        if available
        else (
            QuoteFreshnessIssue.GOLD_QUOTE_STALE,
            QuoteFreshnessIssue.SILVER_QUOTE_STALE,
        )
    )
    assessment = QuoteFreshnessAssessment(age, age, timedelta(), issues)
    result = (
        AcceptedGoldSilverRatio(ratio, assessment)
        if available
        else RejectedGoldSilverRatio(ratio, assessment)
    )
    return compose_personal_finance_report(
        timestamp.date(), [format_gold_silver_ratio_result(result)]
    )


def _response(ok: bool) -> Mock:
    response = Mock(status_code=200)
    response.json.return_value = {"ok": ok}
    return response


@pytest.mark.parametrize("available", [True, False])
def test_delivers_composed_finance_report_using_only_finance_mapping(
    finance_env: dict[str, str], available: bool
) -> None:
    settings = load_personal_finance_settings(finance_env)
    report = _report(available=available)
    with patch(
        "telegram.transport.requests.Session.post", return_value=_response(True)
    ) as post:
        delivery = PersonalFinanceTelegramDelivery(
            TelegramTransport(settings.bot_token), chat_id=settings.chat_id
        )
        post.assert_not_called()
        assert delivery.send_report(report) is True

    post.assert_called_once()
    payload = post.call_args.kwargs["data"]
    assert payload["chat_id"] == FINANCE_DESTINATION
    assert payload["text"] == report
    assert "parse_mode" not in payload
    if available:
        assert "Gold: <$0.01" in payload["text"]
        assert "Gold–Silver Ratio: <0.01" in payload["text"]
    else:
        assert "Gold–Silver Ratio: Unavailable" in payload["text"]
        assert "Gold:" not in payload["text"] and "Silver:" not in payload["text"]
        assert "<0.01" not in payload["text"]


@pytest.mark.parametrize(
    ("news_ok", "finance_ok"), [(True, True), (False, True), (True, False)]
)
def test_shared_bot_routes_stay_separate_even_when_one_fails(
    finance_env: dict[str, str],
    article_factory: ArticleFactory,
    news_ok: bool,
    finance_ok: bool,
) -> None:
    from app.main import _send_telegram_ai_digest
    from providers.base_provider import AIProvider

    settings = load_personal_finance_settings(
        {**finance_env, "CHAT_ID": NEWS_DESTINATION}
    )
    delivery = PersonalFinanceTelegramDelivery(
        TelegramTransport(settings.bot_token), chat_id=settings.chat_id
    )
    provider = Mock(spec=AIProvider)
    first, second = "A" * 2900, "B" * 1500
    provider.summarize.return_value = f"🔥 TOP STORIES\n{first} < &\n\n{second}"
    report = _report(available=True)

    with (
        patch("telegram.bot.BOT_TOKEN", TOKEN),
        patch("telegram.bot.CHAT_ID", NEWS_DESTINATION),
        patch(
            "telegram.transport.requests.Session.post",
            side_effect=[_response(news_ok), _response(True), _response(finance_ok)],
        ) as post,
    ):
        _send_telegram_ai_digest(provider, [article_factory()])
        assert delivery.send_report(report) is finance_ok

    assert post.call_count == 3
    first_post, second_post, finance_post = post.call_args_list
    assert all(
        request.args[0] == f"https://api.telegram.org/bot{TOKEN}/sendMessage"
        for request in post.call_args_list
    )
    news_payloads = [request.kwargs["data"] for request in (first_post, second_post)]
    assert [payload["text"] for payload in news_payloads] == [
        f"<b>🔥 TOP STORIES</b>\n{first} &lt; &amp;",
        second,
    ]
    assert all(
        payload["chat_id"] == NEWS_DESTINATION and payload["parse_mode"] == "HTML"
        for payload in news_payloads
    )
    assert [request.kwargs["timeout"] for request in post.call_args_list] == [
        30,
        30,
        10.0,
    ]
    assert finance_post.kwargs["data"]["chat_id"] == FINANCE_DESTINATION
    assert finance_post.kwargs["data"]["text"] == report
    assert "parse_mode" not in finance_post.kwargs["data"]


@pytest.mark.parametrize("collision", [False, True])
def test_settings_fail_before_delivery_for_missing_or_colliding_destination(
    finance_env: dict[str, str], collision: bool
) -> None:
    finance_env["CHAT_ID"] = FINANCE_DESTINATION
    if not collision:
        del finance_env["PERSONAL_FINANCE_CHAT_ID"]
    with (
        patch("telegram.transport.requests.Session.post") as post,
        pytest.raises(
            PersonalFinanceConfigurationError, match="PERSONAL_FINANCE_CHAT_ID"
        ),
    ):
        load_personal_finance_settings(finance_env)

    post.assert_not_called()
