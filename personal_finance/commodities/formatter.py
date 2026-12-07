"""Plain-text presentation of an existing Gold–Silver Ratio."""

from datetime import datetime
from decimal import ROUND_HALF_UP, Context, Decimal, localcontext
from zoneinfo import ZoneInfo

from personal_finance.commodities.models import GoldSilverRatio
from personal_finance.currency.formatter import format_inr_amount

_DISPLAY_ZONE = ZoneInfo("Asia/Kolkata")
_HALF_CENT = Decimal("0.005")
_TROY_OUNCE_LABELS = {"troy ounce", "troy ounces", "troy oz"}


def _format_amount(value: Decimal, prefix: str = "") -> str:
    if value < _HALF_CENT:
        return f"<{prefix}0.01"
    return f"{prefix}{value:,.2f}"


def _format_updated_at(timestamp: datetime) -> str:
    return f"{timestamp.astimezone(_DISPLAY_ZONE):%Y-%m-%d %H:%M:%S %Z}"


def _format_quote_provenance(ratio: GoldSilverRatio) -> str:
    gold, silver = ratio.gold, ratio.silver
    gold_source, silver_source = gold.source.strip(), silver.source.strip()
    source = (
        f"Source: {gold_source}"
        if gold_source == silver_source
        else f"Gold source: {gold_source}\nSilver source: {silver_source}"
    )
    return (
        f"{source}\n\n"
        f"Gold updated: {_format_updated_at(gold.timestamp)}\n"
        f"Silver updated: {_format_updated_at(silver.timestamp)}"
    )


def format_gold_silver_ratio(
    ratio: GoldSilverRatio,
    *,
    gold_inr_per_10g: Decimal | None = None,
    silver_inr_per_kg: Decimal | None = None,
    compact: bool = False,
) -> str:
    """Render a ratio, optionally in the compact Telegram presentation."""
    gold, silver = ratio.gold, ratio.silver
    # Keep enough guard digits to distinguish values near a half-cent boundary,
    # even for quotes with long coefficients or a very large resulting ratio.
    ratio_integer_digits = max(0, gold.price.adjusted() - silver.price.adjusted())
    precision = max(
        28,
        ratio_integer_digits
        + len(gold.price.as_tuple().digits)
        + len(silver.price.as_tuple().digits)
        + 4,
    )
    currency = gold.currency.strip()
    prefix = "$" if currency.upper() == "USD" else f"{currency} "
    with localcontext(Context(prec=precision, rounding=ROUND_HALF_UP)):
        gold_amount = _format_amount(gold.price, prefix)
        silver_amount = _format_amount(silver.price, prefix)
        ratio_amount = _format_amount(ratio.ratio)

    unit = gold.unit.strip()
    if unit.casefold() in _TROY_OUNCE_LABELS:
        unit = "troy oz"
    if not compact:
        equivalent = ratio_amount.replace("<", "less than ", 1)
        if gold.unit.casefold() in _TROY_OUNCE_LABELS:
            explanation = (
                "One troy ounce of gold is equivalent in value to "
                f"{equivalent} troy ounces of silver."
            )
        else:
            explanation = (
                f"One unit of gold ({gold.unit.strip()}) is equivalent in value to "
                f"{equivalent} units of silver ({gold.unit.strip()})."
            )
        return (
            "COMMODITIES\n\n"
            f"Gold: {gold_amount} / {unit}\n"
            f"Silver: {silver_amount} / {unit}\n\n"
            f"Gold–Silver Ratio: {ratio_amount}\n\n"
            f"{explanation}\n\n"
            f"{_format_quote_provenance(ratio)}"
        )

    gold_lines = [f"Gold: {gold_amount} / {unit}"]
    silver_lines = [f"Silver: {silver_amount} / {unit}"]
    with localcontext(Context(prec=precision, rounding=ROUND_HALF_UP)):
        if gold_inr_per_10g is not None:
            gold_lines.append(f"{format_inr_amount(gold_inr_per_10g)} / 10 g")
        if silver_inr_per_kg is not None:
            silver_lines.append(f"{format_inr_amount(silver_inr_per_kg)} / kg")
    gold_lines.append(f"Updated: {_format_updated_at(gold.timestamp)}")
    silver_lines.append(f"Updated: {_format_updated_at(silver.timestamp)}")
    return (
        "COMMODITIES\n\n"
        + "\n".join(gold_lines)
        + "\n\n"
        + "\n".join(silver_lines)
        + f"\n\nGold–Silver Ratio: {ratio_amount}"
        + (
            "\n\nINR values are converted international spot prices."
            if gold_inr_per_10g is not None and silver_inr_per_kg is not None
            else ""
        )
    )
