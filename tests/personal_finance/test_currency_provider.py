from datetime import UTC, date, datetime
from decimal import Decimal
from json import dumps, loads
from unittest.mock import patch

import pytest
import requests

from personal_finance.currency.models import CurrencyRate
from personal_finance.currency.provider import (
    CurrencyRateError,
    FrankfurterCurrencyProvider,
)

NOW = datetime(2026, 12, 7, 12, tzinfo=UTC)
PAYLOAD = {"date": "2026-12-07", "base": "USD", "quote": "INR", "rate": 92.8}


class Response:
    status_code = 200

    def __init__(self, payload: object) -> None:
        self.payload = payload

    def raise_for_status(self) -> None:
        return None

    def json(self, **kwargs: object) -> object:
        assert kwargs == {"parse_float": Decimal}
        return loads(dumps(self.payload), parse_float=Decimal)


class Session:
    trust_env = True

    def __init__(self, response: Response) -> None:
        self.response = response

    def __enter__(self) -> "Session":
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def get(self, url: str, **kwargs: object) -> Response:
        assert url == "https://api.frankfurter.dev/v2/rate/USD/INR"
        assert kwargs == {"timeout": (10, 10), "allow_redirects": False}
        assert self.trust_env is False
        return self.response


def _provider() -> FrankfurterCurrencyProvider:
    return FrankfurterCurrencyProvider(clock=lambda: NOW)


def test_parses_dated_usd_inr_rate_as_decimal() -> None:
    with patch("personal_finance.currency.provider.requests.Session") as factory:
        factory.return_value = Session(Response(PAYLOAD))
        rate = _provider().get_rate("usd", "inr")

    assert rate == CurrencyRate(
        "USD", "INR", Decimal("92.8"), date(2026, 12, 7), "Frankfurter"
    )
    factory.assert_called_once_with()


@pytest.mark.parametrize(
    "payload",
    [
        [],
        {**PAYLOAD, "rate": None},
        {**PAYLOAD, "rate": True},
        {**PAYLOAD, "rate": 0},
        {**PAYLOAD, "rate": -1},
        {**PAYLOAD, "rate": float("inf")},
        {**PAYLOAD, "date": "not-a-date"},
        {**PAYLOAD, "date": None},
        {**PAYLOAD, "base": "EUR"},
        {**PAYLOAD, "quote": "USD"},
    ],
)
def test_rejects_invalid_rate_payloads(payload: object) -> None:
    with patch("personal_finance.currency.provider.requests.Session") as factory:
        factory.return_value = Session(Response(payload))
        with pytest.raises(CurrencyRateError):
            _provider().get_rate("USD", "INR")


@pytest.mark.parametrize("effective_date", ["2026-12-02", "2026-12-01", "2026-12-08"])
def test_rejects_reference_rates_older_than_four_days_or_future(
    effective_date: str,
) -> None:
    payload = {**PAYLOAD, "date": effective_date}
    with patch("personal_finance.currency.provider.requests.Session") as factory:
        factory.return_value = Session(Response(payload))
        with pytest.raises(CurrencyRateError, match="stale"):
            _provider().get_rate("USD", "INR")


def test_accepts_previous_business_day_within_reference_window() -> None:
    payload = {**PAYLOAD, "date": "2026-12-04"}
    with patch("personal_finance.currency.provider.requests.Session") as factory:
        factory.return_value = Session(Response(payload))
        rate = _provider().get_rate("USD", "INR")

    assert rate.effective_date == date(2026, 12, 4)


def test_maps_network_failure_without_exposing_request_details() -> None:
    with patch(
        "personal_finance.currency.provider.requests.Session",
        side_effect=requests.Timeout("secret-url-response"),
    ):
        with pytest.raises(CurrencyRateError, match="timed out") as raised:
            _provider().get_rate("USD", "INR")

    assert "secret-url-response" not in str(raised.value)


@pytest.mark.parametrize("base,quote", [("US", "INR"), ("USD", "INR1")])
def test_rejects_invalid_currency_codes_before_request(base: str, quote: str) -> None:
    with patch("personal_finance.currency.provider.requests.Session") as factory:
        with pytest.raises(CurrencyRateError, match="codes are invalid"):
            _provider().get_rate(base, quote)
    factory.assert_not_called()


def test_currency_rate_model_validates_pair_and_value() -> None:
    with pytest.raises(ValueError, match="uppercase"):
        CurrencyRate("usd", "INR", Decimal("1"), date(2026, 12, 7), "Test")
    with pytest.raises(ValueError, match="strictly positive"):
        CurrencyRate("USD", "INR", Decimal("0"), date(2026, 12, 7), "Test")


def test_provider_clock_must_be_aware() -> None:
    provider = FrankfurterCurrencyProvider(clock=lambda: datetime(2026, 12, 7))
    with patch("personal_finance.currency.provider.requests.Session") as factory:
        factory.return_value = Session(Response(PAYLOAD))
        with pytest.raises(ValueError, match="aware datetime"):
            provider.get_rate("USD", "INR")
