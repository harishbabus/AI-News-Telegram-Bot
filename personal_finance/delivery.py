"""Deliver an already composed Finance report to an explicit destination."""

from telegram.transport import TelegramPhoto, TelegramTransport

_MAX_REPORT_UTF16_UNITS = 4000


class PersonalFinanceTelegramDelivery:
    """Bind one destination to plain-text reporting through shared transport."""

    def __init__(self, transport: TelegramTransport, *, chat_id: str) -> None:
        if not isinstance(chat_id, str) or not chat_id.strip():
            raise ValueError("Telegram destination must be nonblank.")
        self._transport = transport
        self._chat_id = chat_id.strip()

    def send_report(self, report: str) -> bool:
        """Validate and send one unchanged report, returning Telegram acceptance."""
        if not isinstance(report, str):
            raise TypeError("Personal Finance report must be a string.")
        if not report.strip():
            raise ValueError("Personal Finance report must be nonblank.")
        try:
            utf16_units = len(report.encode("utf-16-le")) // 2
        except UnicodeEncodeError:
            raise ValueError(
                "Personal Finance report must contain valid Unicode."
            ) from None
        if utf16_units > _MAX_REPORT_UTF16_UNITS:
            raise ValueError(
                f"Finance report exceeds {_MAX_REPORT_UTF16_UNITS} UTF-16 units."
            )
        return self._transport.send_message(
            chat_id=self._chat_id, message=report, parse_mode=None
        )

    def send_dashboards(self, photos: tuple[TelegramPhoto, ...]) -> bool:
        """Send the rendered dashboards to the same destination as the report."""
        if not photos:
            raise ValueError("Dashboard delivery requires at least one image.")
        if len(photos) == 1:
            return self._transport.send_photo(self._chat_id, photos[0])
        return self._transport.send_media_group(self._chat_id, photos)
