"""Precise USD-to-INR conversions for international spot commodity prices."""

from decimal import Context, Decimal, localcontext

from personal_finance.currency.models import CurrencyRate

TROY_OUNCE_GRAMS = Decimal("31.1034768")
_TEN = Decimal("10")
_THOUSAND = Decimal("1000")


def gold_usd_per_troy_ounce_to_inr_per_10g(
    price: Decimal, usd_inr: CurrencyRate
) -> Decimal:
    """Convert international gold spot price; defer rounding to presentation."""
    _validate_usd_inr(usd_inr)
    precision = _precision(price, usd_inr)
    with localcontext(Context(prec=precision)):
        return price * usd_inr.rate * _TEN / TROY_OUNCE_GRAMS


def silver_usd_per_troy_ounce_to_inr_per_kg(
    price: Decimal, usd_inr: CurrencyRate
) -> Decimal:
    """Convert international silver spot price; defer rounding to presentation."""
    _validate_usd_inr(usd_inr)
    precision = _precision(price, usd_inr)
    with localcontext(Context(prec=precision)):
        return price * usd_inr.rate * _THOUSAND / TROY_OUNCE_GRAMS


def _validate_usd_inr(rate: CurrencyRate) -> None:
    if rate.base != "USD" or rate.quote != "INR":
        raise ValueError("Commodity conversion requires a USD/INR reference rate.")


def _precision(price: Decimal, rate: CurrencyRate) -> int:
    return max(
        80,
        len(price.as_tuple().digits) + len(rate.rate.as_tuple().digits) + 8,
    )
