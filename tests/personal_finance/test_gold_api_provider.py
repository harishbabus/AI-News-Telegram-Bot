import json
from collections.abc import Iterator
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import cast
from unittest.mock import Mock, patch

import pytest
import requests
from requests.exceptions import (
    ConnectionError,
    ConnectTimeout,
    HTTPError,
    JSONDecodeError,
    ReadTimeout,
    RequestException,
)

from personal_finance.commodities.exceptions import CommodityMarketDataError
from personal_finance.commodities.gold_api_provider import GoldApiProvider
from personal_finance.commodities.models import CommoditySymbol
from personal_finance.commodities.provider import CommodityMarketDataProvider


def _response(body: bytes, status: int = 200) -> requests.Response:
    response = requests.Response()
    response.status_code = status
    response.encoding = "utf-8"
    response._content = body
    return response


@pytest.fixture
def quote_payload() -> dict[str, object]:
    return {
        "symbol": "XAU",
        "price": 3639,
        "currency": "USD",
        "updatedAt": "2026-12-04T09:41:44Z",
    }


@pytest.fixture
def http_get() -> Iterator[Mock]:
    with patch.object(requests.Session, "get", autospec=True) as get:
        yield get


@pytest.mark.parametrize(
    ("symbol", "name", "price"),
    [
        (CommoditySymbol.GOLD, "Gold", "3639.010010000000000000001"),
        (CommoditySymbol.SILVER, "Silver", "43.349998"),
    ],
)
def test_returns_exact_domain_quote(
    http_get: Mock, symbol: CommoditySymbol, name: str, price: str
) -> None:
    http_get.return_value = _response(
        (
            f'{{"currency":"USD","currencySymbol":"$","exchangeRate":1.0,'
            f'"name":"{name}","price":{price},"symbol":"{symbol}",'
            '"updatedAt":"2026-12-04T09:41:44Z","updatedAtReadable":"ignored"}'
        ).encode()
    )
    provider: CommodityMarketDataProvider = GoldApiProvider()
    http_get.assert_not_called()

    quote = provider.get_price(symbol)

    assert quote.symbol is symbol
    assert quote.price.as_tuple() == Decimal(price).as_tuple()
    assert quote.currency == "USD"
    assert quote.unit == "troy ounce"
    assert quote.source == "Gold API"
    assert quote.timestamp == datetime(2026, 12, 4, 9, 41, 44, tzinfo=UTC)
    assert quote.timestamp.tzinfo is UTC
    session = http_get.call_args.args[0]
    http_get.assert_called_once_with(
        session,
        f"https://api.gold-api.com/price/{symbol}",
        timeout=(10.0, 10.0),
        allow_redirects=False,
    )
    assert session.trust_env is False
    assert session.auth is None
    assert session.verify is True


def test_accepts_integer_price_and_normalizes_offset(
    http_get: Mock, quote_payload: dict[str, object]
) -> None:
    quote_payload["updatedAt"] = "2026-12-04T15:11:44+05:30"
    http_get.return_value = _response(json.dumps(quote_payload).encode())

    quote = GoldApiProvider(timeout=2.5).get_price(CommoditySymbol.GOLD)

    assert quote.price.as_tuple() == Decimal(3639).as_tuple()
    assert quote.timestamp == datetime(2026, 12, 4, 9, 41, 44, tzinfo=UTC)
    assert quote.timestamp.tzinfo is UTC
    http_get.assert_called_once()
    assert http_get.call_args.kwargs["timeout"] == (2.5, 2.5)


@pytest.mark.parametrize(
    "timeout", [0.0, -1.0, float("inf"), -float("inf"), float("nan"), True]
)
def test_rejects_invalid_timeout(http_get: Mock, timeout: float) -> None:
    with pytest.raises(
        ValueError, match="timeout must be finite and strictly positive"
    ):
        GoldApiProvider(timeout=timeout)
    http_get.assert_not_called()


def test_rejects_unsupported_requested_symbol_without_http(http_get: Mock) -> None:
    symbol = cast(CommoditySymbol, "XPT")
    with pytest.raises(CommodityMarketDataError, match="unsupported commodity symbol"):
        GoldApiProvider().get_price(symbol)
    http_get.assert_not_called()


@pytest.mark.parametrize(
    ("failure", "message"),
    [
        (ConnectionError("private transport detail"), "request failed"),
        (ConnectTimeout("private transport detail"), "request timed out"),
        (ReadTimeout("private transport detail"), "request timed out"),
    ],
)
def test_translates_network_failure_without_retry(
    http_get: Mock, failure: RequestException, message: str
) -> None:
    http_get.side_effect = failure
    with pytest.raises(
        CommodityMarketDataError, match=f"Gold API XAU: {message}"
    ) as result:
        GoldApiProvider().get_price(CommoditySymbol.GOLD)
    assert result.value.__cause__ is failure
    assert "private transport detail" not in str(result.value)
    http_get.assert_called_once()


