"""Assemble prepared financial sections into a plain-text daily report."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

_MONTH_NAMES = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)
_DIVIDER = "━━━━━━━━━━━━━━━━━━━━━━━━"


@dataclass(frozen=True, slots=True)
class FinanceReportSection:
    """A prepared block of plain text."""

    content: str

    def __post_init__(self) -> None:
        if not isinstance(self.content, str):
            raise TypeError("Report section content must be a string.")
        content = self.content.strip()
        if not content:
            raise ValueError("Report section content must not be blank.")
        object.__setattr__(self, "content", content)


def compose_personal_finance_report(
    report_date: date, sections: Sequence[FinanceReportSection]
) -> str:
    """Render prepared sections in caller-supplied order for the given date."""
    if not sections:
        raise ValueError("A Personal Finance report requires at least one section.")

    month = _MONTH_NAMES[report_date.month - 1]
    date_label = f"{report_date.day:02d} {month} {report_date.year:04d}"
    separator = f"\n\n{_DIVIDER}\n\n"
    body = separator.join(section.content for section in sections)
    return (
        "PERSONAL FINANCE — DAILY UPDATE\n\n"
        f"Report date: {date_label}{separator}{body}\n\n{_DIVIDER}"
    )
