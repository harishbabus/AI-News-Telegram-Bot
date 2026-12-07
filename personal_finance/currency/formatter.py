"""Plain-text formatting for currency reference data."""

from datetime import date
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


def format_currency_section(
    usd_inr: CurrencyRate | None, eur_inr: CurrencyRate | None
) -> FinanceReportSection:
    """Render independently available INR reference rates and their dates."""
    _validate_pair(usd_inr, "USD")
    _validate_pair(eur_inr, "EUR")

    lines = [
        "CURRENCY",
        f"USD/INR: {_format_rate(usd_inr)}",
        f"EUR/INR: {_format_rate(eur_inr)}",
    ]
    dates: list[tuple[str, date]] = []
    if usd_inr is not None:
        dates.append(("USD/INR", usd_inr.effective_date))
    if eur_inr is not None:
        dates.append(("EUR/INR", eur_inr.effective_date))
    if len(dates) == 2 and dates[0][1] == dates[1][1]:
        lines.append(f"Rate date: {_format_date(dates[0][1])}")
    else:
        lines.extend(
            f"{pair} rate date: {_format_date(rate_date)}" for pair, rate_date in dates
        )

    sources = {rate.source for rate in (usd_inr, eur_inr) if rate is not None}
    if len(sources) == 1:
        lines.append(f"Source: {next(iter(sources))}")
    elif sources:
        source_lines = [
            f"{pair} {rate.source}"
            for pair, rate in (("USD/INR", usd_inr), ("EUR/INR", eur_inr))
            if rate is not None
        ]
        lines.append(f"Sources: {'; '.join(source_lines)}")
    return FinanceReportSection("\n".join(lines))


def _validate_pair(rate: CurrencyRate | None, base: str) -> None:
    if rate is not None and (rate.base, rate.quote) != (base, "INR"):
        raise ValueError(f"Currency report requires a {base}/INR rate.")


def _format_rate(rate: CurrencyRate | None) -> str:
    return "Unavailable" if rate is None else format_inr_amount(rate.rate)


def _format_date(value: date) -> str:
    return (
        f"{value.day:02d} "
        f"{_MONTH_ABBREVIATIONS[value.month - 1]} "
        f"{value.year:04d}"
    )
