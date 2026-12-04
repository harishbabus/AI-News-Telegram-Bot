from dataclasses import FrozenInstanceError, replace
from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal
from typing import cast
from zoneinfo import ZoneInfo

import pytest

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

CALCULATED_AT = datetime(2026, 12, 4, 23, 58, tzinfo=UTC)
MAX_AGE = timedelta(minutes=1)
MAX_SKEW = timedelta(seconds=10)
FUTURE_TOLERANCE = timedelta(seconds=3)
TICK = timedelta(microseconds=1)
ZERO = timedelta()


@pytest.fixture
def ratio() -> GoldSilverRatio:
    gold = CommodityPrice(
        CommoditySymbol.GOLD,
        Decimal("3639.01001"),
        "USD",
        "troy ounce",
        CALCULATED_AT,
        "Test source",
    )
    silver = replace(gold, symbol=CommoditySymbol.SILVER, price=Decimal("43.349998"))
    return GoldSilverRatio(gold, silver, CALCULATED_AT)


@pytest.fixture
def policy() -> QuoteFreshnessPolicy:
    return QuoteFreshnessPolicy(MAX_AGE, MAX_SKEW, FUTURE_TOLERANCE)


def _with_ages(
    ratio: GoldSilverRatio, gold_age: timedelta, silver_age: timedelta
) -> GoldSilverRatio:
    return replace(
        ratio,
        gold=replace(ratio.gold, timestamp=ratio.calculated_at - gold_age),
        silver=replace(ratio.silver, timestamp=ratio.calculated_at - silver_age),
    )


def test_accepts_positive_max_age_and_zero_skew_and_future_limits(
    ratio: GoldSilverRatio,
) -> None:
    policy = QuoteFreshnessPolicy(TICK, ZERO, ZERO)

    assert policy.assess(ratio) == QuoteFreshnessAssessment(ZERO, ZERO, ZERO, ())
    assert policy.assess(ratio).is_acceptable


@pytest.mark.parametrize(
    ("age", "skew", "future", "field"),
    [
        (ZERO, MAX_SKEW, FUTURE_TOLERANCE, "max_quote_age"),
        (-TICK, MAX_SKEW, FUTURE_TOLERANCE, "max_quote_age"),
        (MAX_AGE, -TICK, FUTURE_TOLERANCE, "max_timestamp_skew"),
        (MAX_AGE, MAX_SKEW, -TICK, "max_future_tolerance"),
    ],
)
def test_rejects_invalid_threshold_values(
    age: timedelta, skew: timedelta, future: timedelta, field: str
) -> None:
    with pytest.raises(ValueError, match=field):
        QuoteFreshnessPolicy(age, skew, future)


@pytest.mark.parametrize(
    ("age", "skew", "future", "field"),
    [
        (60, MAX_SKEW, FUTURE_TOLERANCE, "max_quote_age"),
        (MAX_AGE, "10", FUTURE_TOLERANCE, "max_timestamp_skew"),
        (MAX_AGE, MAX_SKEW, None, "max_future_tolerance"),
    ],
)
def test_rejects_non_timedelta_thresholds(
    age: object, skew: object, future: object, field: str
) -> None:
    with pytest.raises(TypeError, match=field):
        QuoteFreshnessPolicy(
            cast(timedelta, age), cast(timedelta, skew), cast(timedelta, future)
        )


@pytest.mark.parametrize(
    ("gold_age", "silver_age", "issues"),
    [
        (MAX_AGE - TICK, MAX_AGE - TICK, ()),
        (MAX_AGE, MAX_AGE, ()),
        (MAX_AGE + TICK, MAX_AGE, (QuoteFreshnessIssue.GOLD_QUOTE_STALE,)),
        (MAX_AGE, MAX_AGE + TICK, (QuoteFreshnessIssue.SILVER_QUOTE_STALE,)),
        (
            MAX_AGE + TICK,
            MAX_AGE + TICK,
            (
                QuoteFreshnessIssue.GOLD_QUOTE_STALE,
                QuoteFreshnessIssue.SILVER_QUOTE_STALE,
            ),
        ),
    ],
)
def test_assesses_quote_age_at_microsecond_boundaries(
    policy: QuoteFreshnessPolicy,
    ratio: GoldSilverRatio,
    gold_age: timedelta,
    silver_age: timedelta,
    issues: tuple[QuoteFreshnessIssue, ...],
) -> None:
    actual = policy.assess(_with_ages(ratio, gold_age, silver_age))

    assert actual.gold_quote_age == gold_age
    assert actual.silver_quote_age == silver_age
    assert actual.issues == issues
    assert actual.is_acceptable is (not issues)


@pytest.mark.parametrize(
    ("gold_age", "silver_age", "expected_skew", "exceeds_limit"),
    [
        (ZERO, ZERO, ZERO, False),
        (ZERO, MAX_SKEW - TICK, MAX_SKEW - TICK, False),
        (MAX_SKEW, ZERO, MAX_SKEW, False),
        (MAX_SKEW + TICK, ZERO, MAX_SKEW + TICK, True),
        (ZERO, MAX_SKEW + TICK, MAX_SKEW + TICK, True),
    ],
)
def test_assesses_absolute_timestamp_skew_at_boundaries(
    policy: QuoteFreshnessPolicy,
    ratio: GoldSilverRatio,
    gold_age: timedelta,
    silver_age: timedelta,
    expected_skew: timedelta,
    exceeds_limit: bool,
) -> None:
    actual = policy.assess(_with_ages(ratio, gold_age, silver_age))

    assert actual.timestamp_skew == expected_skew
    assert actual.issues == (
        (QuoteFreshnessIssue.TIMESTAMP_SKEW_EXCEEDED,) if exceeds_limit else ()
    )


