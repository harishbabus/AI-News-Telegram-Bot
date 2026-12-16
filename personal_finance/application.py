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
from personal_finance.dashboards import DashboardData, DashboardKind, DashboardRenderer
from personal_finance.delivery import PersonalFinanceTelegramDelivery
from personal_finance.history.analytics import (
    MarketHistory,
    Series,
    SeriesAnalytics,
    compare_returns,
)
from personal_finance.history.formatter import format_previous_observations
from personal_finance.history.models import MarketObservation, ObservationType
from personal_finance.history.observation_factory import (
    EUR_INR,
    GOLD_USD,
    SILVER_USD,
    USD_INR,
    create_daily_observations,
)
from personal_finance.history.repository import (
    MarketObservationRepository,
)
from personal_finance.report import (
    FinanceReportSection,
    compose_personal_finance_report,
)
from telegram.transport import TelegramPhoto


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


class DashboardRenderingStatus(StrEnum):
    NOT_REQUESTED = "NOT_REQUESTED"
    HISTORY_UNAVAILABLE = "HISTORY_UNAVAILABLE"
    INSUFFICIENT_HISTORY = "INSUFFICIENT_HISTORY"
    RENDERED = "RENDERED"
    PARTIAL = "PARTIAL"
    FAILED = "FAILED"


class MediaDeliveryStatus(StrEnum):
    NOT_ATTEMPTED = "NOT_ATTEMPTED"
    SENT = "SENT"
    FAILED = "FAILED"


