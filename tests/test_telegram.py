"""
Unit tests for telegram.bot.
"""

from unittest.mock import Mock, patch

import requests

from app.config import CHAT_ID
from app.main import _send_telegram_ai_digest
from common.constants import TELEGRAM_REQUEST_TIMEOUT
from news.formatter import format_telegram_editorial_digest
from providers.base_provider import AIProvider
from services.fallback_renderer import build_telegram_fallback
from telegram.bot import send_message
from tests.types import ArticleFactory


def test_send_message_success() -> None:
    """
    Returns True when Telegram accepts the message.
    """
    response = Mock(status_code=200)
    response.json.return_value = {"ok": True}

    with patch(
        "telegram.transport.requests.Session.post",
        return_value=response,
    ) as mock_post:
        result = send_message("Hello")

    assert result is True
    mock_post.assert_called_once()


def test_send_message_api_error() -> None:
    """
    Returns False when Telegram responds with ok=False.
    """
    response = Mock(status_code=200)
    response.json.return_value = {
        "ok": False,
        "description": "Bad Request",
    }

    with patch(
        "telegram.transport.requests.Session.post",
        return_value=response,
    ):
        result = send_message("Hello")

    assert result is False


def test_send_message_request_exception() -> None:
    """
    Returns False when the HTTP request fails.
    """
    with patch(
        "telegram.transport.requests.Session.post",
        side_effect=requests.RequestException,
    ):
        result = send_message("Hello")

    assert result is False


def test_send_message_posts_correct_payload() -> None:
    """
    Sends the expected payload to Telegram.
    """
    response = Mock(status_code=200)
    response.json.return_value = {"ok": True}

    with patch(
        "telegram.transport.requests.Session.post",
        return_value=response,
    ) as mock_post:

        send_message("Test Message")

    _, kwargs = mock_post.call_args

    assert kwargs["data"]["text"] == "Test Message"
    assert kwargs["data"]["chat_id"] == CHAT_ID
    assert kwargs["data"]["parse_mode"] == "HTML"
    assert kwargs["data"]["disable_web_page_preview"] is True
    assert kwargs["timeout"] == TELEGRAM_REQUEST_TIMEOUT


def test_blank_legacy_configuration_returns_false_without_sending() -> None:
    with (
        patch("telegram.bot.CHAT_ID", " "),
        patch("telegram.transport.requests.Session.post") as post,
    ):
        assert send_message("Hello") is False

    post.assert_not_called()


def test_ai_news_sends_html_chunks_in_order_even_on_first_failure(
    article_factory: ArticleFactory,
) -> None:
    provider = Mock(spec=AIProvider)
    first = "A" * 2900
    second = "B" * 1500
    provider.summarize.return_value = f"🔥 TOP STORIES\n{first} < &\n\n{second}"
    accepted = Mock(status_code=200, **{"json.return_value": {"ok": True}})

    with patch(
        "telegram.transport.requests.Session.post",
        side_effect=[Mock(status_code=500), accepted],
    ) as post:
        _send_telegram_ai_digest(provider, [article_factory()])

    data = [request.kwargs["data"] for request in post.call_args_list]
    assert [payload["text"] for payload in data] == [
        f"<b>🔥 TOP STORIES</b>\n{first} &lt; &amp;",
        second,
    ]
    assert all(
        payload["chat_id"] == CHAT_ID and payload["parse_mode"] == "HTML"
        for payload in data
    )


def test_ai_news_delivers_the_existing_fallback(
    article_factory: ArticleFactory,
) -> None:
    provider = Mock(spec=AIProvider)
    provider.summarize.side_effect = RuntimeError("Synthetic provider failure.")
    articles = [article_factory()]
    accepted = Mock(status_code=200, **{"json.return_value": {"ok": True}})

    with patch(
        "telegram.transport.requests.Session.post", return_value=accepted
    ) as post:
        _send_telegram_ai_digest(provider, articles)

    post.assert_called_once()
    assert post.call_args.kwargs["data"]["text"] == format_telegram_editorial_digest(
        build_telegram_fallback(articles)
    )
    assert post.call_args.kwargs["data"]["parse_mode"] == "HTML"
