"""Coordinate one Personal Finance reporting run."""

from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from personal_finance.commodities.exceptions import CommodityMarketDataError
from personal_finance.commodities.feature import (
    AcceptedGoldSilverRatio,
    GoldSilverRatioFeature,
)
from personal_finance.commodities.result_formatter import (
    format_gold_silver_ratio_result,
)
from personal_finance.delivery import PersonalFinanceTelegramDelivery
from personal_finance.report import (
    FinanceReportSection,
    compose_personal_finance_report,
)


class FinanceRunStatus(StrEnum):
    SUCCESS = "SUCCESS"
    DEGRADED = "DEGRADED"
    FAILED = "FAILED"
    SKIPPED = "SKIPPED"


class FinanceFeatureStatus(StrEnum):
    AVAILABLE = "AVAILABLE"
    UNAVAILABLE = "UNAVAILABLE"
    DISABLED = "DISABLED"


_VALID_FEATURE_STATUSES = {
    FinanceRunStatus.SUCCESS: {FinanceFeatureStatus.AVAILABLE},
    FinanceRunStatus.DEGRADED: {FinanceFeatureStatus.UNAVAILABLE},
    FinanceRunStatus.FAILED: {
        FinanceFeatureStatus.AVAILABLE,
        FinanceFeatureStatus.UNAVAILABLE,
    },
    FinanceRunStatus.SKIPPED: {FinanceFeatureStatus.DISABLED},
}

_RETRIEVAL_FAILURE_SECTION = FinanceReportSection(
    "COMMODITIES\n\n"
    "Gold–Silver Ratio: Unavailable\n\n"
    "Commodity market data could not be retrieved.\n\n"
    "The current ratio has been omitted."
)


@dataclass(frozen=True, slots=True)
class FinanceRunResult:
    """Record delivery and quote availability independently."""

    status: FinanceRunStatus
    gold_silver_ratio_status: FinanceFeatureStatus

    def __post_init__(self) -> None:
        if not isinstance(self.status, FinanceRunStatus) or not isinstance(
            self.gold_silver_ratio_status, FinanceFeatureStatus
        ):
            raise TypeError("Finance run and feature statuses must use their enums.")
        if self.gold_silver_ratio_status not in _VALID_FEATURE_STATUSES[self.status]:
            raise ValueError("Finance run and feature statuses are incompatible.")


class PersonalFinanceApplicationService:
    """Run the injected feature and deliver one composed report."""

    def __init__(
        self,
        *,
        gold_silver_ratio_feature: GoldSilverRatioFeature | None,
        delivery: PersonalFinanceTelegramDelivery,
    ) -> None:
        self._gold_silver_ratio_feature = gold_silver_ratio_feature
        self._delivery = delivery

    def run(self, report_date: date) -> FinanceRunResult:
        """Use the caller's reporting date and return the execution outcome."""
        feature = self._gold_silver_ratio_feature
        if feature is None:
            return FinanceRunResult(
                FinanceRunStatus.SKIPPED, FinanceFeatureStatus.DISABLED
            )

        try:
            result = feature.evaluate()
        except CommodityMarketDataError:
            section = _RETRIEVAL_FAILURE_SECTION
            feature_status = FinanceFeatureStatus.UNAVAILABLE
        else:
            section = format_gold_silver_ratio_result(result)
            feature_status = (
                FinanceFeatureStatus.AVAILABLE
                if isinstance(result, AcceptedGoldSilverRatio)
                else FinanceFeatureStatus.UNAVAILABLE
            )

        report = compose_personal_finance_report(report_date, (section,))
        if not self._delivery.send_report(report):
            return FinanceRunResult(FinanceRunStatus.FAILED, feature_status)

        status = (
            FinanceRunStatus.SUCCESS
            if feature_status is FinanceFeatureStatus.AVAILABLE
            else FinanceRunStatus.DEGRADED
        )
        return FinanceRunResult(status, feature_status)
