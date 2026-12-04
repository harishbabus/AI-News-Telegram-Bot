"""Synchronous Gold API adapter for USD spot quotes per troy ounce."""

from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from math import isfinite

import requests
from requests.exceptions import HTTPError, JSONDecodeError, RequestException, Timeout

from personal_finance.commodities.exceptions import CommodityMarketDataError
from personal_finance.commodities.models import CommodityPrice, CommoditySymbol

_BASE_URL = "https://api.gold-api.com"
_SOURCE = "Gold API"
_CURRENCY = "USD"
_UNIT = "troy ounce"
_DEFAULT_TIMEOUT_SECONDS = 10.0


class GoldApiProvider:
    """Retrieve single gold or silver quotes from Gold API.

    The timeout applies separately to connection and reads. Requests does not
    enforce a total end-to-end deadline with this setting.
    """

    def __init__(self, timeout: float = _DEFAULT_TIMEOUT_SECONDS) -> None:
        if isinstance(timeout, bool) or not isfinite(timeout) or timeout <= 0:
            raise ValueError("Gold API timeout must be finite and strictly positive.")
        self._timeout = (timeout, timeout)

    def get_price(self, symbol: CommoditySymbol) -> CommodityPrice:
        """Return a validated quote or raise CommodityMarketDataError."""
        if symbol is not CommoditySymbol.GOLD and symbol is not CommoditySymbol.SILVER:
            raise CommodityMarketDataError("Gold API: unsupported commodity symbol.")

        context = f"{_SOURCE} {symbol.value}"
        try:
            with requests.Session() as session:
                # Keep this public request independent of netrc and proxy credentials.
                session.trust_env = False
                response = session.get(
                    f"{_BASE_URL}/price/{symbol.value}",
                    timeout=self._timeout,
                    allow_redirects=False,
                )
        except Timeout as exc:
            raise CommodityMarketDataError(f"{context}: request timed out.") from exc
        except RequestException as exc:
            raise CommodityMarketDataError(f"{context}: request failed.") from exc

        try:
            response.raise_for_status()
        except HTTPError as exc:
            raise CommodityMarketDataError(
                f"{context}: HTTP {response.status_code}."
            ) from exc
        if not 200 <= response.status_code < 300:
            raise CommodityMarketDataError(
                f"{context}: unexpected HTTP {response.status_code}."
            )

        try:
            payload: object = response.json(parse_float=Decimal)
        except (JSONDecodeError, InvalidOperation) as exc:
            raise CommodityMarketDataError(
                f"{context}: invalid JSON response."
            ) from exc
        if not isinstance(payload, dict):
            raise CommodityMarketDataError(f"{context}: expected a JSON object.")

        response_symbol = payload.get("symbol")
        if not isinstance(response_symbol, str) or response_symbol != symbol.value:
            raise CommodityMarketDataError(
                f"{context}: missing or mismatched quote symbol."
            )

        price = payload.get("price")
        if isinstance(price, bool) or not isinstance(price, (int, Decimal)):
            raise CommodityMarketDataError(
                f"{context}: expected a JSON number for price."
            )

        currency = payload.get("currency")
        if not isinstance(currency, str) or currency != _CURRENCY:
            raise CommodityMarketDataError(f"{context}: expected USD quote currency.")

        updated_at = payload.get("updatedAt")
        if not isinstance(updated_at, str):
            raise CommodityMarketDataError(f"{context}: expected an updatedAt string.")
        try:
            timestamp = datetime.fromisoformat(updated_at)
            if timestamp.utcoffset() is None:
                raise ValueError("Timestamp requires a UTC offset.")
            timestamp = timestamp.astimezone(UTC)
        except (ValueError, OverflowError) as exc:
            raise CommodityMarketDataError(
                f"{context}: invalid timezone-aware updatedAt timestamp."
            ) from exc

        try:
            return CommodityPrice(
                symbol=symbol,
                price=Decimal(price),
                currency=currency,
                unit=_UNIT,
                timestamp=timestamp,
                source=_SOURCE,
            )
        except ValueError as exc:
            raise CommodityMarketDataError(f"{context}: invalid quote. {exc}") from exc
