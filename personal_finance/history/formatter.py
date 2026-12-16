"""Compact text view of previous available stored observations."""

from collections.abc import Iterable

from personal_finance.history.analytics import SeriesAnalytics
from personal_finance.history.observation_factory import (
    EUR_INR,
    GOLD_INR,
    GOLD_SILVER_RATIO,
    GOLD_USD,
    SILVER_INR,
    SILVER_USD,
    USD_INR,
)
from personal_finance.report import FinanceReportSection

_LABELS = {
    GOLD_USD: "Gold USD/oz",
    GOLD_INR: "Gold INR/10 g",
    SILVER_USD: "Silver USD/oz",
    SILVER_INR: "Silver INR/kg",
    GOLD_SILVER_RATIO: "Gold/Silver ratio",
    USD_INR: "USD/INR",
    EUR_INR: "EUR/INR",
}


def format_previous_observations(
    results: Iterable[SeriesAnalytics],
) -> FinanceReportSection:
    """Show the dates of both stored endpoints to distinguish them from live prices."""
    lines = ["HISTORY (stored observations)"]
    for result in results:
        change = result.changes[0]
        previous, latest = change.comparison, change.latest
        if (
            previous is None
            or latest is None
            or change.percent is None
            or change.absolute is None
        ):
            continue
        label = _LABELS[result.series.instrument_id]
        lines.append(
            f"{label}: {previous.value:,.2f} ({previous.observation_date:%d %b})"
            f" to {latest.value:,.2f} ({latest.observation_date:%d %b}), "
            f"{change.absolute:+,.2f} ({change.percent:+.2f}%)"
        )
    if len(lines) == 1:
        lines.append("Compatible history is accumulating.")
    return FinanceReportSection("\n".join(lines))
