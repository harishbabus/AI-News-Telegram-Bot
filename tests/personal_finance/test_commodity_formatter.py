from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone
from decimal import ROUND_DOWN, Decimal, localcontext

import pytest

from personal_finance.commodities.formatter import format_gold_silver_ratio
from personal_finance.commodities.models import (
    CommodityPrice,
    CommoditySymbol,
    GoldSilverRatio,
)

UPDATED_AT = datetime(2026, 12, 4, 9, 41, 44, tzinfo=UTC)
CALCULATED_AT = UPDATED_AT + timedelta(minutes=5)


@pytest.fixture
def ratio() -> GoldSilverRatio:
    gold = CommodityPrice(
        symbol=CommoditySymbol.GOLD,
        price=Decimal("3639.01001"),
        currency="USD",
        unit="troy ounce",
        timestamp=UPDATED_AT,
        source="Gold API",
    )
    silver = replace(
        gold,
        symbol=CommoditySymbol.SILVER,
        price=Decimal("43.349998"),
    )
    return GoldSilverRatio(gold, silver, CALCULATED_AT)


def test_formats_complete_commodities_section(ratio: GoldSilverRatio) -> None:
    assert format_gold_silver_ratio(ratio) == """COMMODITIES

Gold: $3,639.01 / troy oz
Silver: $43.35 / troy oz

Gold–Silver Ratio: 83.94

One troy ounce of gold is equivalent in value to 83.94 troy ounces of silver.

Source: Gold API

Gold updated: 2026-12-04 15:11:44 IST
Silver updated: 2026-12-04 15:11:44 IST"""


@pytest.mark.parametrize(
    ("gold", "silver", "gold_display", "silver_display", "ratio_display"),
    [
        ("2.675", "1.000", "$2.68", "$1.00", "2.68"),
        ("2.01", "2.005", "$2.01", "$2.01", "1.00"),
        ("1.004", "0.995", "$1.00", "$1.00", "1.01"),
        ("1.004999999999999999999999999999999999", "1", "$1.00", "$1.00", "1.00"),
        ("1.005000000000000000000000000000000001", "1", "$1.01", "$1.00", "1.01"),
        ("1.005", "1", "$1.01", "$1.00", "1.01"),
        (
            "9999999999999999999999999999999.995",
            "1",
            "$10,000,000,000,000,000,000,000,000,000,000.00",
            "$1.00",
            "10,000,000,000,000,000,000,000,000,000,000.00",
        ),
        ("100", "0.001", "$100.00", "<$0.01", "100,000.00"),
        ("0.0049", "1", "<$0.01", "$1.00", "<0.01"),
        ("0.005", "1", "$0.01", "$1.00", "0.01"),
    ],
)
def test_displays_prices_and_the_unrounded_ratio(
    ratio: GoldSilverRatio,
    gold: str,
    silver: str,
    gold_display: str,
    silver_display: str,
    ratio_display: str,
) -> None:
    quotes = replace(
        ratio,
        gold=replace(ratio.gold, price=Decimal(gold)),
        silver=replace(ratio.silver, price=Decimal(silver)),
    )

    result = format_gold_silver_ratio(quotes)

    assert f"Gold: {gold_display} / troy oz" in result
    assert f"Silver: {silver_display} / troy oz" in result
    assert f"Gold–Silver Ratio: {ratio_display}\n" in result


def test_explains_small_positive_ratio(ratio: GoldSilverRatio) -> None:
    quotes = replace(ratio, gold=replace(ratio.gold, price=Decimal("0.001")))

    assert (
        "One troy ounce of gold is equivalent in value to "
        "less than 0.01 troy ounces of silver." in format_gold_silver_ratio(quotes)
    )


def test_uses_alternative_currency_unit_and_distinct_sources(
    ratio: GoldSilverRatio,
) -> None:
    quotes = replace(
        ratio,
        gold=replace(
            ratio.gold, currency="EUR", unit="gram", source="Alpha & Partners"
        ),
        silver=replace(
            ratio.silver, currency="EUR", unit="gram", source="Provider <Beta>"
        ),
    )

    result = format_gold_silver_ratio(quotes)

    assert "Gold: EUR 3,639.01 / gram\nSilver: EUR 43.35 / gram" in result
    assert (
        "One unit of gold (gram) is equivalent in value to 83.94 units of silver (gram)."
        in result
    )
    assert "Gold source: Alpha & Partners\nSilver source: Provider <Beta>" in result


def test_displays_each_quote_timestamp_across_ist_date_rollover(
    ratio: GoldSilverRatio,
) -> None:
    gold_time = datetime(2026, 12, 4, 18, 29, 59, tzinfo=UTC)
    silver_time = datetime(2026, 12, 4, 20, 30, tzinfo=timezone(timedelta(hours=2)))
    quotes = replace(
        ratio,
        gold=replace(ratio.gold, timestamp=gold_time),
        silver=replace(ratio.silver, timestamp=silver_time),
    )

    result = format_gold_silver_ratio(quotes)

    assert "Gold updated: 2026-12-04 23:59:59 IST" in result
    assert "Silver updated: 2026-12-05 00:00:00 IST" in result
    assert quotes.gold.timestamp is gold_time
    assert quotes.silver.timestamp is silver_time


def test_is_deterministic_under_changed_decimal_context(ratio: GoldSilverRatio) -> None:
    expected = format_gold_silver_ratio(ratio)
    original_gold = ratio.gold.price
    original_silver = ratio.silver.price

    with localcontext(prec=2, rounding=ROUND_DOWN) as ambient:
        assert format_gold_silver_ratio(ratio) == expected
        assert ambient.prec == 2
        assert ambient.rounding == ROUND_DOWN

    assert ratio.gold.price is original_gold
    assert ratio.silver.price is original_silver
    assert ratio.gold.timestamp is UPDATED_AT
    assert ratio.silver.timestamp is UPDATED_AT
    assert ratio.calculated_at is CALCULATED_AT
