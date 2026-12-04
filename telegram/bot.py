"""Backward-compatible AI News Telegram sender."""

from app.config import BOT_TOKEN, CHAT_ID
from common.constants import TELEGRAM_REQUEST_TIMEOUT
from common.logger import logger
from telegram.transport import TelegramTransport


def send_message(message: str) -> bool:
    """Send one AI News chunk to the configured chat as Telegram HTML."""
    if not BOT_TOKEN.strip() or not CHAT_ID.strip():
        logger.warning(
            "Telegram delivery requires a nonblank bot token and destination."
        )
        return False
    transport = TelegramTransport(BOT_TOKEN, timeout=TELEGRAM_REQUEST_TIMEOUT)
    return transport.send_message(CHAT_ID, message, parse_mode="HTML")
