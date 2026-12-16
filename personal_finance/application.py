"""Coordinate one Personal Finance reporting run."""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from enum import StrEnum

from personal_finance.commodities.exceptions import CommodityMarketDataError
from personal_finance.commodities.feature import (
    AcceptedGoldSilverRatio,
    GoldSilverRatioFeature,
)
from personal_finance.commodities.result_formatter import (
    format_gold_silver_ratio_result,
)
from personal_finance.currency.conversion import (
    gold_usd_per_troy_ounce_to_inr_per_10g,
    silver_usd_per_troy_ounce_to_inr_per_kg,
)
from personal_finance.currency.formatter import format_currency_section
from personal_finance.currency.models import CurrencyRate
from personal_finance.currency.provider import CurrencyRateError, CurrencyRateProvider
from personal_finance.delivery import PersonalFinanceTelegramDelivery
from personal_finance.history.analytics import MarketHistory, Series
from personal_finance.history.formatter import format_previous_observations
from personal_finance.history.observation_factory import create_daily_observations
from personal_finance.history.repository import (
    MarketObservationRepository,
)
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


class CurrencyRateStatus(StrEnum):
    AVAILABLE = "AVAILABLE"
    UNAVAILABLE = "UNAVAILABLE"
    NOT_REQUESTED = "NOT_REQUESTED"


class HistoryStorageStatus(StrEnum):
    AVAILABLE = "AVAILABLE"
    UNAVAILABLE = "UNAVAILABLE"
    NOT_CONFIGURED = "NOT_CONFIGURED"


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
    "Gold–Silver Ratio: Unavailable\n"
    "Commodity market data unavailable."
)
_LOGGER = logging.getLogger(__name__)


def _now_utc() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True, slots=True)
class FinanceRunResult:
    """Record delivery and quote availability independently."""

    status: FinanceRunStatus
    gold_silver_ratio_status: FinanceFeatureStatus
    currency_rate_status: CurrencyRateStatus = CurrencyRateStatus.NOT_REQUESTED
    eur_inr_rate_status: CurrencyRateStatus = CurrencyRateStatus.NOT_REQUESTED
    history_storage_status: HistoryStorageStatus = HistoryStorageStatus.NOT_CONFIGURED

    def __post_init__(self) -> None:
        if not isinstance(self.status, FinanceRunStatus) or not isinstance(
            self.gold_silver_ratio_status, FinanceFeatureStatus
        ):
            raise TypeError("Finance run and feature statuses must use their enums.")
        if not isinstance(self.currency_rate_status, CurrencyRateStatus):
            raise TypeError("Currency rate status must use its enum.")
        if not isinstance(self.eur_inr_rate_status, CurrencyRateStatus):
            raise TypeError("Currency rate status must use its enum.")
        if not isinstance(self.history_storage_status, HistoryStorageStatus):
            raise TypeError("History storage status must use its enum.")
        if self.gold_silver_ratio_status not in _VALID_FEATURE_STATUSES[self.status]:
            raise ValueError("Finance run and feature statuses are incompatible.")


