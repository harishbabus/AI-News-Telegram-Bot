from collections.abc import Iterator
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from unittest.mock import Mock, patch

import pytest

from personal_finance.commodities.feature import (
    AcceptedGoldSilverRatio,
    GoldSilverRatioFeature,
    GoldSilverRatioFeatureResult,
    RejectedGoldSilverRatio,
)
from personal_finance.commodities.formatter import format_gold_silver_ratio
from personal_finance.commodities.freshness import (
    QuoteFreshnessAssessment,
    QuoteFreshnessIssue,
    QuoteFreshnessPolicy,
)
from personal_finance.commodities.models import (
    CommodityPrice,
    CommoditySymbol,
    GoldSilverRatio,
)
from personal_finance.commodities.result_formatter import (
    format_gold_silver_ratio_result,
)
from personal_finance.commodities.service import GoldSilverRatioService
from personal_finance.report import (
    FinanceReportSection,
    compose_personal_finance_report,
)

REPORT_DATE = date(2026, 12, 4)
UPDATED_AT = datetime(2026, 12, 4, 9, 41, 44, tzinfo=UTC)
CALCULATED_AT = UPDATED_AT + timedelta(seconds=16)
ZERO = timedelta()


@pytest.fixture
def ratio() -> GoldSilverRatio:
    gold = CommodityPrice(
        CommoditySymbol.GOLD,
        Decimal("3639.01001"),
        "USD",
        "troy ounce",
        UPDATED_AT,
        "Gold API",
    )
    silver = replace(gold, symbol=CommoditySymbol.SILVER, price=Decimal("43.349998"))
    return GoldSilverRatio(gold, silver, CALCULATED_AT)


@pytest.fixture
def accepted_formatter() -> Iterator[Mock]:
    with patch(
        "personal_finance.commodities.result_formatter.format_gold_silver_ratio",
        wraps=format_gold_silver_ratio,
    ) as formatter:
        yield formatter


class InMemoryProvider:
    def __init__(self, ratio: GoldSilverRatio) -> None:
        self.quotes = {
            CommoditySymbol.GOLD: ratio.gold,
            CommoditySymbol.SILVER: ratio.silver,
        }

    def get_price(self, symbol: CommoditySymbol) -> CommodityPrice:
        return self.quotes[symbol]


def _evaluate(ratio: GoldSilverRatio) -> GoldSilverRatioFeatureResult:
    service = GoldSilverRatioService(
        InMemoryProvider(ratio), clock=lambda: CALCULATED_AT
    )
    # Explicit limits for offline tests only.
    policy = QuoteFreshnessPolicy(
        timedelta(seconds=60), timedelta(seconds=10), timedelta(seconds=3)
    )
    return GoldSilverRatioFeature(service, policy).evaluate()


def test_accepted_result_delegates_and_preserves_literal_small_value(
    ratio: GoldSilverRatio, accepted_formatter: Mock
) -> None:
    small_ratio = replace(ratio, gold=replace(ratio.gold, price=Decimal("0.001")))
    result = _evaluate(small_ratio)
    assert isinstance(result, AcceptedGoldSilverRatio)

    section = format_gold_silver_ratio_result(result)

    accepted_formatter.assert_called_once_with(result.ratio)
    assert isinstance(section, FinanceReportSection)
    assert section.content == format_gold_silver_ratio(result.ratio)
    assert "Gold: <$0.01 / troy oz" in section.content
    assert "Gold–Silver Ratio: <0.01" in section.content