@pytest.mark.parametrize(
    ("gold_age", "silver_age", "issues"),
    [
        (-(FUTURE_TOLERANCE - TICK), ZERO, ()),
        (-FUTURE_TOLERANCE, -FUTURE_TOLERANCE, ()),
        (
            -FUTURE_TOLERANCE - TICK,
            ZERO,
            (QuoteFreshnessIssue.GOLD_TIMESTAMP_IN_FUTURE,),
        ),
        (
            ZERO,
            -FUTURE_TOLERANCE - TICK,
            (QuoteFreshnessIssue.SILVER_TIMESTAMP_IN_FUTURE,),
        ),
        (
            -FUTURE_TOLERANCE - TICK,
            -FUTURE_TOLERANCE - TICK,
            (
                QuoteFreshnessIssue.GOLD_TIMESTAMP_IN_FUTURE,
                QuoteFreshnessIssue.SILVER_TIMESTAMP_IN_FUTURE,
            ),
        ),
    ],
)
def test_preserves_signed_ages_and_applies_future_tolerance(
    policy: QuoteFreshnessPolicy,
    ratio: GoldSilverRatio,
    gold_age: timedelta,
    silver_age: timedelta,
    issues: tuple[QuoteFreshnessIssue, ...],
) -> None:
    actual = policy.assess(_with_ages(ratio, gold_age, silver_age))

    assert actual.gold_quote_age == gold_age
    assert actual.silver_quote_age == silver_age
    assert actual.issues == issues
    assert actual.is_acceptable is (not issues)


def test_zero_skew_and_future_limits_reject_a_single_tick(
    ratio: GoldSilverRatio,
) -> None:
    policy = QuoteFreshnessPolicy(MAX_AGE, ZERO, ZERO)

    actual = policy.assess(_with_ages(ratio, -TICK, ZERO))

    assert actual.timestamp_skew == TICK
    assert actual.issues == (
        QuoteFreshnessIssue.TIMESTAMP_SKEW_EXCEEDED,
        QuoteFreshnessIssue.GOLD_TIMESTAMP_IN_FUTURE,
    )


def test_maximum_timedelta_future_tolerance_is_valid(ratio: GoldSilverRatio) -> None:
    policy = QuoteFreshnessPolicy(MAX_AGE, MAX_SKEW, timedelta.max)

    assert policy.assess(_with_ages(ratio, -TICK, ZERO)).is_acceptable


@pytest.mark.parametrize(
    ("gold_age", "silver_age", "issue_ids"),
    [
        (MAX_AGE + TICK, ZERO, ("GOLD_QUOTE_STALE", "TIMESTAMP_SKEW_EXCEEDED")),
        (
            MAX_AGE + TICK,
            MAX_AGE + MAX_SKEW + TICK * 2,
            ("GOLD_QUOTE_STALE", "SILVER_QUOTE_STALE", "TIMESTAMP_SKEW_EXCEEDED"),
        ),
        (
            MAX_AGE + TICK,
            -FUTURE_TOLERANCE - TICK,
            (
                "GOLD_QUOTE_STALE",
                "TIMESTAMP_SKEW_EXCEEDED",
                "SILVER_TIMESTAMP_IN_FUTURE",
            ),
        ),
    ],
)
def test_returns_all_applicable_issues_in_stable_order(
    policy: QuoteFreshnessPolicy,
    ratio: GoldSilverRatio,
    gold_age: timedelta,
    silver_age: timedelta,
    issue_ids: tuple[str, ...],
) -> None:
    actual = policy.assess(_with_ages(ratio, gold_age, silver_age))

    assert isinstance(actual.issues, tuple)
    assert tuple(issue.value for issue in actual.issues) == issue_ids
    assert not actual.is_acceptable


def test_normalizes_equivalent_instants_across_offsets_and_date_rollover(
    policy: QuoteFreshnessPolicy, ratio: GoldSilverRatio
) -> None:
    instant = CALCULATED_AT - timedelta(seconds=15)
    gold_time = instant.astimezone(timezone(timedelta(hours=5, minutes=30)))
    silver_time = instant.astimezone(timezone(timedelta(hours=-8)))
    reference = CALCULATED_AT.astimezone(timezone(timedelta(hours=2)))
    quotes = GoldSilverRatio(
        replace(ratio.gold, timestamp=gold_time),
        replace(ratio.silver, timestamp=silver_time),
        reference,
    )

    actual = policy.assess(quotes)

    age = timedelta(seconds=15)
    assert actual == QuoteFreshnessAssessment(age, age, ZERO, ())
    assert policy.assess(quotes) == actual
    assert quotes.gold.timestamp is gold_time
    assert quotes.silver.timestamp is silver_time
    assert quotes.calculated_at is reference


def test_measures_elapsed_time_across_daylight_saving_fold(
    ratio: GoldSilverRatio,
) -> None:
    new_york = ZoneInfo("America/New_York")
    first = datetime(2026, 11, 1, 1, 30, tzinfo=new_york)
    second = first.replace(fold=1)
    hour = timedelta(hours=1)
    policy = QuoteFreshnessPolicy(hour, hour, ZERO)
    quotes = GoldSilverRatio(
        replace(ratio.gold, timestamp=first),
        replace(ratio.silver, timestamp=second),
        second,
    )

    assert policy.assess(quotes) == QuoteFreshnessAssessment(hour, ZERO, hour, ())


def test_policy_and_assessment_are_immutable(
    policy: QuoteFreshnessPolicy, ratio: GoldSilverRatio
) -> None:
    assessment = policy.assess(ratio)

    with pytest.raises(FrozenInstanceError):
        policy.max_quote_age = TICK  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        assessment.gold_quote_age = TICK  # type: ignore[misc]
