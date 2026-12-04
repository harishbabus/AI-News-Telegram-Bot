from datetime import UTC, datetime
from decimal import Decimal

import pytest

from personal_finance.commodities.exceptions import CommodityMarketDataError
from personal_finance.commodities.models import CommodityPrice, CommoditySymbol
from personal_finance.commodities.provider import CommodityMarketDataProvider


class InMemoryCommodityProvider:
    """Supply prevalidated quotes by symbol without external dependencies."""

    def __init__(self, *quotes: CommodityPrice) -> None:
        self._quotes = {quote.symbol: quote for quote in quotes}

    def get_price(self, symbol: CommoditySymbol) -> CommodityPrice:
        try:
            return self._quotes[symbol]
        except KeyError as exc:
            raise CommodityMarketDataError(f"No quote available for {symbol}.") from exc


@pytest.mark.parametrize(
    ("symbol", "price"),
    [
        (CommoditySymbol.GOLD, Decimal("4200")),
        (CommoditySymbol.SILVER, Decimal("52.5")),
    ],
)
def test_provider_returns_quote_for_requested_symbol(
    symbol: CommoditySymbol, price: Decimal
) -> None:
    quote = CommodityPrice(
        symbol=symbol,
        price=price,
        currency="EUR",
        unit="gram",
        timestamp=datetime(2026, 12, 4, tzinfo=UTC),
        source="Test market data",
    )
    provider: CommodityMarketDataProvider = InMemoryCommodityProvider(quote)

    assert provider.get_price(symbol=symbol) is quote


def test_provider_raises_market_data_error_when_quote_is_unavailable() -> None:
    provider: CommodityMarketDataProvider = InMemoryCommodityProvider()

    with pytest.raises(CommodityMarketDataError, match="No quote available for XAG"):
        provider.get_price(CommoditySymbol.SILVER)
