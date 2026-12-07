"""Present a typed commodity feature outcome as a report section."""

from decimal import Decimal

from personal_finance.commodities.feature import (
    AcceptedGoldSilverRatio,
    GoldSilverRatioFeatureResult,
)
from personal_finance.commodities.formatter import (
    _format_quote_provenance,
    format_gold_silver_ratio,
)
from personal_finance.commodities.freshness import QuoteFreshnessIssue
from personal_finance.report import FinanceReportSection

_ISSUE_DESCRIPTIONS = {
    QuoteFreshnessIssue.GOLD_QUOTE_STALE: "Gold quote exceeds the permitted age.",
    QuoteFreshnessIssue.SILVER_QUOTE_STALE: "Silver quote exceeds the permitted age.",
    QuoteFreshnessIssue.TIMESTAMP_SKEW_EXCEEDED: (
        "Gold and silver timestamps differ beyond the permitted limit."
    ),
    QuoteFreshnessIssue.GOLD_TIMESTAMP_IN_FUTURE: (
        "Gold quote timestamp is ahead of the permitted time tolerance."
    ),
    QuoteFreshnessIssue.SILVER_TIMESTAMP_IN_FUTURE: (
        "Silver quote timestamp is ahead of the permitted time tolerance."
    ),
}


def format_gold_silver_ratio_result(
    result: GoldSilverRatioFeatureResult,
    *,
    gold_inr_per_10g: Decimal | None = None,
    silver_inr_per_kg: Decimal | None = None,
) -> FinanceReportSection:
    """Render accepted quotes or explain why the current ratio is unavailable."""
    if isinstance(result, AcceptedGoldSilverRatio):
        return FinanceReportSection(
            format_gold_silver_ratio(
                result.ratio,
                gold_inr_per_10g=gold_inr_per_10g,
                silver_inr_per_kg=silver_inr_per_kg,
                compact=True,
            )
        )

    reasons = "\n".join(
        f"- {_ISSUE_DESCRIPTIONS[issue]}" for issue in result.assessment.issues
    )
    return FinanceReportSection(
        "COMMODITIES\n\n"
        "Gold–Silver Ratio: Unavailable\n\n"
        "Market data freshness requirements were not met.\n\n"
        f"Reasons:\n{reasons}\n\n"
        f"{_format_quote_provenance(result.ratio)}\n\n"
        "The current ratio has been omitted."
    )
