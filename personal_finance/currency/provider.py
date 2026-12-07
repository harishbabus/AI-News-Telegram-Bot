"""Provider contract and Frankfurter daily reference-rate adapter."""

from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from math import isfinite
from typing import Protocol

import requests
from requests.exceptions import HTTPError, JSONDecodeError, RequestException, Timeout

from personal_finance.currency.models import CurrencyRate

_BASE_URL = "https://api.frankfurter.dev/v2/rate"
_SOURCE = "Frankfurter"
_MAX_REFERENCE_AGE = timedelta(days=4)


class CurrencyRateError(RuntimeError):
    """The requested currency reference rate was missing or unusable."""


class CurrencyRateProvider(Protocol):
    """Retrieve validated exchange rates."""

    def get_rate(self, base: str, quote: str) -> CurrencyRate:
        """Return quote units per base unit, or raise CurrencyRateError."""
        ...


def _utc_now() -> datetime:
    return datetime.now(UTC)


class FrankfurterCurrencyProvider:
    """Fetch daily blended reference rates without credentials or dependencies."""

    def __init__(
        self,
        timeout: float = 10.0,
        *,
        clock: Callable[[], datetime] = _utc_now,
    ) -> None:
        if isinstance(timeout, bool) or not isfinite(timeout) or timeout <= 0:
            raise ValueError("Currency API timeout must be strictly positive.")
        self._timeout = (timeout, timeout)
        self._clock = clock

    def get_rate(self, base: str, quote: str) -> CurrencyRate:
        """Fetch one pair and reject malformed, wrong-pair, or stale responses."""
        if not isinstance(base, str) or not isinstance(quote, str):
            raise CurrencyRateError("Frankfurter: currency codes are invalid.")
        base_code, quote_code = base.strip().upper(), quote.strip().upper()
        if not _is_currency_code(base_code) or not _is_currency_code(quote_code):
            raise CurrencyRateError("Frankfurter: currency codes are invalid.")
        try:
            with requests.Session() as session:
                session.trust_env = False
                response = session.get(
                    f"{_BASE_URL}/{base_code}/{quote_code}",
                    timeout=self._timeout,
                    allow_redirects=False,
                )
        except Timeout as exc:
            raise CurrencyRateError("Frankfurter: request timed out.") from exc
        except RequestException as exc:
            raise CurrencyRateError("Frankfurter: request failed.") from exc

        try:
            response.raise_for_status()
        except HTTPError as exc:
            raise CurrencyRateError(
                f"Frankfurter: HTTP {response.status_code}."
            ) from exc
        if not 200 <= response.status_code < 300:
            raise CurrencyRateError(
                f"Frankfurter: unexpected HTTP {response.status_code}."
            )
        try:
            payload: object = response.json(parse_float=Decimal)
        except (JSONDecodeError, InvalidOperation) as exc:
            raise CurrencyRateError("Frankfurter: invalid JSON response.") from exc
        if not isinstance(payload, dict):
            raise CurrencyRateError("Frankfurter: expected a JSON object.")

        response_base = payload.get("base")
        response_quote = payload.get("quote")
        if response_base != base_code or response_quote != quote_code:
            raise CurrencyRateError("Frankfurter: response pair did not match request.")

        raw_rate = payload.get("rate")
        if isinstance(raw_rate, bool) or not isinstance(raw_rate, (int, Decimal)):
            raise CurrencyRateError("Frankfurter: expected a numeric rate.")
        raw_date = payload.get("date")
        if not isinstance(raw_date, str):
            raise CurrencyRateError("Frankfurter: expected an effective date.")
        try:
            effective_date = date.fromisoformat(raw_date)
            rate = CurrencyRate(
                base_code,
                quote_code,
                Decimal(raw_rate),
                effective_date,
                _SOURCE,
            )
        except (ValueError, InvalidOperation, OverflowError) as exc:
            raise CurrencyRateError("Frankfurter: invalid rate data.") from exc

        now = self._clock()
        if now.tzinfo is None or now.utcoffset() is None:
            raise ValueError("Currency provider clock must return an aware datetime.")
        age = now.astimezone(UTC).date() - rate.effective_date
        if age < timedelta(0) or age > _MAX_REFERENCE_AGE:
            raise CurrencyRateError("Frankfurter: reference rate is stale.")
        return rate


def _is_currency_code(value: str) -> bool:
    return len(value) == 3 and value.isascii() and value.isalpha()
