"""Retrieve the quotes needed to construct a Gold–Silver Ratio."""

from collections.abc import Callable
from datetime import UTC, datetime

from personal_finance.commodities.models import CommoditySymbol, GoldSilverRatio
from personal_finance.commodities.provider import CommodityMarketDataProvider


def _utc_now() -> datetime:
    return datetime.now(UTC)


class GoldSilverRatioService:
    """Retrieve gold and silver sequentially from an injected provider."""

    def __init__(
        self,
        provider: CommodityMarketDataProvider,
        *,
        clock: Callable[[], datetime] = _utc_now,
    ) -> None:
        self._provider = provider
        self._clock = clock

    def calculate(self) -> GoldSilverRatio:
        """Return a ratio with both original quotes and a calculation timestamp.

        Retrieval failures propagate as CommodityMarketDataError. The domain
        model rejects incompatible quotes or a naive calculation time with
        ValueError. Quote freshness and timestamp skew are evaluated separately.
        """
        gold = self._provider.get_price(CommoditySymbol.GOLD)
        silver = self._provider.get_price(CommoditySymbol.SILVER)
        return GoldSilverRatio(gold=gold, silver=silver, calculated_at=self._clock())
