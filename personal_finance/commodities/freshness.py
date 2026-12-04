"""Assess provider quote timestamps at the ratio's calculation time."""

from dataclasses import dataclass
from datetime import UTC, timedelta
from enum import StrEnum

from personal_finance.commodities.models import GoldSilverRatio

_ZERO = timedelta()


class QuoteFreshnessIssue(StrEnum):
    GOLD_QUOTE_STALE = "GOLD_QUOTE_STALE"
    SILVER_QUOTE_STALE = "SILVER_QUOTE_STALE"
    TIMESTAMP_SKEW_EXCEEDED = "TIMESTAMP_SKEW_EXCEEDED"
    GOLD_TIMESTAMP_IN_FUTURE = "GOLD_TIMESTAMP_IN_FUTURE"
    SILVER_TIMESTAMP_IN_FUTURE = "SILVER_TIMESTAMP_IN_FUTURE"


@dataclass(frozen=True, slots=True)
class QuoteFreshnessAssessment:
    """Signed quote ages, absolute timestamp skew, and all policy violations."""

    gold_quote_age: timedelta
    silver_quote_age: timedelta
    timestamp_skew: timedelta
    issues: tuple[QuoteFreshnessIssue, ...]

    @property
    def is_acceptable(self) -> bool:
        return not self.issues


@dataclass(frozen=True, slots=True)
class QuoteFreshnessPolicy:
    """Evaluate explicitly supplied limits on provider timestamp durations."""

    max_quote_age: timedelta
    max_timestamp_skew: timedelta
    max_future_tolerance: timedelta

    def __post_init__(self) -> None:
        for field, limit in (
            ("max_quote_age", self.max_quote_age),
            ("max_timestamp_skew", self.max_timestamp_skew),
            ("max_future_tolerance", self.max_future_tolerance),
        ):
            if not isinstance(limit, timedelta):
                raise TypeError(f"{field} must be a timedelta.")

        if self.max_quote_age <= _ZERO:
            raise ValueError("max_quote_age must be strictly positive.")
        if self.max_timestamp_skew < _ZERO:
            raise ValueError("max_timestamp_skew must be non-negative.")
        if self.max_future_tolerance < _ZERO:
            raise ValueError("max_future_tolerance must be non-negative.")

    def assess(self, ratio: GoldSilverRatio) -> QuoteFreshnessAssessment:
        """Evaluate inclusive limits at calculation time using UTC instants.

        Issues are ordered by stale gold, stale silver, excessive skew,
        future gold, then future silver.
        """
        reference = ratio.calculated_at.astimezone(UTC)
        gold = ratio.gold.timestamp.astimezone(UTC)
        silver = ratio.silver.timestamp.astimezone(UTC)
        gold_quote_age = reference - gold
        silver_quote_age = reference - silver
        timestamp_skew = abs(gold - silver)

        issues: list[QuoteFreshnessIssue] = []
        if gold_quote_age > self.max_quote_age:
            issues.append(QuoteFreshnessIssue.GOLD_QUOTE_STALE)
        if silver_quote_age > self.max_quote_age:
            issues.append(QuoteFreshnessIssue.SILVER_QUOTE_STALE)
        if timestamp_skew > self.max_timestamp_skew:
            issues.append(QuoteFreshnessIssue.TIMESTAMP_SKEW_EXCEEDED)
        if -gold_quote_age > self.max_future_tolerance:
            issues.append(QuoteFreshnessIssue.GOLD_TIMESTAMP_IN_FUTURE)
        if -silver_quote_age > self.max_future_tolerance:
            issues.append(QuoteFreshnessIssue.SILVER_TIMESTAMP_IN_FUTURE)

        return QuoteFreshnessAssessment(
            gold_quote_age=gold_quote_age,
            silver_quote_age=silver_quote_age,
            timestamp_skew=timestamp_skew,
            issues=tuple(issues),
        )
