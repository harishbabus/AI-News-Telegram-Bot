"""Telegram Bot API delivery with explicit credentials and destination."""

import json
import logging
from dataclasses import dataclass
from math import isfinite
from struct import unpack
from typing import TypedDict

import requests
from requests.exceptions import JSONDecodeError, RequestException, Timeout

_LOGGER = logging.getLogger(__name__)
_CONNECTION_POOL_LOGGER = logging.getLogger("urllib3.connectionpool")
_API_BASE_URL = "https://api.telegram.org"


@dataclass(frozen=True, slots=True)
class TelegramPhoto:
    """A PNG upload and its optional plain-text caption."""

    filename: str
    png: bytes
    caption: str = ""

    def __post_init__(self) -> None:
        if (
            not self.filename.endswith(".png")
            or not self.filename[:-4].replace("-", "").isalnum()
        ):
            raise ValueError("Telegram photo filename must be a simple PNG name.")
        if len(self.caption.encode("utf-16-le")) > 1024:
            raise ValueError("Telegram photo caption is too long.")
        if (
            not 24 <= len(self.png) <= 10_000_000
            or self.png[:16] != b"\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR"
        ):
            raise ValueError("Telegram photo must be a PNG of at most 10 MB.")
        width, height = unpack(">II", self.png[16:24])
        if (
            min(width, height) < 1
            or width + height > 10000
            or max(width, height) > 20 * min(width, height)
        ):
            raise ValueError("Telegram photo dimensions exceed the upload limits.")

    def attachment(self) -> tuple[str, bytes, str]:
        return self.filename, self.png, "image/png"


class _Upload(TypedDict, total=False):
    files: dict[str, tuple[str, bytes, str]]


def _destination(chat_id: str) -> str:
    if not isinstance(chat_id, str) or not chat_id.strip():
        raise ValueError("Telegram destination must be nonblank.")
    return chat_id.strip()


def _is_message(message: object) -> bool:
    if not isinstance(message, dict) or type(message.get("message_id")) is not int:
        return False
    sizes = message.get("photo")
    return (
        isinstance(sizes, list)
        and bool(sizes)
        and all(
            isinstance(size, dict)
            and isinstance(size.get("file_id"), str)
            and bool(size["file_id"])
            for size in sizes
        )
    )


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
        self._bot_path = f"/bot{bot_token.strip()}"
        self._timeout = timeout

    def send_message(
        self, chat_id: str, message: str, *, parse_mode: str | None = None
    ) -> bool:
        """Return False on expected delivery failures. Reject blank destinations."""
        payload: dict[str, str | bool] = {
            "chat_id": _destination(chat_id),
            "text": message,
            "disable_web_page_preview": True,
        }
        if parse_mode is not None:
            payload["parse_mode"] = parse_mode

        return self._post("sendMessage", payload) is not None

    def send_photo(self, chat_id: str, photo: TelegramPhoto) -> bool:
        """Upload one PNG using sendPhoto."""
        response = self._post(
            "sendPhoto",
            {"chat_id": _destination(chat_id), "caption": photo.caption},
            {"photo": photo.attachment()},
        )
        if response is None:
            return False
        if not _is_message(response.get("result")):
            _LOGGER.warning("Telegram returned an unexpected photo result.")
            return False
        _LOGGER.info("Telegram accepted the photo.")
        return True

    def send_media_group(self, chat_id: str, photos: tuple[TelegramPhoto, ...]) -> bool:
        """Upload one ordered photo album with 2 to 10 entries."""
        destination = _destination(chat_id)
        if not 2 <= len(photos) <= 10:
            raise ValueError("Telegram photo albums require 2 to 10 photos.")
        files = {}
        media = []
        for index, photo in enumerate(photos):
            key = f"photo{index}"
            files[key] = photo.attachment()
            media.append(
                {"type": "photo", "media": f"attach://{key}", "caption": photo.caption}
            )
        response = self._post(
            "sendMediaGroup",
            {"chat_id": destination, "media": json.dumps(media)},
            files,
        )
        if response is None:
            return False
        messages = response.get("result")
        if (
            not isinstance(messages, list)
            or len(messages) != len(photos)
            or not all(_is_message(message) for message in messages)
        ):
            _LOGGER.warning("Telegram returned an unexpected album result.")
            return False
        _LOGGER.info("Telegram accepted the photo album.")
        return True

    def _post(
        self,
        method: str,
        payload: dict[str, str | bool],
        files: dict[str, tuple[str, bytes, str]] | None = None,
    ) -> dict[str, object] | None:
        def omit_request_url(record: logging.LogRecord) -> bool:
            detail = record.getMessage()
            return self._bot_path not in detail

        # urllib3's connection-pool debug line would otherwise include the token.
        _CONNECTION_POOL_LOGGER.addFilter(omit_request_url)
        try:
            with requests.Session() as session:
                session.trust_env = False
                upload: _Upload = {"files": files} if files is not None else {}
                response = session.post(
                    f"{_API_BASE_URL}{self._bot_path}/{method}",
                    data=payload,
                    timeout=self._timeout,
                    allow_redirects=False,
                    **upload,
                )
        except Timeout:
            _LOGGER.warning("Telegram request timed out.")
            return None
        except RequestException:
            _LOGGER.warning("Telegram request failed.")
            return None
        finally:
            _CONNECTION_POOL_LOGGER.removeFilter(omit_request_url)

        if not 200 <= response.status_code < 300:
            _LOGGER.warning("Telegram returned HTTP status %d.", response.status_code)
            return None
        try:
            result: object = response.json()
        except JSONDecodeError:
            _LOGGER.warning("Telegram returned invalid JSON.")
            return None
        if not isinstance(result, dict) or not isinstance(result.get("ok"), bool):
            _LOGGER.warning("Telegram returned an unexpected response.")
            return None
        if result["ok"] is False:
            _LOGGER.warning("Telegram rejected the message.")
            return None

        if method == "sendMessage":
            _LOGGER.info("Telegram accepted the message.")
        return result