_VALID_FEATURE_STATUSES = {
    FinanceRunStatus.SUCCESS: {FinanceFeatureStatus.AVAILABLE},
    FinanceRunStatus.DEGRADED: {
        FinanceFeatureStatus.AVAILABLE,
        FinanceFeatureStatus.UNAVAILABLE,
    },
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
    dashboard_rendering_status: DashboardRenderingStatus = (
        DashboardRenderingStatus.NOT_REQUESTED
    )
    media_delivery_status: MediaDeliveryStatus = MediaDeliveryStatus.NOT_ATTEMPTED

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
        if not isinstance(self.dashboard_rendering_status, DashboardRenderingStatus):
            raise TypeError("Finance dashboard rendering status must use its enum.")
        if not isinstance(self.media_delivery_status, MediaDeliveryStatus):
            raise TypeError("Finance media delivery status must use its enum.")
        if (
            self.status is FinanceRunStatus.DEGRADED
            and self.gold_silver_ratio_status is FinanceFeatureStatus.AVAILABLE
            and self.dashboard_rendering_status
            not in {DashboardRenderingStatus.PARTIAL, DashboardRenderingStatus.FAILED}
            and self.media_delivery_status is not MediaDeliveryStatus.FAILED
        ):
            raise ValueError("Finance run and feature statuses are incompatible.")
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
        dashboard_renderer: DashboardRenderer | None = None,
        clock: Callable[[], datetime] = _now_utc,
    ) -> None:
        self._gold_silver_ratio_feature = gold_silver_ratio_feature
        self._currency_rate_provider = currency_rate_provider
        self._delivery = delivery
        self._observation_repository = observation_repository
        self._dashboard_renderer = dashboard_renderer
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
        dashboard_data: DashboardData | None = None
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
                    dashboard_data = _read_history(
                        self._observation_repository,
                        observations,
                        report_date=report_date,
                        collected_at=collected_at,
                    )
                    history_section = format_previous_observations(
                        dashboard_data.analytics.values()
                    )
                except Exception as exc:
                    dashboard_data = None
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
        photos, rendering_status = self._render_dashboards(dashboard_data)
        if rendering_status in {
            DashboardRenderingStatus.FAILED,
            DashboardRenderingStatus.PARTIAL,
        }:
            report += "\n\nSome graphical reporting is unavailable."
        elif rendering_status is DashboardRenderingStatus.INSUFFICIENT_HISTORY:
            if dashboard_data is not None and any(
                analytics.changes[0].available
                for analytics in dashboard_data.analytics.values()
            ):
                report += "\n\nGraphical history is accumulating."
        if not self._delivery.send_report(report):
            return FinanceRunResult(
                FinanceRunStatus.FAILED,
                feature_status,
                usd_inr_status,
                eur_inr_status,
                history_status,
                rendering_status,
            )

        media_status = MediaDeliveryStatus.NOT_ATTEMPTED
        if photos:
            try:
                sent = self._delivery.send_dashboards(photos)
            except Exception as exc:
                _LOGGER.warning(
                    "Personal Finance media delivery failed (%s).", type(exc).__name__
                )
                sent = False
            media_status = (
                MediaDeliveryStatus.SENT if sent else MediaDeliveryStatus.FAILED
            )

        degraded = (
            feature_status is FinanceFeatureStatus.UNAVAILABLE
            or rendering_status
            in {DashboardRenderingStatus.PARTIAL, DashboardRenderingStatus.FAILED}
            or media_status is MediaDeliveryStatus.FAILED
        )
        return FinanceRunResult(
            FinanceRunStatus.DEGRADED if degraded else FinanceRunStatus.SUCCESS,
            feature_status,
            usd_inr_status,
            eur_inr_status,
            history_status,
            rendering_status,
            media_status,
        )

    def _render_dashboards(
        self, data: DashboardData | None
    ) -> tuple[tuple[TelegramPhoto, ...], DashboardRenderingStatus]:
        renderer = self._dashboard_renderer
        if renderer is None:
            return (), DashboardRenderingStatus.NOT_REQUESTED
        if data is None:
            return (), DashboardRenderingStatus.HISTORY_UNAVAILABLE
        photos = []
        failed = False
        for kind in DashboardKind:
            try:
                png = renderer.render(kind, data)
                if png is not None:
                    photos.append(TelegramPhoto(f"{kind.value}.png", png, kind.heading))
            except Exception as exc:
                failed = True
                _LOGGER.warning(
                    "Personal Finance dashboard rendering failed for %s (%s).",
                    kind.value,
                    type(exc).__name__,
                )
        if failed:
            status = (
                DashboardRenderingStatus.PARTIAL
                if photos
                else DashboardRenderingStatus.FAILED
            )
        else:
            status = (
                DashboardRenderingStatus.RENDERED
                if photos
                else DashboardRenderingStatus.INSUFFICIENT_HISTORY
            )
        return tuple(photos), status


def _read_history(
    repository: MarketObservationRepository,
    observations: tuple[MarketObservation, ...],
    *,
    report_date: date,
    collected_at: datetime,
) -> DashboardData:
    current = {item.instrument_id: item for item in observations}
    rows = {
        instrument: repository.list_observations(
            instrument, end_date=report_date, include_source_inputs=True
        )
        for kind in DashboardKind
        for instrument in kind.instruments
    }
    history = MarketHistory(row for series in rows.values() for row in series)
    results: dict[str, SeriesAnalytics] = {}
    for instrument in rows:
        if instrument in current:
            identity = Series.of(current[instrument])
        else:
            # With no live quote, show history only if the series is unambiguous.
            observation_type = (
                ObservationType.CURRENCY_REFERENCE
                if instrument in (USD_INR, EUR_INR)
                else ObservationType.SCHEDULED_SPOT
            )
            candidates = [
                series
                for series in history.available_series
                if series.instrument_id == instrument
                and series.observation_type is observation_type
            ]
            if len(candidates) != 1:
                continue
            identity = candidates[0]
        results[instrument] = history.analyze(
            identity, end_date=report_date, as_of=collected_at
        )
    relative = (
        compare_returns(results[GOLD_USD], results[SILVER_USD])
        if GOLD_USD in results and SILVER_USD in results
        else ()
    )
    return DashboardData(report_date, current, results, relative)
