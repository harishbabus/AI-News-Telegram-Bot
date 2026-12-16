from dataclasses import FrozenInstanceError, fields
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import cast
from unittest.mock import Mock, patch

import pytest

from personal_finance.application import (
    CurrencyRateStatus,
    FinanceFeatureStatus,
    FinanceRunResult,
    FinanceRunStatus,
    HistoryStorageStatus,
    PersonalFinanceApplicationService,
)
from personal_finance.commodities.exceptions import CommodityMarketDataError
from personal_finance.commodities.feature import (
    AcceptedGoldSilverRatio,
    GoldSilverRatioFeature,
    GoldSilverRatioFeatureResult,
    RejectedGoldSilverRatio,
)
from personal_finance.commodities.freshness import (
    QuoteFreshnessAssessment,
    QuoteFreshnessIssue,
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
from personal_finance.currency.conversion import (
    gold_usd_per_troy_ounce_to_inr_per_10g,
    silver_usd_per_troy_ounce_to_inr_per_kg,
)
from personal_finance.currency.formatter import (
    format_currency_section,
    format_inr_amount,
)
from personal_finance.currency.models import CurrencyRate
from personal_finance.currency.provider import CurrencyRateError
from personal_finance.delivery import PersonalFinanceTelegramDelivery
from personal_finance.history.repository import (
    MarketHistoryStorageError,
    SQLiteMarketObservationRepository,
)
from personal_finance.report import (
    FinanceReportSection,
    compose_personal_finance_report,
)
from personal_finance.settings import load_personal_finance_settings
from telegram.transport import TelegramTransport

REPORT_DATE = date(2026, 12, 5)
NOW = datetime(2026, 12, 4, 9, 42, tzinfo=UTC)
ZERO = timedelta()
PRIVATE_ERROR = "synthetic-token-url / synthetic-chat / raw-response-detail"
RETRIEVAL_SECTION = """COMMODITIES

Gold–Silver Ratio: Unavailable
Commodity market data unavailable."""
RUN_CASES = [
    ("accepted", True, FinanceRunStatus.SUCCESS, FinanceFeatureStatus.AVAILABLE),
    ("accepted", False, FinanceRunStatus.FAILED, FinanceFeatureStatus.AVAILABLE),
    ("rejected", True, FinanceRunStatus.DEGRADED, FinanceFeatureStatus.UNAVAILABLE),
    ("rejected", False, FinanceRunStatus.FAILED, FinanceFeatureStatus.UNAVAILABLE),
    (
        "retrieval error",
        True,
        FinanceRunStatus.DEGRADED,
        FinanceFeatureStatus.UNAVAILABLE,
    ),
    (
        "retrieval error",
        False,
        FinanceRunStatus.FAILED,
        FinanceFeatureStatus.UNAVAILABLE,
    ),
]


def _quotes(*, stale: bool = False) -> GoldSilverRatio:
    gold = CommodityPrice(
        CommoditySymbol.GOLD,
        Decimal("3639.01001"),
        "USD",
        "troy ounce",
        NOW - timedelta(seconds=61 if stale else 16),
        "Gold test source",
    )
    silver = CommodityPrice(
        CommoditySymbol.SILVER,
        Decimal("43.349998"),
        "USD",
        "troy ounce",
        NOW - timedelta(seconds=16),
        "Silver test source",
    )
    return GoldSilverRatio(gold, silver, NOW)


def _feature_result(scenario: str) -> GoldSilverRatioFeatureResult:
    if scenario == "accepted":
        age = timedelta(seconds=16)
        return AcceptedGoldSilverRatio(
            _quotes(), QuoteFreshnessAssessment(age, age, ZERO, ())
        )
    return RejectedGoldSilverRatio(
        _quotes(stale=True),
        QuoteFreshnessAssessment(
            timedelta(seconds=61),
            timedelta(seconds=16),
            timedelta(seconds=45),
            (
                QuoteFreshnessIssue.GOLD_QUOTE_STALE,
                QuoteFreshnessIssue.TIMESTAMP_SKEW_EXCEEDED,
            ),
        ),
    )


@pytest.mark.parametrize(
    ("scenario", "delivered", "status", "feature_status"), RUN_CASES
)
def test_run_evaluates_formats_composes_and_delivers_once(
    scenario: str,
    delivered: bool,
    status: FinanceRunStatus,
    feature_status: FinanceFeatureStatus,
    caplog: pytest.LogCaptureFixture,
) -> None:
    feature = Mock(spec=GoldSilverRatioFeature)
    delivery = Mock(spec=PersonalFinanceTelegramDelivery)
    delivery.send_report.return_value = delivered
    if scenario == "retrieval error":
        feature.evaluate.side_effect = CommodityMarketDataError(PRIVATE_ERROR)
        section = FinanceReportSection(RETRIEVAL_SECTION)
    else:
        feature_result = _feature_result(scenario)
        feature.evaluate.return_value = feature_result
        section = format_gold_silver_ratio_result(feature_result)
    currency_section = format_currency_section(None, None)
    expected_report = compose_personal_finance_report(
        REPORT_DATE, (section, currency_section)
    )
    service = PersonalFinanceApplicationService(
        gold_silver_ratio_feature=feature, delivery=delivery
    )
    feature.evaluate.assert_not_called()
    delivery.send_report.assert_not_called()

    with (
        patch(
            "personal_finance.application.format_gold_silver_ratio_result",
            wraps=format_gold_silver_ratio_result,
        ) as render,
        patch(
            "personal_finance.application.compose_personal_finance_report",
            wraps=compose_personal_finance_report,
        ) as compose,
    ):
        result = service.run(REPORT_DATE)

    assert result == FinanceRunResult(status, feature_status)
    feature.evaluate.assert_called_once_with()
    if scenario == "retrieval error":
        render.assert_not_called()
    else:
        render.assert_called_once_with(
            feature_result, gold_inr_per_10g=None, silver_inr_per_kg=None
        )
    compose.assert_called_once_with(REPORT_DATE, (section, currency_section))
    delivery.send_report.assert_called_once_with(expected_report)
    assert PRIVATE_ERROR not in expected_report
    assert PRIVATE_ERROR not in caplog.text
    assert PRIVATE_ERROR not in repr(result)


def test_disabled_feature_skips_report_and_delivery() -> None:
    delivery = Mock(spec=PersonalFinanceTelegramDelivery)
    service = PersonalFinanceApplicationService(
        gold_silver_ratio_feature=None, delivery=delivery
    )
    with (
        patch("personal_finance.application.format_gold_silver_ratio_result") as render,
        patch(
            "personal_finance.application.compose_personal_finance_report"
        ) as compose,
    ):
        assert service.run(REPORT_DATE) == FinanceRunResult(
            FinanceRunStatus.SKIPPED, FinanceFeatureStatus.DISABLED
        )

    render.assert_not_called()
    compose.assert_not_called()
    delivery.send_report.assert_not_called()


class InMemoryCurrencyProvider:
    def __init__(self, *, fail: bool = False) -> None:
        self.fail = fail
        self.requests: list[tuple[str, str]] = []
        self.rates = {
            ("USD", "INR"): CurrencyRate(
                "USD", "INR", Decimal("90"), date(2026, 12, 5), "Frankfurter"
            ),
            ("EUR", "INR"): CurrencyRate(
                "EUR", "INR", Decimal("108.65"), date(2026, 12, 5), "Frankfurter"
            ),
        }

    def get_rate(self, base: str, quote: str) -> CurrencyRate:
        self.requests.append((base, quote))
        if self.fail:
            raise CurrencyRateError("synthetic failure")
        return self.rates[(base, quote)]


def test_currency_failure_keeps_available_commodity_report_successful() -> None:
    feature = Mock(spec=GoldSilverRatioFeature)
    feature.evaluate.return_value = _feature_result("accepted")
    currency = InMemoryCurrencyProvider(fail=True)
    delivery = Mock(spec=PersonalFinanceTelegramDelivery)
    delivery.send_report.return_value = True
    service = PersonalFinanceApplicationService(
        gold_silver_ratio_feature=feature,
        currency_rate_provider=currency,
        delivery=delivery,
    )

    result = service.run(REPORT_DATE)

    assert result == FinanceRunResult(
        FinanceRunStatus.SUCCESS,
        FinanceFeatureStatus.AVAILABLE,
        CurrencyRateStatus.UNAVAILABLE,
        CurrencyRateStatus.UNAVAILABLE,
    )
    assert currency.requests == [("USD", "INR"), ("EUR", "INR")]
    report = delivery.send_report.call_args.args[0]
    assert "Gold–Silver Ratio: 83.94" in report
    assert "Gold: $3,639.01 / troy oz" in report
    assert "USD/INR: Unavailable" in report
    assert "EUR/INR: Unavailable" in report
    assert "₹" not in report


def test_one_reference_rate_is_reused_for_both_conversions() -> None:
    feature = Mock(spec=GoldSilverRatioFeature)
    accepted = _feature_result("accepted")
    assert isinstance(accepted, AcceptedGoldSilverRatio)
    feature.evaluate.return_value = accepted
    currency = InMemoryCurrencyProvider()
    delivery = Mock(spec=PersonalFinanceTelegramDelivery)
    delivery.send_report.return_value = True
    service = PersonalFinanceApplicationService(
        gold_silver_ratio_feature=feature,
        currency_rate_provider=currency,
        delivery=delivery,
    )

    result = service.run(REPORT_DATE)

    assert result.currency_rate_status is CurrencyRateStatus.AVAILABLE
    assert result.eur_inr_rate_status is CurrencyRateStatus.AVAILABLE
    assert currency.requests == [("USD", "INR"), ("EUR", "INR")]
    report = delivery.send_report.call_args.args[0]
    expected_gold = gold_usd_per_troy_ounce_to_inr_per_10g(
        accepted.ratio.gold.price, currency.rates[("USD", "INR")]
    )
    expected_silver = silver_usd_per_troy_ounce_to_inr_per_kg(
        accepted.ratio.silver.price, currency.rates[("USD", "INR")]
    )
    assert f"{format_inr_amount(expected_gold)} / 10 g" in report
    assert f"{format_inr_amount(expected_silver)} / kg" in report
    assert "EUR/INR: ₹108.65" in report
    assert report.count("Source: Frankfurter") == 1


def test_valid_observations_are_saved_before_delivery_even_if_delivery_fails() -> None:
    feature = Mock(spec=GoldSilverRatioFeature)
    feature.evaluate.return_value = _feature_result("accepted")
    currency = InMemoryCurrencyProvider()
    delivery = Mock(spec=PersonalFinanceTelegramDelivery)
    delivery.send_report.return_value = False
    repository = Mock()
    repository.list_observations.return_value = ()
    service = PersonalFinanceApplicationService(
        gold_silver_ratio_feature=feature,
        currency_rate_provider=currency,
        observation_repository=repository,
        delivery=delivery,
        clock=lambda: NOW,
    )

    result = service.run(REPORT_DATE)

    assert result.status is FinanceRunStatus.FAILED
    assert result.history_storage_status is HistoryStorageStatus.AVAILABLE
    repository.save.assert_called_once()
    stored = repository.save.call_args.args[0]
    assert len(stored) == 7
    delivery.send_report.assert_called_once()
    assert (
        "Compatible history is accumulating." in delivery.send_report.call_args.args[0]
    )


def test_history_read_failure_keeps_current_text_and_storage_status() -> None:
    feature = Mock(spec=GoldSilverRatioFeature)
    feature.evaluate.return_value = _feature_result("accepted")
    delivery = Mock(spec=PersonalFinanceTelegramDelivery)
    delivery.send_report.return_value = True
    repository = Mock(spec=SQLiteMarketObservationRepository)
    repository.list_observations.side_effect = MarketHistoryStorageError("synthetic")
    service = PersonalFinanceApplicationService(
        gold_silver_ratio_feature=feature,
        delivery=delivery,
        observation_repository=repository,
        clock=lambda: NOW,
    )
    result = service.run(REPORT_DATE)
    assert result.status is FinanceRunStatus.SUCCESS
    assert result.history_storage_status is HistoryStorageStatus.AVAILABLE
    report = delivery.send_report.call_args.args[0]
    assert "Gold: $3,639.01 / troy oz" in report
    assert "Unavailable (analytics failure)." in report


def test_report_includes_dated_previous_observations_from_sqlite(
    tmp_path: Path,
) -> None:
    feature = Mock(spec=GoldSilverRatioFeature)
    feature.evaluate.return_value = _feature_result("accepted")
    delivery = Mock(spec=PersonalFinanceTelegramDelivery)
    delivery.send_report.return_value = True
    repository = SQLiteMarketObservationRepository(
        tmp_path / "private" / "market_history.db",
        repository_root=tmp_path / "checkout",
    )
    times = iter((NOW, NOW + timedelta(days=1)))
    service = PersonalFinanceApplicationService(
        gold_silver_ratio_feature=feature,
        delivery=delivery,
        observation_repository=repository,
        clock=lambda: next(times),
    )
    assert service.run(NOW.date()).status is FinanceRunStatus.SUCCESS
    assert service.run(REPORT_DATE).status is FinanceRunStatus.SUCCESS
    report = delivery.send_report.call_args.args[0]
    assert "Gold: $3,639.01 / troy oz" in report
    assert (
        "Gold USD/oz: 3,639.01 (04 Dec) to 3,639.01 (05 Dec), +0.00 (+0.00%)" in report
    )
    assert "90D" not in report


def test_history_storage_failure_does_not_prevent_current_report_delivery() -> None:
    feature = Mock(spec=GoldSilverRatioFeature)
    feature.evaluate.return_value = _feature_result("accepted")
    delivery = Mock(spec=PersonalFinanceTelegramDelivery)
    delivery.send_report.return_value = True
    repository = Mock()
    repository.save.side_effect = MarketHistoryStorageError("disk_full")
    service = PersonalFinanceApplicationService(
        gold_silver_ratio_feature=feature,
        observation_repository=repository,
        delivery=delivery,
        clock=lambda: NOW,
    )

    result = service.run(REPORT_DATE)

    assert result.status is FinanceRunStatus.SUCCESS
    assert result.history_storage_status is HistoryStorageStatus.UNAVAILABLE
    assert "Ratio: 83.94" in delivery.send_report.call_args.args[0]
    assert "HISTORICAL DATA\nUnavailable (storage failure)." in (
        delivery.send_report.call_args.args[0]
    )


@pytest.mark.parametrize(
    ("failed_pair", "expected_usd", "expected_eur"),
    [
        (("USD", "INR"), CurrencyRateStatus.UNAVAILABLE, CurrencyRateStatus.AVAILABLE),
        (("EUR", "INR"), CurrencyRateStatus.AVAILABLE, CurrencyRateStatus.UNAVAILABLE),
    ],
)
def test_currency_pair_failures_are_independent(
    failed_pair: tuple[str, str],
    expected_usd: CurrencyRateStatus,
    expected_eur: CurrencyRateStatus,
) -> None:
    feature = Mock(spec=GoldSilverRatioFeature)
    accepted = _feature_result("accepted")
    assert isinstance(accepted, AcceptedGoldSilverRatio)
    feature.evaluate.return_value = accepted

    class SelectiveFailureProvider(InMemoryCurrencyProvider):
        def get_rate(self, base: str, quote: str) -> CurrencyRate:
            self.requests.append((base, quote))
            if (base, quote) == failed_pair:
                raise CurrencyRateError("synthetic pair failure")
            return self.rates[(base, quote)]

    currency = SelectiveFailureProvider()
    delivery = Mock(spec=PersonalFinanceTelegramDelivery)
    delivery.send_report.return_value = True
    service = PersonalFinanceApplicationService(
        gold_silver_ratio_feature=feature,
        currency_rate_provider=currency,
        delivery=delivery,
    )

    result = service.run(REPORT_DATE)

    assert result.status is FinanceRunStatus.SUCCESS
    assert result.currency_rate_status is expected_usd
    assert result.eur_inr_rate_status is expected_eur
    assert currency.requests == [("USD", "INR"), ("EUR", "INR")]
    report = delivery.send_report.call_args.args[0]
    assert "Gold: $3,639.01 / troy oz" in report
    assert "Gold\u2013Silver Ratio: 83.94" in report
    if failed_pair == ("EUR", "INR"):
        assert "USD/INR: \u20b990.00" in report
        assert "EUR/INR: Unavailable" in report
        expected_gold = gold_usd_per_troy_ounce_to_inr_per_10g(
            accepted.ratio.gold.price, currency.rates[("USD", "INR")]
        )
        expected_silver = silver_usd_per_troy_ounce_to_inr_per_kg(
            accepted.ratio.silver.price, currency.rates[("USD", "INR")]
        )
        assert f"{format_inr_amount(expected_gold)} / 10 g" in report
        assert f"{format_inr_amount(expected_silver)} / kg" in report
    else:
        assert "USD/INR: Unavailable" in report
        assert "EUR/INR: \u20b9108.65" in report
        assert " / 10 g" not in report
        assert " / kg" not in report


@pytest.mark.parametrize(
    "error",
    [RuntimeError("Unexpected feature error."), ValueError("Invalid domain data.")],
)
def test_unexpected_feature_and_domain_errors_propagate(error: Exception) -> None:
    feature = Mock(spec=GoldSilverRatioFeature)
    feature.evaluate.side_effect = error
    delivery = Mock(spec=PersonalFinanceTelegramDelivery)
    service = PersonalFinanceApplicationService(
        gold_silver_ratio_feature=feature, delivery=delivery
    )
    with (
        patch(
            "personal_finance.application.compose_personal_finance_report"
        ) as compose,
        pytest.raises(type(error)) as raised,
    ):
        service.run(REPORT_DATE)

    assert raised.value is error
    feature.evaluate.assert_called_once_with()
    compose.assert_not_called()
    delivery.send_report.assert_not_called()


@pytest.mark.parametrize(
    "target", ["format_gold_silver_ratio_result", "compose_personal_finance_report"]
)
def test_presentation_errors_are_not_classified_as_retrieval_failure(
    target: str,
) -> None:
    error = CommodityMarketDataError("Unexpected presentation error.")
    feature = Mock(spec=GoldSilverRatioFeature)
    feature.evaluate.return_value = _feature_result("accepted")
    delivery = Mock(spec=PersonalFinanceTelegramDelivery)
    service = PersonalFinanceApplicationService(
        gold_silver_ratio_feature=feature, delivery=delivery
    )
    with (
        patch(f"personal_finance.application.{target}", side_effect=error) as fail,
        pytest.raises(CommodityMarketDataError) as raised,
    ):
        service.run(REPORT_DATE)

    assert raised.value is error
    fail.assert_called_once()
    delivery.send_report.assert_not_called()


@pytest.mark.parametrize(
    "error",
    [
        RuntimeError("Unexpected delivery error."),
        ValueError("Local report validation failed."),
        CommodityMarketDataError("Unexpected delivery dependency error."),
    ],
)
def test_delivery_errors_propagate_without_retry(error: Exception) -> None:
    feature = Mock(spec=GoldSilverRatioFeature)
    feature.evaluate.return_value = _feature_result("accepted")
    delivery = Mock(spec=PersonalFinanceTelegramDelivery)
    delivery.send_report.side_effect = error
    service = PersonalFinanceApplicationService(
        gold_silver_ratio_feature=feature, delivery=delivery
    )

    with pytest.raises(type(error)) as raised:
        service.run(REPORT_DATE)

    assert raised.value is error
    delivery.send_report.assert_called_once()


@pytest.mark.parametrize(
    ("status", "feature_status"),
    [
        (FinanceRunStatus.SUCCESS, FinanceFeatureStatus.UNAVAILABLE),
        (FinanceRunStatus.SUCCESS, FinanceFeatureStatus.DISABLED),
        (FinanceRunStatus.DEGRADED, FinanceFeatureStatus.AVAILABLE),
        (FinanceRunStatus.DEGRADED, FinanceFeatureStatus.DISABLED),
        (FinanceRunStatus.FAILED, FinanceFeatureStatus.DISABLED),
        (FinanceRunStatus.SKIPPED, FinanceFeatureStatus.AVAILABLE),
        (FinanceRunStatus.SKIPPED, FinanceFeatureStatus.UNAVAILABLE),
    ],
)
def test_rejects_contradictory_result_statuses(
    status: FinanceRunStatus, feature_status: FinanceFeatureStatus
) -> None:
    with pytest.raises(ValueError, match="incompatible"):
        FinanceRunResult(status, feature_status)


@pytest.mark.parametrize(
    ("status", "feature_status"),
    [
        ("SUCCESS", FinanceFeatureStatus.AVAILABLE),
        (FinanceRunStatus.SUCCESS, "AVAILABLE"),
    ],
)
def test_result_requires_typed_status_enums(
    status: object, feature_status: object
) -> None:
    with pytest.raises(TypeError, match="statuses must use their enums"):
        FinanceRunResult(
            cast(FinanceRunStatus, status), cast(FinanceFeatureStatus, feature_status)
        )


def test_result_is_immutable_and_contains_only_statuses() -> None:
    assert [status.value for status in FinanceRunStatus] == [
        "SUCCESS",
        "DEGRADED",
        "FAILED",
        "SKIPPED",
    ]
    assert [status.value for status in FinanceFeatureStatus] == [
        "AVAILABLE",
        "UNAVAILABLE",
        "DISABLED",
    ]
    result = FinanceRunResult(FinanceRunStatus.SUCCESS, FinanceFeatureStatus.AVAILABLE)
    assert [field.name for field in fields(result)] == [
        "status",
        "gold_silver_ratio_status",
        "currency_rate_status",
        "eur_inr_rate_status",
        "history_storage_status",
        "dashboard_rendering_status",
        "media_delivery_status",
    ]
    with pytest.raises(FrozenInstanceError):
        result.status = FinanceRunStatus.FAILED  # type: ignore[misc]


class InMemoryProvider:
    def __init__(self, ratio: GoldSilverRatio, *, fail: bool) -> None:
        self._quotes = {
            CommoditySymbol.GOLD: ratio.gold,
            CommoditySymbol.SILVER: ratio.silver,
        }
        self._fail = fail
        self.requests: list[CommoditySymbol] = []

    def get_price(self, symbol: CommoditySymbol) -> CommodityPrice:
        self.requests.append(symbol)
        if self._fail:
            raise CommodityMarketDataError(PRIVATE_ERROR)
        return self._quotes[symbol]


@pytest.mark.parametrize(
    ("scenario", "delivered", "status", "feature_status"),
    [
        *RUN_CASES,
        ("disabled", None, FinanceRunStatus.SKIPPED, FinanceFeatureStatus.DISABLED),
    ],
)
def test_offline_application_pipeline(
    scenario: str,
    delivered: bool | None,
    status: FinanceRunStatus,
    feature_status: FinanceFeatureStatus,
) -> None:
    # Explicit synthetic values and test-only freshness limits.
    mapping = {
        "BOT_TOKEN": "synthetic-application-token",
        "PERSONAL_FINANCE_CHAT_ID": "@synthetic_application_finance",
    }
    if scenario == "disabled":
        mapping["FINANCE_GOLD_SILVER_RATIO_ENABLED"] = "false"
    else:
        mapping.update(
            FINANCE_GOLD_SILVER_MAX_QUOTE_AGE_SECONDS="60",
            FINANCE_GOLD_SILVER_MAX_TIMESTAMP_SKEW_SECONDS="5",
            FINANCE_GOLD_SILVER_MAX_FUTURE_TOLERANCE_SECONDS="0",
        )
    settings = load_personal_finance_settings(mapping)
    provider = InMemoryProvider(
        _quotes(stale=scenario == "rejected"), fail=scenario == "retrieval error"
    )
    policy = settings.gold_silver_ratio.freshness_policy
    feature = (
        None
        if policy is None
        else GoldSilverRatioFeature(
            GoldSilverRatioService(provider, clock=lambda: NOW), policy
        )
    )
    delivery = PersonalFinanceTelegramDelivery(
        TelegramTransport(settings.bot_token), chat_id=settings.chat_id
    )
    service = PersonalFinanceApplicationService(
        gold_silver_ratio_feature=feature, delivery=delivery
    )
    response = Mock(status_code=200)
    response.json.return_value = {"ok": delivered}

    with patch(
        "telegram.transport.requests.Session.post", return_value=response
    ) as post:
        assert service.run(REPORT_DATE) == FinanceRunResult(status, feature_status)

    if scenario == "disabled":
        assert provider.requests == []
        post.assert_not_called()
        return
    expected_requests = [CommoditySymbol.GOLD]
    if scenario != "retrieval error":
        expected_requests.append(CommoditySymbol.SILVER)
    assert provider.requests == expected_requests
    post.assert_called_once()
    payload = post.call_args.kwargs["data"]
    assert payload["chat_id"] == settings.chat_id
    assert "parse_mode" not in payload
    report = payload["text"]
    assert "Report date: 05 December 2026" in report
    assert PRIVATE_ERROR not in report
    if scenario == "accepted":
        assert "Gold–Silver Ratio: 83.94" in report
        return
    assert "Gold–Silver Ratio: Unavailable" in report
    assert "Gold:" not in report and "Silver:" not in report and "83.94" not in report
    if scenario != "retrieval error":
        assert "The current ratio has been omitted." in report
    if scenario == "retrieval error":
        assert RETRIEVAL_SECTION in report
        assert "updated:" not in report and "source:" not in report.lower()
    else:
        assert "Gold quote exceeds the permitted age." in report
        assert "Gold and silver timestamps differ beyond the permitted limit." in report
        assert "Gold updated: 2026-12-04 15:10:59 IST" in report
        assert "Silver updated: 2026-12-04 15:11:44 IST" in report
        assert "Gold source: Gold test source" in report
    assert "USD/INR: Unavailable" in report