@pytest.mark.parametrize(
    ("issue", "line"),
    [
        (QuoteFreshnessIssue.GOLD_QUOTE_STALE, "Gold quote exceeds the permitted age."),
        (
            QuoteFreshnessIssue.SILVER_QUOTE_STALE,
            "Silver quote exceeds the permitted age.",
        ),
        (
            QuoteFreshnessIssue.TIMESTAMP_SKEW_EXCEEDED,
            "Gold and silver timestamps differ beyond the permitted limit.",
        ),
        (
            QuoteFreshnessIssue.GOLD_TIMESTAMP_IN_FUTURE,
            "Gold quote timestamp is ahead of the permitted time tolerance.",
        ),
        (
            QuoteFreshnessIssue.SILVER_TIMESTAMP_IN_FUTURE,
            "Silver quote timestamp is ahead of the permitted time tolerance.",
        ),
    ],
)
def test_rejected_result_presents_each_issue(
    ratio: GoldSilverRatio, issue: QuoteFreshnessIssue, line: str
) -> None:
    assessment = QuoteFreshnessAssessment(ZERO, ZERO, ZERO, (issue,))
    result = RejectedGoldSilverRatio(ratio, assessment)

    section = format_gold_silver_ratio_result(result)

    assert f"Reasons:\n- {line}\n\n" in section.content


def test_rejected_section_uses_distinct_sources_and_never_formats_prices(
    ratio: GoldSilverRatio, accepted_formatter: Mock
) -> None:
    quotes = replace(
        ratio,
        gold=replace(
            ratio.gold, source="Metals & Co", timestamp=UPDATED_AT - timedelta(hours=1)
        ),
        silver=replace(ratio.silver, source="Provider <Beta>"),
    )
    result = _evaluate(quotes)
    assert isinstance(result, RejectedGoldSilverRatio)

    section = format_gold_silver_ratio_result(result)

    accepted_formatter.assert_not_called()
    assert "Gold source: Metals & Co\nSilver source: Provider <Beta>" in section.content
    assert "Gold updated: 2026-12-04 14:11:44 IST" in section.content
    assert "Silver updated: 2026-12-04 15:11:44 IST" in section.content
    assert "Gold–Silver Ratio: Unavailable" in section.content
    assert "$" not in section.content
    assert "83.94" not in section.content
    assert section.content.endswith("The current ratio has been omitted.")


def test_offline_pipeline_composes_complete_accepted_report(
    ratio: GoldSilverRatio,
) -> None:
    result = _evaluate(ratio)
    assert isinstance(result, AcceptedGoldSilverRatio)

    report = compose_personal_finance_report(
        REPORT_DATE, [format_gold_silver_ratio_result(result)]
    )

    assert report == """PERSONAL FINANCE — DAILY UPDATE

Report date: 04 December 2026

━━━━━━━━━━━━━━━━━━━━━━━━

COMMODITIES

Gold: $3,639.01 / troy oz
Silver: $43.35 / troy oz

Gold–Silver Ratio: 83.94

One troy ounce of gold is equivalent in value to 83.94 troy ounces of silver.

Source: Gold API

Gold updated: 2026-12-04 15:11:44 IST
Silver updated: 2026-12-04 15:11:44 IST

━━━━━━━━━━━━━━━━━━━━━━━━"""


def test_offline_pipeline_composes_rejected_report_with_optional_other_section(
    ratio: GoldSilverRatio,
) -> None:
    old_gold = replace(ratio.gold, timestamp=datetime(2026, 12, 4, 9, tzinfo=UTC))
    result = _evaluate(replace(ratio, gold=old_gold))
    assert isinstance(result, RejectedGoldSilverRatio)
    section = format_gold_silver_ratio_result(result)

    report = compose_personal_finance_report(REPORT_DATE, [section])

    assert report == """PERSONAL FINANCE — DAILY UPDATE

Report date: 04 December 2026

━━━━━━━━━━━━━━━━━━━━━━━━

COMMODITIES

Gold–Silver Ratio: Unavailable

Market data freshness requirements were not met.

Reasons:
- Gold quote exceeds the permitted age.
- Gold and silver timestamps differ beyond the permitted limit.

Source: Gold API

Gold updated: 2026-12-04 14:30:00 IST
Silver updated: 2026-12-04 15:11:44 IST

The current ratio has been omitted.

━━━━━━━━━━━━━━━━━━━━━━━━"""

    mixed = compose_personal_finance_report(
        REPORT_DATE, [section, FinanceReportSection("EQUITIES\n\nExample index: 100")]
    )
    assert (
        mixed
        == report + "\n\nEQUITIES\n\nExample index: 100\n\n━━━━━━━━━━━━━━━━━━━━━━━━"
    )
