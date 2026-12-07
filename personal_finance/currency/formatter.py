"""Plain-text formatting for currency reference data."""

from decimal import ROUND_HALF_UP, Context, Decimal, localcontext

from personal_finance.currency.models import CurrencyRate
from personal_finance.report import FinanceReportSection

_MONTH_ABBREVIATIONS = (
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
)


def format_inr_amount(value: Decimal) -> str:
    """Format a final amount to paise using Indian digit grouping."""
    precision = max(28, len(value.as_tuple().digits) + max(0, value.adjusted()) + 4)
    with localcontext(Context(prec=precision, rounding=ROUND_HALF_UP)):
        displayed = value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    integer, fraction = f"{displayed:.2f}".split(".")
    if len(integer) > 3:
        leading, last_three = integer[:-3], integer[-3:]
        groups: list[str] = []
        while leading:
            groups.append(leading[-2:])
            leading = leading[:-2]
        integer = ",".join((*reversed(groups), last_three))
    return f"₹{integer}.{fraction}"


def format_currency_section(rate: CurrencyRate | None) -> FinanceReportSection:
    """Render a dated USD/INR reference rate or its explicit unavailability."""
    if rate is None:
        return FinanceReportSection("CURRENCY\nUSD/INR: Unavailable")
    if (rate.base, rate.quote) != ("USD", "INR"):
        raise ValueError("Currency report requires a USD/INR rate.")
    effective_date = (
        f"{rate.effective_date.day:02d} "
        f"{_MONTH_ABBREVIATIONS[rate.effective_date.month - 1]} "
        f"{rate.effective_date.year:04d}"
    )
    return FinanceReportSection(
        "CURRENCY\n"
        f"USD/INR: {format_inr_amount(rate.rate)}\n"
        f"Rate date: {effective_date}\n"
        f"Source: {rate.source}"
    )