@pytest.mark.parametrize("status", [400, 404, 429, 500, 503])
def test_translates_http_error_before_decoding_without_retry(
    http_get: Mock, status: int
) -> None:
    response = _response(b"private error response", status)
    http_get.return_value = response
    with (
        patch.object(response, "json", wraps=response.json) as decode,
        pytest.raises(
            CommodityMarketDataError, match=f"Gold API XAU: HTTP {status}"
        ) as result,
    ):
        GoldApiProvider().get_price(CommoditySymbol.GOLD)
    assert isinstance(result.value.__cause__, HTTPError)
    assert "private error response" not in str(result.value)
    decode.assert_not_called()
    http_get.assert_called_once()


def test_rejects_redirect_without_following_it(http_get: Mock) -> None:
    http_get.return_value = _response(b"", 302)
    with pytest.raises(CommodityMarketDataError, match="unexpected HTTP 302"):
        GoldApiProvider().get_price(CommoditySymbol.GOLD)
    assert http_get.call_args.kwargs["allow_redirects"] is False
    http_get.assert_called_once()


@pytest.mark.parametrize(
    ("body", "cause"),
    [
        (b"{bad JSON", JSONDecodeError),
        (b'{"price": 1e9999999999999999999999999}', InvalidOperation),
    ],
)
def test_wraps_invalid_json(
    http_get: Mock, body: bytes, cause: type[Exception]
) -> None:
    http_get.return_value = _response(body)
    with pytest.raises(
        CommodityMarketDataError, match="invalid JSON response"
    ) as result:
        GoldApiProvider().get_price(CommoditySymbol.GOLD)
    assert isinstance(result.value.__cause__, cause)
    http_get.assert_called_once()


@pytest.mark.parametrize("body", [b"[]", b"null"])
def test_rejects_non_object_json(http_get: Mock, body: bytes) -> None:
    http_get.return_value = _response(body)
    with pytest.raises(CommodityMarketDataError, match="expected a JSON object"):
        GoldApiProvider().get_price(CommoditySymbol.GOLD)


@pytest.mark.parametrize(
    ("field", "message"),
    [
        ("symbol", "quote symbol"),
        ("price", "JSON number for price"),
        ("currency", "USD quote currency"),
        ("updatedAt", "updatedAt string"),
    ],
)
def test_rejects_missing_field(
    http_get: Mock, quote_payload: dict[str, object], field: str, message: str
) -> None:
    del quote_payload[field]
    http_get.return_value = _response(json.dumps(quote_payload).encode())
    with pytest.raises(CommodityMarketDataError, match=message):
        GoldApiProvider().get_price(CommoditySymbol.GOLD)


@pytest.mark.parametrize(
    ("field", "value", "message", "cause"),
    [
        ("symbol", 1, "quote symbol", None),
        ("symbol", "XAG", "quote symbol", None),
        ("symbol", "XPT", "quote symbol", None),
        ("price", None, "JSON number for price", None),
        ("price", True, "JSON number for price", None),
        ("price", "3639.01", "JSON number for price", None),
        ("price", float("nan"), "JSON number for price", None),
        ("price", float("inf"), "JSON number for price", None),
        ("price", -float("inf"), "JSON number for price", None),
        ("price", 0, "finite and strictly positive", ValueError),
        ("price", -1, "finite and strictly positive", ValueError),
        ("currency", 1, "USD quote currency", None),
        ("currency", "EUR", "USD quote currency", None),
        ("updatedAt", 1700000000, "updatedAt string", None),
        ("updatedAt", "invalid", "timezone-aware updatedAt", ValueError),
        ("updatedAt", "2026-12-04T09:41:44", "timezone-aware updatedAt", ValueError),
        (
            "updatedAt",
            "0001-01-01T00:00:00+01:00",
            "timezone-aware updatedAt",
            OverflowError,
        ),
    ],
)
def test_rejects_invalid_field(
    http_get: Mock,
    quote_payload: dict[str, object],
    field: str,
    value: object,
    message: str,
    cause: type[Exception] | None,
) -> None:
    quote_payload[field] = value
    http_get.return_value = _response(json.dumps(quote_payload).encode())
    with pytest.raises(CommodityMarketDataError, match=message) as result:
        GoldApiProvider().get_price(CommoditySymbol.GOLD)
    if cause is None:
        assert result.value.__cause__ is None
    else:
        assert isinstance(result.value.__cause__, cause)
