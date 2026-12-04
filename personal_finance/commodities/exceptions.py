"""Errors raised by commodity market data providers."""


class CommodityMarketDataError(RuntimeError):
    """A provider could not retrieve a valid quote for the requested symbol."""
