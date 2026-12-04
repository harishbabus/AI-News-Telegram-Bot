from dataclasses import FrozenInstanceError, replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from unittest.mock import Mock, call, patch

import pytest

from personal_finance.commodities.exceptions import CommodityMarketDataError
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
from personal_finance.commodities.service import GoldSilverRatioService

CALCULATED_AT = datetime(2026, 12, 4, 9, 42, tzinfo=UTC)
ZERO = timedelta()


@pytest.fixture
def policy() -> QuoteFreshnessPolicy:
    # Explicit test limits, not production settings.
    return QuoteFreshnessPolicy(
        timedelta(seconds=60), timedelta(seconds=10), timedelta(seconds=3)
    )


@pytest.fixture
def ratio() -> GoldSilverRatio:
    gold = CommodityPrice(
        CommoditySymbol.GOLD,
        Decimal("3639.01001"),
        "USD",
        "troy ounce",
        CALCULATED_AT,
        "Gold test source",
    )
    silver = replace(
        gold,
        symbol=CommoditySymbol.SILVER,
        price=Decimal("43.349998"),
        source="Silver test source",
    )
    return GoldSilverRatio(gold, silver, CALCULATED_AT)


class InMemoryProvider:
    def __init__(self, ratio: GoldSilverRatio) -> None:
        self.quotes: dict[
            CommoditySymbol, CommodityPrice | CommodityMarketDataError
        ] = {
            CommoditySymbol.GOLD: ratio.gold,
            CommoditySymbol.SILVER: ratio.silver,
        }
        self.requests: list[CommoditySymbol] = []

    def get_price(self, symbol: CommoditySymbol) -> CommodityPrice:
        self.requests.append(symbol)
        quote = self.quotes[symbol]
        if isinstance(quote, CommodityMarketDataError):
            raise quote
        return quote


def _with_ages(ratio: GoldSilverRatio, gold: int, silver: int) -> GoldSilverRatio:
    return replace(
        ratio,
        gold=replace(ratio.gold, timestamp=CALCULATED_AT - timedelta(seconds=gold)),
        silver=replace(
            ratio.silver, timestamp=CALCULATED_AT - timedelta(seconds=silver)
        ),
    )


@pytest.mark.parametrize(
    ("issues", "result_type"),
    [
        ((), AcceptedGoldSilverRatio),
        ((QuoteFreshnessIssue.GOLD_QUOTE_STALE,), RejectedGoldSilverRatio),
    ],
)
def test_evaluates_once_in_order_and_preserves_result_objects(
    ratio: GoldSilverRatio,
    issues: tuple[QuoteFreshnessIssue, ...],
    result_type: type[GoldSilverRatioFeatureResult],
) -> None:
    assessment = QuoteFreshnessAssessment(ZERO, ZERO, ZERO, issues)
    service = Mock(spec=GoldSilverRatioService)
    policy = Mock(spec=QuoteFreshnessPolicy)
    service.calculate.return_value = ratio
    policy.assess.return_value = assessment
    calls = Mock()
    calls.attach_mock(service, "service")
    calls.attach_mock(policy, "policy")

    result = GoldSilverRatioFeature(service, policy).evaluate()

    assert isinstance(result, result_type)
    assert calls.mock_calls == [call.service.calculate(), call.policy.assess(ratio)]
    assert policy.assess.call_args.args[0] is ratio
    assert result.ratio is ratio
    assert result.assessment is assessment


def test_result_constructors_check_assessment_invariants(
    ratio: GoldSilverRatio,
) -> None:
    acceptable = QuoteFreshnessAssessment(ZERO, ZERO, ZERO, ())
    unacceptable = replace(acceptable, issues=(QuoteFreshnessIssue.GOLD_QUOTE_STALE,))

    with pytest.raises(ValueError, match="requires an acceptable assessment"):
        AcceptedGoldSilverRatio(ratio, unacceptable)
    with pytest.raises(ValueError, match="requires an unacceptable assessment"):
        RejectedGoldSilverRatio(ratio, acceptable)

    accepted = AcceptedGoldSilverRatio(ratio, acceptable)
    rejected = RejectedGoldSilverRatio(ratio, unacceptable)
    with pytest.raises(FrozenInstanceError):
        accepted.assessment = unacceptable  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        rejected.assessment = acceptable  # type: ignore[misc]


@pytest.mark.parametrize(("gold_age", "silver_age"), [(60, 50), (-3, 7)])
def test_integrates_real_components_and_accepts_exact_limits(
    ratio: GoldSilverRatio, policy: QuoteFreshnessPolicy, gold_age: int, silver_age: int
) -> None:
    quotes = _with_ages(ratio, gold_age, silver_age)
    provider = InMemoryProvider(quotes)
    service = GoldSilverRatioService(provider, clock=lambda: CALCULATED_AT)

    result = GoldSilverRatioFeature(service, policy).evaluate()

    assert isinstance(result, AcceptedGoldSilverRatio)
    assert result.assessment == QuoteFreshnessAssessment(
        timedelta(seconds=gold_age),
        timedelta(seconds=silver_age),
        timedelta(seconds=10),
        (),
    )
    assert result.ratio.gold is quotes.gold
    assert result.ratio.silver is quotes.silver
    assert provider.requests == [CommoditySymbol.GOLD, CommoditySymbol.SILVER]


