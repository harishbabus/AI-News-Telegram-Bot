"""Validated currency reference-rate value object."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal


@dataclass(frozen=True, slots=True)
class CurrencyRate:
    """A positive dated reference rate expressed as quote units per base unit."""

    base: str
    quote: str
    rate: Decimal
    effective_date: date
    source: str

    def __post_init__(self) -> None:
        if (
            not isinstance(self.base, str)
            or len(self.base) != 3
            or not self.base.isascii()
            or not self.base.isalpha()
            or self.base != self.base.upper()
        ):
            raise ValueError("Base currency must be a three-letter uppercase code.")
        if (
            not isinstance(self.quote, str)
            or len(self.quote) != 3
            or not self.quote.isascii()
            or not self.quote.isalpha()
            or self.quote != self.quote.upper()
        ):
            raise ValueError("Quote currency must be a three-letter uppercase code.")
        if not isinstance(self.rate, Decimal) or not self.rate.is_finite():
            raise ValueError("Currency rate must be a finite Decimal.")
        if self.rate <= 0:
            raise ValueError("Currency rate must be strictly positive.")
        if type(self.effective_date) is not date:
            raise TypeError("Currency rate effective_date must be a date.")
        if not isinstance(self.source, str) or not self.source.strip():
            raise ValueError("Currency rate source must not be blank.")
