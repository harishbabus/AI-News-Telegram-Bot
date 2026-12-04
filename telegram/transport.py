"""Telegram Bot API delivery with explicit credentials and destination."""

import logging
from math import isfinite

import requests
from requests.exceptions import JSONDecodeError, RequestException, Timeout

_LOGGER = logging.getLogger(__name__)
_CONNECTION_POOL_LOGGER = logging.getLogger("urllib3.connectionpool")
_API_BASE_URL = "https://api.telegram.org"


class TelegramTransport:
    """Send one message per call and report whether Telegram accepted it."""

    def __init__(self, bot_token: str, *, timeout: float = 10.0) -> None:
        if not isinstance(bot_token, str) or not bot_token.strip():
            raise ValueError("Telegram bot token must be nonblank.")
        try:
            valid_timeout = (
                not isinstance(timeout, bool) and isfinite(timeout) and timeout > 0
            )
        except (TypeError, OverflowError):
            valid_timeout = False
        if not valid_timeout:
            raise ValueError("Telegram timeout must be finite and strictly positive.")
        self._request_path = f"/bot{bot_token.strip()}/sendMessage"
        self._timeout = timeout

    def send_message(
        self, chat_id: str, message: str, *, parse_mode: str | None = None
    ) -> bool:
        """Return False on expected delivery failures. Reject blank destinations."""
        if not isinstance(chat_id, str) or not chat_id.strip():
            raise ValueError("Telegram destination must be nonblank.")
        payload: dict[str, str | bool] = {
            "chat_id": chat_id.strip(),
            "text": message,
            "disable_web_page_preview": True,
        }
        if parse_mode is not None:
            payload["parse_mode"] = parse_mode

        def omit_request_url(record: logging.LogRecord) -> bool:
            detail = record.getMessage()
            return "/bot" not in detail or "/sendMessage" not in detail

        # urllib3's connection-pool debug line would otherwise include the token.
        _CONNECTION_POOL_LOGGER.addFilter(omit_request_url)
        try:
            with requests.Session() as session:
                session.trust_env = False
                response = session.post(
                    f"{_API_BASE_URL}{self._request_path}",
                    data=payload,
                    timeout=self._timeout,
                    allow_redirects=False,
                )
        except Timeout:
            _LOGGER.warning("Telegram request timed out.")
            return False
        except RequestException:
            _LOGGER.warning("Telegram request failed.")
            return False
        finally:
            _CONNECTION_POOL_LOGGER.removeFilter(omit_request_url)

        if not 200 <= response.status_code < 300:
            _LOGGER.warning("Telegram returned HTTP status %d.", response.status_code)
            return False
        try:
            result: object = response.json()
        except JSONDecodeError:
            _LOGGER.warning("Telegram returned invalid JSON.")
            return False
        if not isinstance(result, dict) or not isinstance(result.get("ok"), bool):
            _LOGGER.warning("Telegram returned an unexpected response.")
            return False
        if result["ok"] is False:
            _LOGGER.warning("Telegram rejected the message.")
            return False

        _LOGGER.info("Telegram accepted the message.")
        return True