class PersonalFinanceApplicationService:
    """Run the injected feature and deliver one composed report."""

    def __init__(
        self,
        *,
        gold_silver_ratio_feature: GoldSilverRatioFeature | None,
        currency_rate_provider: CurrencyRateProvider | None = None,
        delivery: PersonalFinanceTelegramDelivery,
        observation_repository: MarketObservationRepository | None = None,
        clock: Callable[[], datetime] = _now_utc,
    ) -> None:
        self._gold_silver_ratio_feature = gold_silver_ratio_feature
        self._currency_rate_provider = currency_rate_provider
        self._delivery = delivery
        self._observation_repository = observation_repository
        self._clock = clock

    def run(self, report_date: date) -> FinanceRunResult:
        """Use the caller's reporting date and return the execution outcome."""
        feature = self._gold_silver_ratio_feature
        if feature is None:
            return FinanceRunResult(
                FinanceRunStatus.SKIPPED,
                FinanceFeatureStatus.DISABLED,
                CurrencyRateStatus.NOT_REQUESTED,
            )

        try:
            result = feature.evaluate()
        except CommodityMarketDataError:
            section = _RETRIEVAL_FAILURE_SECTION
            feature_status = FinanceFeatureStatus.UNAVAILABLE
            result = None
        else:
            feature_status = (
                FinanceFeatureStatus.AVAILABLE
                if isinstance(result, AcceptedGoldSilverRatio)
                else FinanceFeatureStatus.UNAVAILABLE
            )

        usd_inr_rate: CurrencyRate | None = None
        eur_inr_rate: CurrencyRate | None = None
        usd_inr_status = CurrencyRateStatus.NOT_REQUESTED
        eur_inr_status = CurrencyRateStatus.NOT_REQUESTED
        if self._currency_rate_provider is not None:
            usd_inr_status = CurrencyRateStatus.UNAVAILABLE
            try:
                usd_inr_rate = self._currency_rate_provider.get_rate("USD", "INR")
            except CurrencyRateError:
                usd_inr_rate = None
            else:
                usd_inr_status = CurrencyRateStatus.AVAILABLE

            eur_inr_status = CurrencyRateStatus.UNAVAILABLE
            try:
                eur_inr_rate = self._currency_rate_provider.get_rate("EUR", "INR")
            except CurrencyRateError:
                eur_inr_rate = None
            else:
                eur_inr_status = CurrencyRateStatus.AVAILABLE

        if result is not None:
            gold_inr = silver_inr = None
            if isinstance(result, AcceptedGoldSilverRatio) and usd_inr_rate is not None:
                gold_inr = gold_usd_per_troy_ounce_to_inr_per_10g(
                    result.ratio.gold.price, usd_inr_rate
                )
                silver_inr = silver_usd_per_troy_ounce_to_inr_per_kg(
                    result.ratio.silver.price, usd_inr_rate
                )
            section = format_gold_silver_ratio_result(
                result,
                gold_inr_per_10g=gold_inr,
                silver_inr_per_kg=silver_inr,
            )

        history_status = HistoryStorageStatus.NOT_CONFIGURED
        history_section: FinanceReportSection | None = None
        if self._observation_repository is not None:
            history_status = HistoryStorageStatus.AVAILABLE
            accepted_result = (
                result if isinstance(result, AcceptedGoldSilverRatio) else None
            )
            try:
                collected_at = self._clock()
                observations = create_daily_observations(
                    report_date,
                    collected_at,
                    accepted_result,
                    usd_inr_rate,
                    eur_inr_rate,
                )
                self._observation_repository.save(observations)
            except Exception as exc:
                history_status = HistoryStorageStatus.UNAVAILABLE
                _LOGGER.warning(
                    "Personal Finance history storage unavailable (%s).",
                    type(exc).__name__,
                )
            else:
                try:
                    history = MarketHistory(
                        row
                        for current in observations
                        for row in self._observation_repository.list_observations(
                            current.instrument_id,
                            end_date=report_date,
                            include_source_inputs=True,
                        )
                    )
                    history_section = format_previous_observations(
                        history.analyze(
                            Series.of(current), end_date=report_date, as_of=collected_at
                        )
                        for current in observations
                    )
                except Exception as exc:
                    _LOGGER.warning(
                        "Personal Finance historical analytics unavailable (%s).",
                        type(exc).__name__,
                    )
                    history_section = FinanceReportSection(
                        "HISTORICAL DATA\nUnavailable (analytics failure)."
                    )

        if history_status is HistoryStorageStatus.UNAVAILABLE:
            section = FinanceReportSection(
                f"{section.content}\n\nHISTORICAL DATA\nUnavailable (storage failure)."
            )

        currency_section = format_currency_section(usd_inr_rate, eur_inr_rate)
        sections: tuple[FinanceReportSection, ...] = (section, currency_section)
        if history_section is not None:
            sections += (history_section,)
        report = compose_personal_finance_report(report_date, sections)
        if not self._delivery.send_report(report):
            return FinanceRunResult(
                FinanceRunStatus.FAILED,
                feature_status,
                usd_inr_status,
                eur_inr_status,
                history_status,
            )

        status = (
            FinanceRunStatus.SUCCESS
            if feature_status is FinanceFeatureStatus.AVAILABLE
            else FinanceRunStatus.DEGRADED
        )
        return FinanceRunResult(
            status,
            feature_status,
            usd_inr_status,
            eur_inr_status,
            history_status,
        )
