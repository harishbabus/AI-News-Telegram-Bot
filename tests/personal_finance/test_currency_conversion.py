from datetime import UTC, date, datetime
from decimal import ROUND_DOWN, Decimal, localcontext

import pytest

from personal_finance.commodities.formatter import format_gold_silver_ratio
from personal_finance.commodities.models import (
    CommodityPrice,
    CommoditySymbol,
    GoldSilverRatio,
)
from personal_finance.currency.conversion import (
    TROY_OUNCE_GRAMS,
    gold_usd_per_troy_ounce_to_inr_per_10g,
    silver_usd_per_troy_ounce_to_inr_per_kg,
)
from personal_finance.currency.formatter import (
    format_currency_section,
    format_inr_amount,
)
from personal_finance.currency.models import CurrencyRate
from personal_finance.report import (
    FinanceReportSection,
    compose_personal_finance_report,
)

RATE = CurrencyRate("USD", "INR", Decimal("90"), date(2026, 12, 7), "Frankfurter")
EUR_RATE = CurrencyRate(
    "EUR", "INR", Decimal("108.65"), date(2026, 12, 7), "Frankfurter"
)
OTHER_DATE_EUR_RATE = CurrencyRate(
    "EUR", "INR", Decimal("108.65"), date(2026, 12, 6), "Frankfurter"
)


def test_uses_exact_troy_ounce_constant_and_converts_gold_and_silver() -> None:
    assert TROY_OUNCE_GRAMS == Decimal("31.1034768")
    with localcontext(prec=80):
        assert (
            gold_usd_per_troy_ounce_to_inr_per_10g(Decimal("3780.67"), RATE)
            == Decimal("3780.67") * Decimal("90") * Decimal("10") / TROY_OUNCE_GRAMS
        )
        assert (
            silver_usd_per_troy_ounce_to_inr_per_kg(Decimal("45.92"), RATE)
            == Decimal("45.92") * Decimal("90") * Decimal("1000") / TROY_OUNCE_GRAMS
        )


def test_conversions_ignore_ambient_decimal_context() -> None:
    with localcontext(prec=2, rounding=ROUND_DOWN):
        gold = gold_usd_per_troy_ounce_to_inr_per_10g(Decimal("3780.67"), RATE)
        silver = silver_usd_per_troy_ounce_to_inr_per_kg(Decimal("45.92"), RATE)
    assert format_inr_amount(gold) == "₹1,09,396.23"
    assert format_inr_amount(silver) == "₹1,32,872.61"


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (Decimal("0"), "₹0.00"),
        (Decimal("999.995"), "₹1,000.00"),
        (Decimal("12345678.905"), "₹1,23,45,678.91"),
    ],
)
def test_formats_inr_with_paise_rounding_and_indian_grouping(
    value: Decimal, expected: str
) -> None:
    assert format_inr_amount(value) == expected


def test_formats_currency_reference_date_and_attribution() -> None:
    assert format_currency_section(RATE, EUR_RATE).content == (
        "CURRENCY\n"
        "USD/INR: ₹90.00\n"
        "EUR/INR: ₹108.65\n"
        "Rate date: 07 Dec 2026\n"
        "Source: Frankfurter"
    )


def test_reports_currency_unavailable_without_a_fallback_rate() -> None:
    assert format_currency_section(None, None).content == (
        "CURRENCY\nUSD/INR: Unavailable\nEUR/INR: Unavailable"
    )


def test_formats_independent_rate_dates_when_effective_dates_differ() -> None:
    assert format_currency_section(RATE, OTHER_DATE_EUR_RATE).content == (
        "CURRENCY\n"
        "USD/INR: ₹90.00\n"
        "EUR/INR: ₹108.65\n"
        "USD/INR rate date: 07 Dec 2026\n"
        "EUR/INR rate date: 06 Dec 2026\n"
        "Source: Frankfurter"
    )


def test_currency_pairs_fail_independently_in_report() -> None:
    assert format_currency_section(RATE, None).content == (
        "CURRENCY\n"
        "USD/INR: ₹90.00\n"
        "EUR/INR: Unavailable\n"
        "USD/INR rate date: 07 Dec 2026\n"
        "Source: Frankfurter"
    )
    assert format_currency_section(None, EUR_RATE).content == (
        "CURRENCY\n"
        "USD/INR: Unavailable\n"
        "EUR/INR: ₹108.65\n"
        "EUR/INR rate date: 07 Dec 2026\n"
        "Source: Frankfurter"
    )


def test_rejects_wrong_pair_in_currency_report() -> None:
    eur_usd = CurrencyRate("EUR", "USD", Decimal("1.1"), date(2026, 12, 7), "Test")
    with pytest.raises(ValueError, match="USD/INR"):
        format_currency_section(eur_usd, None)
    with pytest.raises(ValueError, match="EUR/INR"):
        format_currency_section(RATE, eur_usd)


def test_generates_requested_compact_daily_report_example() -> None:
    gold = CommodityPrice(
        CommoditySymbol.GOLD,
        Decimal("3780.67"),
        "USD",
        "troy ounce",
        datetime(2026, 12, 7, 10, 11, 50, tzinfo=UTC),
        "Gold API",
    )
    silver = CommodityPrice(
        CommoditySymbol.SILVER,
        Decimal("45.92"),
        "USD",
        "troy ounce",
        datetime(2026, 12, 7, 10, 11, 49, tzinfo=UTC),
        "Gold API",
    )
    ratio = GoldSilverRatio(gold, silver, datetime(2026, 12, 7, 10, 12, tzinfo=UTC))
    gold_inr = gold_usd_per_troy_ounce_to_inr_per_10g(gold.price, RATE)
    silver_inr = silver_usd_per_troy_ounce_to_inr_per_kg(silver.price, RATE)
    report = compose_personal_finance_report(
        date(2026, 12, 7),
        (
            FinanceReportSection(
                format_gold_silver_ratio(
                    ratio,
                    gold_inr_per_10g=gold_inr,
                    silver_inr_per_kg=silver_inr,
                    compact=True,
                )
            ),
            format_currency_section(RATE, EUR_RATE),
        ),
    )

    assert report == """PERSONAL FINANCE — DAILY UPDATE

Report date: 07 December 2026

COMMODITIES

Gold: $3,780.67 / troy oz
₹1,09,396.23 / 10 g
Updated: 2026-12-07 15:41:50 IST

Silver: $45.92 / troy oz
₹1,32,872.61 / kg
Updated: 2026-12-07 15:41:49 IST

Gold–Silver Ratio: 82.33

INR values are converted international spot prices.

CURRENCY
USD/INR: ₹90.00
EUR/INR: ₹108.65
Rate date: 07 Dec 2026
Source: Frankfurter"""