@pytest.mark.parametrize(
    ("gold_age", "silver_age", "issues"),
    [
        (61, 60, (QuoteFreshnessIssue.GOLD_QUOTE_STALE,)),
        (60, 61, (QuoteFreshnessIssue.SILVER_QUOTE_STALE,)),
        (
            61,
            61,
            (
                QuoteFreshnessIssue.GOLD_QUOTE_STALE,
                QuoteFreshnessIssue.SILVER_QUOTE_STALE,
            ),
        ),
        (11, 0, (QuoteFreshnessIssue.TIMESTAMP_SKEW_EXCEEDED,)),
        (-4, 0, (QuoteFreshnessIssue.GOLD_TIMESTAMP_IN_FUTURE,)),
        (0, -4, (QuoteFreshnessIssue.SILVER_TIMESTAMP_IN_FUTURE,)),
        (
            61,
            -4,
            (
                QuoteFreshnessIssue.GOLD_QUOTE_STALE,
                QuoteFreshnessIssue.TIMESTAMP_SKEW_EXCEEDED,
                QuoteFreshnessIssue.SILVER_TIMESTAMP_IN_FUTURE,
            ),
        ),
    ],
)
def test_integrates_real_components_and_preserves_rejection_details(
    ratio: GoldSilverRatio,
    policy: QuoteFreshnessPolicy,
    gold_age: int,
    silver_age: int,
    issues: tuple[QuoteFreshnessIssue, ...],
) -> None:
    quotes = _with_ages(ratio, gold_age, silver_age)
    provider = InMemoryProvider(quotes)
    service = GoldSilverRatioService(provider, clock=lambda: CALCULATED_AT)

    result = GoldSilverRatioFeature(service, policy).evaluate()

    assert isinstance(result, RejectedGoldSilverRatio)
    assert result.assessment == QuoteFreshnessAssessment(
        gold_quote_age=timedelta(seconds=gold_age),
        silver_quote_age=timedelta(seconds=silver_age),
        timestamp_skew=timedelta(seconds=abs(gold_age - silver_age)),
        issues=issues,
    )
    assert result.ratio.gold is quotes.gold
    assert result.ratio.silver is quotes.silver
    assert result.ratio.calculated_at == CALCULATED_AT
    assert provider.requests == [CommoditySymbol.GOLD, CommoditySymbol.SILVER]


def test_offline_consumer_formats_only_accepted_results(
    ratio: GoldSilverRatio, policy: QuoteFreshnessPolicy
) -> None:
    formatter = Mock(wraps=format_gold_silver_ratio)
    for quotes in (ratio, _with_ages(ratio, 61, 60)):
        service = GoldSilverRatioService(
            InMemoryProvider(quotes), clock=lambda: CALCULATED_AT
        )
        result = GoldSilverRatioFeature(service, policy).evaluate()
        if isinstance(result, AcceptedGoldSilverRatio):
            rendered = formatter(result.ratio)
            assert "Gold–Silver Ratio: 83.94" in rendered
        else:
            assert result.assessment.issues == (QuoteFreshnessIssue.GOLD_QUOTE_STALE,)

    formatter.assert_called_once_with(ratio)


@pytest.mark.parametrize("symbol", [CommoditySymbol.GOLD, CommoditySymbol.SILVER])
def test_real_retrieval_failures_propagate_without_assessment(
    ratio: GoldSilverRatio, policy: QuoteFreshnessPolicy, symbol: CommoditySymbol
) -> None:
    provider = InMemoryProvider(ratio)
    failure = CommodityMarketDataError(f"{symbol} unavailable")
    provider.quotes[symbol] = failure
    service = GoldSilverRatioService(provider, clock=lambda: CALCULATED_AT)

    with (
        patch.object(QuoteFreshnessPolicy, "assess", autospec=True) as assess,
        pytest.raises(CommodityMarketDataError) as raised,
    ):
        GoldSilverRatioFeature(service, policy).evaluate()

    assert raised.value is failure
    assess.assert_not_called()
    assert provider.requests == (
        [CommoditySymbol.GOLD]
        if symbol is CommoditySymbol.GOLD
        else [CommoditySymbol.GOLD, CommoditySymbol.SILVER]
    )


@pytest.mark.parametrize(
    ("currency", "unit", "calculated_at", "message"),
    [
        ("EUR", "troy ounce", CALCULATED_AT, "same currency"),
        ("USD", "gram", CALCULATED_AT, "same unit"),
        ("USD", "troy ounce", CALCULATED_AT.replace(tzinfo=None), "timezone-aware"),
    ],
)
def test_real_domain_failures_propagate_without_assessment(
    ratio: GoldSilverRatio,
    policy: QuoteFreshnessPolicy,
    currency: str,
    unit: str,
    calculated_at: datetime,
    message: str,
) -> None:
    provider = InMemoryProvider(ratio)
    provider.quotes[CommoditySymbol.SILVER] = replace(
        ratio.silver, currency=currency, unit=unit
    )
    service = GoldSilverRatioService(provider, clock=lambda: calculated_at)

    with (
        patch.object(QuoteFreshnessPolicy, "assess", autospec=True) as assess,
        pytest.raises(ValueError, match=message),
    ):
        GoldSilverRatioFeature(service, policy).evaluate()

    assess.assert_not_called()


def test_preserves_original_domain_exception() -> None:
    failure = ValueError("Domain validation failed.")
    service = Mock(spec=GoldSilverRatioService)
    service.calculate.side_effect = failure
    policy = Mock(spec=QuoteFreshnessPolicy)

    with pytest.raises(ValueError) as raised:
        GoldSilverRatioFeature(service, policy).evaluate()

    assert raised.value is failure
    policy.assess.assert_not_called()
