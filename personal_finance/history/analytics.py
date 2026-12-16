"""Point-in-time Decimal analytics over compatible market observations."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from decimal import Context, Decimal, localcontext
from typing import Literal

from personal_finance.history.models import (
    SOURCE_INPUT_PREFIX,
    MarketObservation,
    ObservationQuality,
    ObservationType,
)
from personal_finance.history.observation_factory import (
    GOLD_INR,
    GOLD_USD,
    SILVER_INR,
    SILVER_USD,
)
from personal_finance.history.provenance import has_valid_provenance

Period = Literal[1, 7, 30, 90]
PERIODS: tuple[Period, ...] = (1, 7, 30, 90)
_IST = timezone(timedelta(hours=5, minutes=30))
_FALLBACK = timedelta(days=3)
_USD_INPUT = {GOLD_INR: GOLD_USD, SILVER_INR: SILVER_USD}


@dataclass(frozen=True, slots=True)
class Series:
    """Explicit compatibility identity for a series."""

    instrument_id: str
    observation_type: ObservationType
    currency: str | None
    unit: str
    source: str

    @classmethod
    def of(cls, item: MarketObservation) -> "Series":
        return cls(
            item.instrument_id,
            item.observation_type,
            item.currency,
            item.unit,
            item.source,
        )


@dataclass(frozen=True, slots=True)
class Coverage:
    start_date: date
    end_date: date
    first_date: date | None
    last_date: date | None
    count: int
    missing_scheduled_days: int | None

    @property
    def requested_days(self) -> int:
        return (self.end_date - self.start_date).days + 1

    @property
    def available_days(self) -> int:
        if self.first_date is None or self.last_date is None:
            return 0
        return (self.last_date - self.first_date).days + 1

    @property
    def partial(self) -> bool:
        return self.count < self.requested_days


@dataclass(frozen=True, slots=True)
class Change:
    period: Period
    target_date: date
    latest: MarketObservation | None
    comparison: MarketObservation | None
    absolute: Decimal | None
    percent: Decimal | None

    @property
    def available(self) -> bool:
        return self.percent is not None

    @property
    def exact_date(self) -> bool:
        return (
            self.comparison is not None
            and self.comparison.observation_date == self.target_date
        )


@dataclass(frozen=True, slots=True)
class ObservedRange:
    coverage: Coverage
    minimum: MarketObservation | None
    maximum: MarketObservation | None


@dataclass(frozen=True, slots=True)
class MovingAverage:
    coverage: Coverage
    minimum_observations: int
    value: Decimal | None


@dataclass(frozen=True, slots=True)
class SeriesAnalytics:
    series: Series
    observations: tuple[MarketObservation, ...]
    coverage: Coverage
    changes: tuple[Change, ...]
    ranges: tuple[ObservedRange, ...]
    averages_7d: tuple[MovingAverage, ...]
    averages_30d: tuple[MovingAverage, ...]


@dataclass(frozen=True, slots=True)
class RelativeChange:
    left: Change
    right: Change
    percentage_points: Decimal | None


class MarketHistory:
    """Analyze stored and synthetic inputs via the same observation interface."""

    def __init__(self, observations: Iterable[MarketObservation]) -> None:
        self._by_key = {item.selection_key: item for item in observations}
        self._series: dict[Series, list[MarketObservation]] = {}
        for item in self._by_key.values():
            if (
                item.quality is ObservationQuality.ACCEPTED
                and not item.selection_key.startswith(SOURCE_INPUT_PREFIX)
                and has_valid_provenance(item, self._by_key)
            ):
                self._series.setdefault(Series.of(item), []).append(item)

    @property
    def available_series(self) -> tuple[Series, ...]:
        """List eligible compatibility identities without combining distinct series."""
        return tuple(self._series)

    def analyze(
        self, series: Series, *, end_date: date, as_of: datetime
    ) -> SeriesAnalytics:
        """Freeze historical comparison values at their respective target dates."""
        if as_of.utcoffset() is None:
            raise ValueError("Analytics cutoff must be timezone-aware.")
        end_date = min(end_date, as_of.astimezone(_IST).date())
        items = self._select(series, end_date, min(as_of, _day_end(end_date)))
        latest = items[-1] if items else None
        anchor = latest.observation_date if latest else end_date
        changes: list[Change] = []
        for period in PERIODS:
            target = anchor - timedelta(days=period)
            eligible = self._select(series, target, min(as_of, _day_end(target)))
            comparison = eligible[-1] if eligible else None
            # Previous available observation has no fallback limit. Period returns do.
            if (
                period != 1
                and comparison
                and comparison.observation_date < target - _FALLBACK
            ):
                comparison = None
            absolute = percent = None
            if latest is not None and comparison is not None:
                absolute = _exact_difference(latest.value, comparison.value)
                with localcontext(Context(prec=50)):
                    percent = absolute * 100 / comparison.value
            changes.append(
                Change(period, target, latest, comparison, absolute, percent)
            )

        ranges = []
        for period in (7, 30, 90):
            start = anchor - timedelta(days=period - 1)
            window = tuple(
                item for item in items if start <= item.observation_date <= anchor
            )
            ranges.append(
                ObservedRange(
                    _coverage(series, window, start, anchor),
                    min(window, key=lambda item: item.value, default=None),
                    max(window, key=lambda item: item.value, default=None),
                )
            )
        return SeriesAnalytics(
            series,
            items,
            _coverage(
                series,
                items,
                items[0].observation_date if items else end_date,
                end_date,
            ),
            tuple(changes),
            tuple(ranges),
            self._averages(series, items, as_of, days=7, minimum=4),
            self._averages(series, items, as_of, days=30, minimum=15),
        )

    def _select(
        self, series: Series, target: date, cutoff: datetime
    ) -> tuple[MarketObservation, ...]:
        by_date: dict[date, MarketObservation] = {}
        for item in self._series.get(series, ()):
            day = item.observation_date
            if day > target or item.collected_at > cutoff:
                continue
            existing = by_date.get(day)
            if existing is None:
                by_date[day] = item
                continue
            incoming = (item.collected_at, item.selection_key)
            selected = (existing.collected_at, existing.selection_key)
            if series.observation_type is ObservationType.SCHEDULED_SPOT:
                if incoming < selected:
                    by_date[day] = item
            elif incoming > selected:
                by_date[day] = item
        return tuple(by_date[day] for day in sorted(by_date))

    def _averages(
        self,
        series: Series,
        items: tuple[MarketObservation, ...],
        as_of: datetime,
        *,
        days: int,
        minimum: int,
    ) -> tuple[MovingAverage, ...]:
        points = []
        for item in items:
            end = item.observation_date
            start = end - timedelta(days=days - 1)
            window = tuple(
                row
                for row in self._select(series, end, min(as_of, _day_end(end)))
                if row.observation_date >= start
            )
            with localcontext(Context(prec=80)):
                value = (
                    sum((row.value for row in window), Decimal(0)) / len(window)
                    if len(window) >= minimum
                    else None
                )
            points.append(
                MovingAverage(_coverage(series, window, start, end), minimum, value)
            )
        return tuple(points)


def compare_returns(
    left: SeriesAnalytics, right: SeriesAnalytics
) -> tuple[RelativeChange, ...]:
    """Subtract right returns from left at compatible, identical endpoints."""
    left_series, right_series = left.series, right.series
    instruments = {left_series.instrument_id, right_series.instrument_id}
    provenance_required = any(
        instruments == {inr, usd} for inr, usd in _USD_INPUT.items()
    )
    compatible = left_series.observation_type is right_series.observation_type and (
        provenance_required
        or (
            left_series.currency == right_series.currency
            and (
                instruments == {GOLD_INR, SILVER_INR}
                or left_series.unit == right_series.unit
            )
            and left_series.source == right_series.source
        )
    )
    results = []
    for a, b in zip(left.changes, right.changes, strict=True):
        difference = None
        if (
            compatible
            and a.period == b.period
            and a.percent is not None
            and b.percent is not None
            and _aligned(a.latest, b.latest, provenance_required)
            and _aligned(a.comparison, b.comparison, provenance_required)
        ):
            with localcontext(Context(prec=80)):
                difference = a.percent - b.percent
        results.append(RelativeChange(a, b, difference))
    return tuple(results)


def _aligned(
    left: MarketObservation | None, right: MarketObservation | None, check_input: bool
) -> bool:
    if left is None or right is None or left.observation_date != right.observation_date:
        return False
    if not check_input:
        return True
    inr, usd = (left, right) if left.instrument_id in _USD_INPUT else (right, left)
    role = "gold_usd_input" if inr.instrument_id == GOLD_INR else "silver_usd_input"
    return any(
        link.role == role and link.selection_key == usd.selection_key
        for link in inr.source_observations
    )


def _exact_difference(left: Decimal, right: Decimal) -> Decimal:
    highest_place = max(left.adjusted(), right.adjusted())
    lowest_place = min(int(left.as_tuple().exponent), int(right.as_tuple().exponent))
    with localcontext(Context(prec=highest_place - lowest_place + 2)):
        return left - right


def _day_end(day: date) -> datetime:
    return datetime.combine(day, time.max, _IST)


def _coverage(
    series: Series, items: tuple[MarketObservation, ...], start: date, end: date
) -> Coverage:
    missing = (
        (end - start).days + 1 - len(items)
        if series.observation_type is ObservationType.SCHEDULED_SPOT
        else None
    )
    return Coverage(
        start,
        end,
        items[0].observation_date if items else None,
        items[-1].observation_date if items else None,
        len(items),
        missing,
    )
