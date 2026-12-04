from dataclasses import FrozenInstanceError, replace
from datetime import UTC, datetime, timedelta, timezone, tzinfo
from decimal import Decimal, localcontext

import pytest

from personal_finance.commodities.models import (
    CommodityPrice,
    CommoditySymbol,
    GoldSilverRatio,
)

QUOTE_TIME = datetime(2026, 12, 4, 1, 30, tzinfo=UTC)
CALCULATED_AT = datetime(2026, 12, 4, 1, 35, tzinfo=UTC)


class NoOffsetTimezone(tzinfo):
    def utcoffset(self, dt: datetime | None) -> None:
        return None

    def dst(self, dt: datetime | None) -> None:
        return None

    def tzname(self, dt: datetime | None) -> None:
        return None


@pytest.fixture
def gold() -> CommodityPrice:
    return CommodityPrice(
        symbol=CommoditySymbol.GOLD,
        price=Decimal("4200.00"),
        currency="EUR",
        unit="gram",
        timestamp=QUOTE_TIME,
        source="Test market data",
    )


@pytest.fixture
def silver(gold: CommodityPrice) -> CommodityPrice:
    return replace(gold, symbol=CommoditySymbol.SILVER, price=Decimal("52.50"))


@pytest.mark.parametrize(
    ("symbol", "code"),
    [(CommoditySymbol.GOLD, "XAU"), (CommoditySymbol.SILVER, "XAG")],
)
def test_commodity_symbol_codes(symbol: CommoditySymbol, code: str) -> None:
    assert str(symbol) == code
    assert CommoditySymbol(code) is symbol


def test_commodity_price_stores_quote_fields(gold: CommodityPrice) -> None:
    assert gold.symbol is CommoditySymbol.GOLD
    assert gold.price == Decimal("4200.00")
    assert gold.currency == "EUR"
    assert gold.unit == "gram"
    assert gold.timestamp == QUOTE_TIME
    assert gold.source == "Test market data"
    assert not hasattr(gold, "__dict__")


@pytest.mark.parametrize("price", ["0", "-1", "NaN", "sNaN", "Infinity", "-Infinity"])
def test_commodity_price_rejects_invalid_prices(
    gold: CommodityPrice, price: str
) -> None:
    with pytest.raises(ValueError, match="Price must be finite and strictly positive"):
        replace(gold, price=Decimal(price))


@pytest.mark.parametrize(
    ("currency", "unit", "source", "field"),
    [
        ("", "gram", "Test source", "Currency"),
        (" \t", "gram", "Test source", "Currency"),
        ("EUR", "", "Test source", "Unit"),
        ("EUR", " \t", "Test source", "Unit"),
        ("EUR", "gram", "", "Source"),
        ("EUR", "gram", " \t", "Source"),
    ],
)
def test_commodity_price_rejects_blank_fields(
    gold: CommodityPrice, currency: str, unit: str, source: str, field: str
) -> None:
    with pytest.raises(ValueError, match=f"{field} must not be blank"):
        replace(gold, currency=currency, unit=unit, source=source)


@pytest.mark.parametrize("zone", [None, NoOffsetTimezone()])
def test_commodity_price_rejects_timestamp_without_offset(
    gold: CommodityPrice, zone: tzinfo | None
) -> None:
    with pytest.raises(ValueError, match="Quote timestamp must be timezone-aware"):
        replace(gold, timestamp=QUOTE_TIME.replace(tzinfo=zone))


def test_commodity_price_accepts_non_utc_timestamp(gold: CommodityPrice) -> None:
    zone = timezone(timedelta(hours=5, minutes=30))
    timestamp = QUOTE_TIME.astimezone(zone)

    assert replace(gold, timestamp=timestamp).timestamp.tzinfo is zone


def test_commodity_price_is_immutable(gold: CommodityPrice) -> None:
    with pytest.raises(FrozenInstanceError):
        gold.price = Decimal("1")  # type: ignore[misc]


def test_gold_silver_ratio_stores_inputs_and_calculates_ratio(
    gold: CommodityPrice, silver: CommodityPrice
) -> None:
    result = GoldSilverRatio(gold, silver, CALCULATED_AT)

    assert result.gold is gold
    assert result.silver is silver
    assert result.calculated_at == CALCULATED_AT
    assert isinstance(result.ratio, Decimal)
    assert result.ratio == Decimal("80")
    assert not hasattr(result, "__dict__")


def test_gold_silver_ratio_calculates_fraction_without_display_rounding(
    gold: CommodityPrice, silver: CommodityPrice
) -> None:
    result = GoldSilverRatio(
        replace(gold, price=Decimal("10")),
        replace(silver, price=Decimal("3")),
        CALCULATED_AT,
    )

    with localcontext(prec=16):
        assert result.ratio == Decimal("3.333333333333333")


def test_gold_silver_ratio_rejects_wrong_gold_symbol(silver: CommodityPrice) -> None:
    with pytest.raises(ValueError, match="Gold quote must use the GOLD symbol"):
        GoldSilverRatio(silver, silver, CALCULATED_AT)


def test_gold_silver_ratio_rejects_wrong_silver_symbol(gold: CommodityPrice) -> None:
    with pytest.raises(ValueError, match="Silver quote must use the SILVER symbol"):
        GoldSilverRatio(gold, gold, CALCULATED_AT)


def test_gold_silver_ratio_rejects_currency_mismatch(
    gold: CommodityPrice, silver: CommodityPrice
) -> None:
    with pytest.raises(ValueError, match="must use the same currency"):
        GoldSilverRatio(gold, replace(silver, currency="USD"), CALCULATED_AT)


def test_gold_silver_ratio_rejects_unit_mismatch(
    gold: CommodityPrice, silver: CommodityPrice
) -> None:
    with pytest.raises(ValueError, match="must use the same unit"):
        GoldSilverRatio(gold, replace(silver, unit="troy ounce"), CALCULATED_AT)


@pytest.mark.parametrize("zone", [None, NoOffsetTimezone()])
def test_gold_silver_ratio_rejects_timestamp_without_offset(
    gold: CommodityPrice, silver: CommodityPrice, zone: tzinfo | None
) -> None:
    with pytest.raises(
        ValueError, match="Calculation timestamp must be timezone-aware"
    ):
        GoldSilverRatio(gold, silver, CALCULATED_AT.replace(tzinfo=zone))


def test_gold_silver_ratio_is_immutable(
    gold: CommodityPrice, silver: CommodityPrice
) -> None:
    result = GoldSilverRatio(gold, silver, CALCULATED_AT)

    with pytest.raises(FrozenInstanceError):
        result.calculated_at = QUOTE_TIME  # type: ignore[misc]
