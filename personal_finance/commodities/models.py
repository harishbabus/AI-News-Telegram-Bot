"""Domain models for commodity quotes and the Gold–Silver Ratio."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import StrEnum


class CommoditySymbol(StrEnum):
    """Symbols for supported commodities."""

    GOLD = "XAU"
    SILVER = "XAG"


@dataclass(frozen=True, slots=True)
class CommodityPrice:
    """A market quote for a commodity."""

    symbol: CommoditySymbol
    price: Decimal
    currency: str
    unit: str
    timestamp: datetime
    source: str

    def __post_init__(self) -> None:
        if not self.price.is_finite() or self.price <= 0:
            raise ValueError("Price must be finite and strictly positive.")
        if not self.currency.strip():
            raise ValueError("Currency must not be blank.")
        if not self.unit.strip():
            raise ValueError("Unit must not be blank.")
        if self.timestamp.utcoffset() is None:
            raise ValueError("Quote timestamp must be timezone-aware.")
        if not self.source.strip():
            raise ValueError("Source must not be blank.")


@dataclass(frozen=True, slots=True)
class GoldSilverRatio:
    """The number of silver units equal in value to one gold unit."""

    gold: CommodityPrice
    silver: CommodityPrice
    calculated_at: datetime

    def __post_init__(self) -> None:
        if self.gold.symbol is not CommoditySymbol.GOLD:
            raise ValueError("Gold quote must use the GOLD symbol.")
        if self.silver.symbol is not CommoditySymbol.SILVER:
            raise ValueError("Silver quote must use the SILVER symbol.")
        if self.gold.currency != self.silver.currency:
            raise ValueError("Gold and silver quotes must use the same currency.")
        if self.gold.unit != self.silver.unit:
            raise ValueError("Gold and silver quotes must use the same unit.")
        if self.calculated_at.utcoffset() is None:
            raise ValueError("Calculation timestamp must be timezone-aware.")

    @property
    def ratio(self) -> Decimal:
        """Return gold price divided by silver price in the active Decimal context."""
        return self.gold.price / self.silver.price
