"""Provider-independent contract for commodity market quotes."""

from typing import Protocol

from personal_finance.commodities.models import CommodityPrice, CommoditySymbol


class CommodityMarketDataProvider(Protocol):
    """Contract for retrieving commodity market prices.

    Concrete providers are responsible for meeting this behavioral contract.
    """

    def get_price(self, symbol: CommoditySymbol) -> CommodityPrice:
        """Return a quote for the requested symbol.

        The quote's symbol must match the request and the quote must satisfy
        all CommodityPrice validation requirements. Return domain quotes only.
        If a valid quote cannot be retrieved, raise CommodityMarketDataError
        from the exceptions module. Never return None, fabricate a price,
        or expose a provider-specific response object.
        """
        ...
