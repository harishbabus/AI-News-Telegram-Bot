"""Independent Personal Finance application entry point."""

import logging
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta, timezone
from pathlib import Path

from dotenv import load_dotenv

from personal_finance.application import (
    FinanceRunResult,
    FinanceRunStatus,
    PersonalFinanceApplicationService,
)
from personal_finance.commodities.feature import GoldSilverRatioFeature
from personal_finance.commodities.gold_api_provider import GoldApiProvider
from personal_finance.commodities.service import GoldSilverRatioService
from personal_finance.currency.provider import FrankfurterCurrencyProvider
from personal_finance.dashboards import DashboardRenderer
from personal_finance.delivery import PersonalFinanceTelegramDelivery
from personal_finance.history.repository import SQLiteMarketObservationRepository
from personal_finance.settings import (
    PersonalFinanceConfigurationError,
    PersonalFinanceSettings,
    load_personal_finance_settings,
)
from telegram.transport import TelegramTransport

_LOGGER = logging.getLogger(__name__)
_IST = timezone(timedelta(hours=5, minutes=30), name="IST")
_EXIT_CODES = {
    FinanceRunStatus.SUCCESS: 0,
    FinanceRunStatus.SKIPPED: 0,
    FinanceRunStatus.FAILED: 1,
    FinanceRunStatus.DEGRADED: 3,
}


def _initialize_logging() -> None:
    """Configure concise console logging when the application is run."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(levelname)s - %(message)s",
    )


def _initialize_dotenv() -> None:
    """Load only the repository-root dotenv file without overriding the process."""
    dotenv_path = Path(__file__).resolve().parents[1] / ".env"
    load_dotenv(dotenv_path=dotenv_path, override=False)


def _now_utc() -> datetime:
    return datetime.now(UTC)


def _report_date_ist(clock: Callable[[], datetime] = _now_utc) -> date:
    """Resolve the caller's report date from an aware instant in fixed IST."""
    instant = clock()
    if instant.tzinfo is None or instant.utcoffset() is None:
        raise ValueError("Report date clock must return an aware datetime.")
    return instant.astimezone(_IST).date()


def _compose_application(
    settings: PersonalFinanceSettings,
) -> PersonalFinanceApplicationService:
    """Assemble production Finance dependencies from validated settings."""
    feature: GoldSilverRatioFeature | None = None
    ratio_settings = settings.gold_silver_ratio
    if ratio_settings.enabled:
        freshness_policy = ratio_settings.freshness_policy
        if freshness_policy is None:
            raise RuntimeError("Enabled ratio feature has no freshness policy.")
        provider = GoldApiProvider(timeout=ratio_settings.api_timeout_seconds)
        service = GoldSilverRatioService(provider)
        feature = GoldSilverRatioFeature(service, freshness_policy)

    transport = TelegramTransport(settings.bot_token)
    delivery = PersonalFinanceTelegramDelivery(
        transport,
        chat_id=settings.chat_id,
    )
    return PersonalFinanceApplicationService(
        gold_silver_ratio_feature=feature,
        currency_rate_provider=FrankfurterCurrencyProvider(
            timeout=ratio_settings.api_timeout_seconds
        ),
        delivery=delivery,
        dashboard_renderer=DashboardRenderer(),
        observation_repository=SQLiteMarketObservationRepository(
            settings.market_history_database_path,
            repository_root=Path(__file__).resolve().parents[1],
        ),
    )


def _exit_code(result: FinanceRunResult) -> int:
    """Translate a known application outcome without a success fallback."""
    if not isinstance(result.status, FinanceRunStatus):
        raise ValueError("Unsupported Finance execution status.")
    try:
        return _EXIT_CODES[result.status]
    except KeyError:
        raise ValueError("Unsupported Finance execution status.") from None


def main() -> int:
    """Load configuration, assemble Finance dependencies, and run once."""
    stage = "logging initialization"
    try:
        _initialize_logging()
        _LOGGER.info("Starting Personal Finance application.")
        stage = "dotenv initialization"
        _initialize_dotenv()

        stage = "configuration validation"
        try:
            settings = load_personal_finance_settings()
        except PersonalFinanceConfigurationError as exc:
            _LOGGER.error("Personal Finance configuration invalid: %s", exc)
            _LOGGER.info("Personal Finance process exit code: 2")
            return 2

        _LOGGER.info("Personal Finance configuration validated.")
        _LOGGER.info(
            "Gold-Silver Ratio feature is %s.",
            "enabled" if settings.gold_silver_ratio.enabled else "disabled",
        )

        stage = "dependency composition"
        application = _compose_application(settings)

        stage = "application execution"
        result = application.run(_report_date_ist())
        exit_code = _exit_code(result)
        _LOGGER.info(
            "Personal Finance feature status: %s.",
            result.gold_silver_ratio_status.value,
        )
        _LOGGER.info(
            "Personal Finance USD/INR rate status: %s.",
            result.currency_rate_status.value,
        )
        _LOGGER.info(
            "Personal Finance EUR/INR rate status: %s.",
            result.eur_inr_rate_status.value,
        )
        _LOGGER.info(
            "Personal Finance history storage status: %s.",
            result.history_storage_status.value,
        )
        _LOGGER.info(
            "Personal Finance dashboard rendering status: %s.",
            result.dashboard_rendering_status.value,
        )
        _LOGGER.info(
            "Personal Finance media delivery status: %s.",
            result.media_delivery_status.value,
        )
        _LOGGER.info("Personal Finance run status: %s.", result.status.value)
        _LOGGER.info("Personal Finance process exit code: %d", exit_code)
        return exit_code
    except Exception as exc:
        _LOGGER.error(
            "Unexpected Personal Finance failure during %s (%s).",
            stage,
            type(exc).__name__,
        )
        _LOGGER.info("Personal Finance process exit code: 4")
        return 4


if __name__ == "__main__":
    raise SystemExit(main())
