"""Evaluate a calculated Gold–Silver Ratio against an injected freshness policy."""

from dataclasses import dataclass

from personal_finance.commodities.freshness import (
    QuoteFreshnessAssessment,
    QuoteFreshnessPolicy,
)
from personal_finance.commodities.models import GoldSilverRatio
from personal_finance.commodities.service import GoldSilverRatioService


@dataclass(frozen=True, slots=True)
class AcceptedGoldSilverRatio:
    """A ratio that met the supplied freshness limits at calculation time."""

    ratio: GoldSilverRatio
    assessment: QuoteFreshnessAssessment

    def __post_init__(self) -> None:
        if not self.assessment.is_acceptable:
            raise ValueError("An accepted ratio requires an acceptable assessment.")


@dataclass(frozen=True, slots=True)
class RejectedGoldSilverRatio:
    """A ratio that exceeded the supplied freshness limits at calculation time."""

    ratio: GoldSilverRatio
    assessment: QuoteFreshnessAssessment

    def __post_init__(self) -> None:
        if self.assessment.is_acceptable:
            raise ValueError("A rejected ratio requires an unacceptable assessment.")


type GoldSilverRatioFeatureResult = AcceptedGoldSilverRatio | RejectedGoldSilverRatio


class GoldSilverRatioFeature:
    """Coordinate ratio retrieval and assessment, leaving presentation to callers."""

    def __init__(
        self,
        service: GoldSilverRatioService,
        freshness_policy: QuoteFreshnessPolicy,
    ) -> None:
        self._service = service
        self._freshness_policy = freshness_policy

    def evaluate(self) -> GoldSilverRatioFeatureResult:
        """Assess one ratio, letting retrieval and domain failures propagate."""
        ratio = self._service.calculate()
        assessment = self._freshness_policy.assess(ratio)
        if assessment.is_acceptable:
            return AcceptedGoldSilverRatio(ratio, assessment)
        return RejectedGoldSilverRatio(ratio, assessment)
