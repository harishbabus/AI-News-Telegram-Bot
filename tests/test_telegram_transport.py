import json
import logging
from collections.abc import Iterator
from typing import cast
from unittest.mock import Mock, patch

import pytest
from requests import Response
from requests.exceptions import ConnectionError, ConnectTimeout, ReadTimeout

from telegram.transport import TelegramTransport

TOKEN = "synthetic-transport-token"
URL = f"https://api.telegram.org/bot{TOKEN}/sendMessage"


def _response(content: object, status: int = 200) -> Response:
    response = Response()
    response.status_code = status
    response.encoding = "utf-8"
    response._content = json.dumps(content).encode()
    return response


@pytest.fixture
def post() -> Iterator[Mock]:
    with patch("telegram.transport.requests.Session.post", autospec=True) as request:
        yield request


def test_sends_plain_text_with_trimmed_credentials_and_default_timeout(
    post: Mock,
) -> None:
    post.return_value = _response({"ok": True})
    transport = TelegramTransport(f"  {TOKEN}  ")
    post.assert_not_called()
    assert TOKEN not in repr(transport)

    assert transport.send_message(" -10000001 ", "Gold–Silver <0.01 & café") is True

    session = post.call_args.args[0]
    post.assert_called_once_with(
        session,
        URL,
        data={
            "chat_id": "-10000001",
            "text": "Gold–Silver <0.01 & café",
            "disable_web_page_preview": True,
        },
        timeout=10.0,
        allow_redirects=False,
    )
    assert session.verify is True
    assert session.trust_env is False


def test_each_send_uses_its_own_destination_and_preserves_html(post: Mock) -> None:
    post.return_value = _response({"ok": True})
    transport = TelegramTransport(TOKEN, timeout=2.5)

    assert transport.send_message("-10000001", "First") is True
    assert transport.send_message(
        " @synthetic_group ", "<b>Second &amp;</b>", parse_mode="HTML"
    )

    first, second = post.call_args_list
    assert first.args[1] == second.args[1] == URL
    assert first.kwargs["timeout"] == second.kwargs["timeout"] == 2.5
    assert first.kwargs["data"] == {
        "chat_id": "-10000001",
        "text": "First",
        "disable_web_page_preview": True,
    }
    assert second.kwargs["data"] == {
        "chat_id": "@synthetic_group",
        "text": "<b>Second &amp;</b>",
        "disable_web_page_preview": True,
        "parse_mode": "HTML",
    }
    with pytest.raises(ValueError, match="destination"):
        transport.send_message(" ", "Third")
    assert post.call_count == 2


@pytest.mark.parametrize("value", [None, "", " \t"])
def test_rejects_missing_or_blank_token(post: Mock, value: object) -> None:
    with pytest.raises(ValueError, match="bot token"):
        TelegramTransport(cast(str, value))
    post.assert_not_called()


@pytest.mark.parametrize("value", [None, "", " \t"])
def test_rejects_missing_or_blank_destination(post: Mock, value: object) -> None:
    with pytest.raises(ValueError, match="destination"):
        TelegramTransport(TOKEN).send_message(cast(str, value), "Message")
    post.assert_not_called()


@pytest.mark.parametrize(
    "value",
    [0, -1, float("nan"), float("inf"), -float("inf"), True, "bad", 10**400],
    ids=[
        "zero",
        "negative",
        "nan",
        "infinity",
        "negative-infinity",
        "bool",
        "string",
        "overflow",
    ],
)
def test_rejects_invalid_timeout(post: Mock, value: object) -> None:
    with pytest.raises(ValueError, match="timeout"):
        TelegramTransport(TOKEN, timeout=cast(float, value))
    post.assert_not_called()


@pytest.mark.parametrize("status", [302, 400, 429, 503])
def test_http_failure_does_not_decode_body_or_retry(
    post: Mock, status: int, caplog: pytest.LogCaptureFixture
) -> None:
    response = _response({"ok": True, "secret": "sensitive-body"}, status)
    post.return_value = response
    with patch.object(response, "json", wraps=response.json) as decode:
        assert (
            TelegramTransport(TOKEN).send_message("-10000001", "Sensitive message")
            is False
        )

    decode.assert_not_called()
    post.assert_called_once()
    assert f"HTTP status {status}" in caplog.text
    assert "sensitive-body" not in caplog.text


@pytest.mark.parametrize(
    ("error_type", "category"),
    [
        (ConnectionError, "failed"),
        (ConnectTimeout, "timed out"),
        (ReadTimeout, "timed out"),
    ],
)
def test_network_failure_returns_false_without_logging_request_details(
    post: Mock,
    caplog: pytest.LogCaptureFixture,
    error_type: type[Exception],
    category: str,
) -> None:
    destination = "-10000001"
    message = "Sensitive message"
    post.side_effect = error_type(f"{URL} {destination} {message}")

    assert TelegramTransport(TOKEN).send_message(destination, message) is False

    post.assert_called_once()
    assert category in caplog.text
    for detail in (TOKEN, URL, destination, message):
        assert detail not in caplog.text
    assert all(record.exc_info is None for record in caplog.records)


def test_rejection_and_invalid_json_do_not_log_response_text(
    post: Mock, caplog: pytest.LogCaptureFixture
) -> None:
    malformed = _response(None)
    malformed._content = b"sensitive-invalid-json"
    post.side_effect = [
        _response({"ok": False, "description": "sensitive-telegram-description"}),
        malformed,
    ]
    transport = TelegramTransport(TOKEN)

    assert transport.send_message("-10000001", "First") is False
    assert transport.send_message("-10000001", "Second") is False

    assert post.call_count == 2
    assert "rejected the message" in caplog.text
    assert "invalid JSON" in caplog.text
    assert "sensitive-telegram-description" not in caplog.text
    assert "sensitive-invalid-json" not in caplog.text


@pytest.mark.parametrize("body", [None, [], {}, {"ok": 1}, {"ok": "true"}])
def test_http_success_requires_boolean_telegram_indicator(
    post: Mock, body: object
) -> None:
    post.return_value = _response(body)

    assert TelegramTransport(TOKEN).send_message("-10000001", "Message") is False
    post.assert_called_once()


def test_censors_connection_pool_debug_url_during_request(
    post: Mock, caplog: pytest.LogCaptureFixture
) -> None:
    logger = logging.getLogger("urllib3.connectionpool")
    filters_before = list(logger.filters)

    def simulated_post(*args: object, **kwargs: object) -> Response:
        logger.debug("Request path %s", f"/bot{TOKEN}/sendMessage")
        logger.debug("Connection pool debug information")
        return _response({"ok": True})

    post.side_effect = simulated_post
    with caplog.at_level(logging.DEBUG, logger=logger.name):
        assert TelegramTransport(TOKEN).send_message("-10000001", "Message") is True

    assert TOKEN not in caplog.text
    assert "Connection pool debug information" in caplog.text
    assert logger.filters == filters_before


def test_unexpected_programming_failure_propagates(post: Mock) -> None:
    post.side_effect = RuntimeError("Synthetic unexpected failure.")

    with pytest.raises(RuntimeError, match="Synthetic unexpected failure"):
        TelegramTransport(TOKEN).send_message("-10000001", "Message")
