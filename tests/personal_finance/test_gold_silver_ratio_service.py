from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from personal_finance.commodities.exceptions import CommodityMarketDataError
from personal_finance.commodities.models import (
    CommodityPrice,
    CommoditySymbol,
    GoldSilverRatio,
)
from personal_finance.commodities.provider import CommodityMarketDataProvider
from personal_finance.commodities.service import GoldSilverRatioService

GOLD_UPDATED = datetime(2026, 12, 4, 9, 41, tzinfo=UTC)
SILVER_UPDATED = GOLD_UPDATED + timedelta(seconds=30)
CALCULATED_AT = SILVER_UPDATED + timedelta(seconds=15)


class InMemoryProvider:
    def __init__(
        self,
        events: list[str],
        *,
        gold: CommodityPrice | CommodityMarketDataError,
        silver: CommodityPrice | CommodityMarketDataError,
    ) -> None:
        self._events = events
        self._quotes = {CommoditySymbol.GOLD: gold, CommoditySymbol.SILVER: silver}

    def get_price(self, symbol: CommoditySymbol) -> CommodityPrice:
        self._events.append(symbol)
        quote = self._quotes[symbol]
        if isinstance(quote, CommodityMarketDataError):
            raise quote
        return quote


@pytest.fixture
def gold() -> CommodityPrice:
    return CommodityPrice(
        CommoditySymbol.GOLD, Decimal("3.015"), "USD", "troy ounce", GOLD_UPDATED, "A"
    )


@pytest.fixture
def silver(gold: CommodityPrice) -> CommodityPrice:
    return replace(
        gold,
        symbol=CommoditySymbol.SILVER,
        price=Decimal("1.005"),
        timestamp=SILVER_UPDATED,
        source="B",
    )


def test_calculates_ratio_with_original_quotes_after_both_retrievals(
    gold: CommodityPrice, silver: CommodityPrice
) -> None:
    events: list[str] = []
    provider: CommodityMarketDataProvider = InMemoryProvider(
        events, gold=gold, silver=silver
    )

    def clock() -> datetime:
        events.append("clock")
        return CALCULATED_AT

    result = GoldSilverRatioService(provider, clock=clock).calculate()

    assert events == [CommoditySymbol.GOLD, CommoditySymbol.SILVER, "clock"]
    assert events[0] is CommoditySymbol.GOLD
    assert events[1] is CommoditySymbol.SILVER
    assert isinstance(result, GoldSilverRatio)
    assert result.ratio == Decimal("3")
    assert result.gold is gold
    assert result.silver is silver
    assert result.gold.timestamp == GOLD_UPDATED
    assert result.silver.timestamp == SILVER_UPDATED
    assert result.gold.source == "A"
    assert result.silver.source == "B"
    assert result.calculated_at == CALCULATED_AT


def test_default_clock_uses_current_aware_utc_time(
    gold: CommodityPrice, silver: CommodityPrice
) -> None:
    provider = InMemoryProvider([], gold=gold, silver=silver)
    before = datetime.now(UTC)

    result = GoldSilverRatioService(provider).calculate()

    assert result.calculated_at.tzinfo is UTC
    assert before <= result.calculated_at <= datetime.now(UTC)


@pytest.mark.parametrize(
    ("failed_symbol", "expected_requests"),
    [
        (CommoditySymbol.GOLD, [CommoditySymbol.GOLD]),
        (CommoditySymbol.SILVER, [CommoditySymbol.GOLD, CommoditySymbol.SILVER]),
    ],
)
def test_propagates_retrieval_failure_without_calculating(
    gold: CommodityPrice,
    silver: CommodityPrice,
    failed_symbol: CommoditySymbol,
    expected_requests: list[CommoditySymbol],
) -> None:
    events: list[str] = []
    failure = CommodityMarketDataError("Quote unavailable.")
    provider = InMemoryProvider(
        events,
        gold=failure if failed_symbol is CommoditySymbol.GOLD else gold,
        silver=failure if failed_symbol is CommoditySymbol.SILVER else silver,
    )

    def clock() -> datetime:
        pytest.fail("The clock must not be called after a retrieval failure.")

    with pytest.raises(CommodityMarketDataError) as raised:
        GoldSilverRatioService(provider, clock=clock).calculate()

    assert raised.value is failure
    assert events == expected_requests


@pytest.mark.parametrize(
    ("case", "message"),
    [
        ("gold symbol", "Gold quote must use the GOLD symbol"),
        ("silver symbol", "Silver quote must use the SILVER symbol"),
        ("currency", "must use the same currency"),
        ("unit", "must use the same unit"),
    ],
)
def test_propagates_domain_validation_for_incompatible_quotes(
    gold: CommodityPrice, silver: CommodityPrice, case: str, message: str
) -> None:
    quotes = {
        "gold symbol": (replace(gold, symbol=CommoditySymbol.SILVER), silver),
        "silver symbol": (gold, replace(silver, symbol=CommoditySymbol.GOLD)),
        "currency": (gold, replace(silver, currency="EUR")),
        "unit": (gold, replace(silver, unit="gram")),
    }
    gold_quote, silver_quote = quotes[case]
    events: list[str] = []
    provider = InMemoryProvider(events, gold=gold_quote, silver=silver_quote)

    with pytest.raises(ValueError, match=message):
        GoldSilverRatioService(provider, clock=lambda: CALCULATED_AT).calculate()

    assert events == [CommoditySymbol.GOLD, CommoditySymbol.SILVER]


def test_domain_rejects_naive_calculation_timestamp(
    gold: CommodityPrice, silver: CommodityPrice
) -> None:
    provider = InMemoryProvider([], gold=gold, silver=silver)
    naive = CALCULATED_AT.replace(tzinfo=None)

    with pytest.raises(
        ValueError, match="Calculation timestamp must be timezone-aware"
    ):
        GoldSilverRatioService(provider, clock=lambda: naive).calculate()
