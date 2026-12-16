"""Deterministic analytics for synthetic public-market observations."""

from dataclasses import replace
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal, localcontext

import pytest

from personal_finance.history.analytics import MarketHistory, Series, compare_returns
from personal_finance.history.models import (
    MarketObservation,
    ObservationQuality,
    ObservationType,
)
from personal_finance.history.observation_factory import (
    EUR_INR,
    GOLD_INR,
    GOLD_SILVER_RATIO,
    GOLD_USD,
    SILVER_INR,
    SILVER_USD,
    USD_INR,
    create_daily_observations,
)
from tests.personal_finance.test_market_history import _rates, _ratio_result

END = date(2026, 12, 14)


def _instant(day: date) -> datetime:
    return datetime.combine(day, time(8), UTC)


def _spot(days_ago: int, value: str, instrument: str = GOLD_USD) -> MarketObservation:
    day = END - timedelta(days=days_ago)
    return MarketObservation(
        f"scheduled:{instrument}:{day}",
        instrument,
        day,
        day,
        _instant(day),
        _instant(day),
        Decimal(value),
        "USD",
        "troy ounce",
        "Synthetic metals",
        ObservationType.SCHEDULED_SPOT,
        ObservationQuality.ACCEPTED,
    )


def _fx(
    days_ago: int, value: str, *, collected_ago: int, pair: str = USD_INR
) -> MarketObservation:
    day = END - timedelta(days=days_ago)
    collected = END - timedelta(days=collected_ago)
    return MarketObservation(
        f"reference:{pair}:{day}:{value}",
        pair,
        day,
        collected,
        None,
        _instant(collected),
        Decimal(value),
        "INR",
        f"INR per {pair[:3]}",
        "Synthetic FX",
        ObservationType.CURRENCY_REFERENCE,
        ObservationQuality.ACCEPTED,
    )


def test_exact_calendar_returns_and_decimal_changes() -> None:
    rows = (
        _spot(0, "110.1"),
        _spot(1, "110.1"),
        _spot(7, "100.0"),
        _spot(30, "122.333333333333333333"),
        _spot(90, "73.4"),
    )
    with localcontext() as context:
        context.prec = 3
        result = MarketHistory(rows).analyze(
            Series.of(rows[0]), end_date=END, as_of=_instant(END)
        )
    assert [change.period for change in result.changes] == [1, 7, 30, 90]
    for change, comparison in zip(result.changes, rows[1:], strict=True):
        assert change.available and change.exact_date
        assert change.comparison == comparison and change.latest == rows[0]
    assert result.changes[0].absolute == Decimal(0)
    assert result.changes[0].percent == Decimal(0)
    assert result.changes[1].absolute == Decimal("10.1")
    assert result.changes[1].percent == Decimal("10.1")
    assert result.changes[2].absolute == Decimal("-12.233333333333333333")
    assert result.changes[3].percent == Decimal("50")


def test_bounded_earlier_fallback_and_previous_available_date() -> None:
    latest, after_target, before_target = (
        _spot(0, "110"),
        _spot(6, "105"),
        _spot(10, "100"),
    )
    result = MarketHistory((latest, after_target, before_target)).analyze(
        Series.of(latest), end_date=END, as_of=_instant(END)
    )
    previous, week, month, quarter = result.changes
    assert previous.comparison == after_target
    assert previous.target_date == END - timedelta(days=1) and not previous.exact_date
    assert week.target_date == END - timedelta(days=7)
    assert week.comparison == before_target and week.percent == Decimal("10")
    assert not month.available and not quarter.available
    too_old = _spot(11, "100")
    result = MarketHistory((latest, after_target, too_old)).analyze(
        Series.of(latest), end_date=END, as_of=_instant(END)
    )
    assert result.changes[1].percent is None


@pytest.mark.parametrize(
    "different",
    [
        {"instrument_id": SILVER_USD},
        {"observation_type": ObservationType.HISTORICAL_CLOSE},
        {"currency": "INR"},
        {"unit": "gram"},
        {"source": "Different feed"},
        {"quality": ObservationQuality.INVALID},
        {"quality": ObservationQuality.STALE},
    ],
)
def test_incompatible_rows_are_excluded(different: dict[str, object]) -> None:
    latest = _spot(0, "100")
    incompatible = replace(_spot(1, "999"), **different)  # type: ignore[arg-type]
    result = MarketHistory((latest, incompatible)).analyze(
        Series.of(latest), end_date=END, as_of=_instant(END)
    )
    assert result.observations == (latest,)
    assert result.changes[0].comparison is None


def test_observed_ranges_and_moving_averages_expose_real_coverage() -> None:
    values = {0: "10", 1: "2", 3: "6", 6: "14", 7: "100", 30: "1", 89: "99"}
    rows = tuple(_spot(days, value) for days, value in values.items())
    result = MarketHistory(rows).analyze(
        Series.of(rows[0]), end_date=END, as_of=_instant(END)
    )
    week, month, quarter = result.ranges
    assert week.minimum == rows[1] and week.maximum == rows[3]
    assert month.maximum == rows[4] and quarter.minimum == rows[5]
    assert week.coverage.count == 4
    assert week.coverage.requested_days == week.coverage.available_days == 7
    assert week.coverage.missing_scheduled_days == 3
    assert week.coverage.first_date == rows[3].observation_date
    assert week.coverage.last_date == END
    assert result.averages_7d[-1].value == Decimal(8)
    assert result.averages_7d[-1].coverage.partial
    assert result.averages_7d[0].value is None
    assert result.averages_30d[-1].value is None
    populated = tuple(_spot(i, "100") for i in range(0, 30, 2))
    full = MarketHistory(populated).analyze(
        Series.of(rows[0]), end_date=END, as_of=_instant(END)
    )
    assert full.averages_30d[-1].value == Decimal(100)
    assert full.averages_30d[-1].coverage.count == 15


def test_fx_revisions_are_as_of_and_effective_dates_are_independent() -> None:
    friday = _fx(3, "90", collected_ago=3)
    revised = _fx(3, "91", collected_ago=1)
    monday = _fx(0, "92", collected_ago=0)
    late_revision = _fx(3, "109", collected_ago=-1)
    eur = _fx(1, "108", collected_ago=1, pair=EUR_INR)
    history = MarketHistory((late_revision, monday, friday, revised, friday, eur))
    early = history.analyze(Series.of(friday), end_date=END, as_of=friday.collected_at)
    assert early.observations == (friday,)
    usd_result = history.analyze(Series.of(friday), end_date=END, as_of=_instant(END))
    assert usd_result.observations == (revised, monday)
    assert usd_result.changes[0].comparison == revised
    assert not usd_result.changes[0].exact_date
    assert usd_result.ranges[0].coverage.missing_scheduled_days is None
    eur_result = history.analyze(Series.of(eur), end_date=END, as_of=_instant(END))
    assert eur_result.observations == (eur,)
    assert not eur_result.changes[0].available
    empty = MarketHistory(()).analyze(Series.of(eur), end_date=END, as_of=_instant(END))
    assert not empty.observations and empty.coverage.available_days == 0
    assert empty.ranges[0].minimum is None


def test_target_day_never_uses_a_revision_received_after_that_day() -> None:
    original = _fx(7, "90", collected_ago=7)
    revised = _fx(7, "91", collected_ago=6)
    latest = _fx(0, "99", collected_ago=0)
    result = MarketHistory((original, revised, latest)).analyze(
        Series.of(latest), end_date=END, as_of=_instant(END)
    )
    assert result.observations == (revised, latest)
    assert result.changes[1].comparison == original
    assert result.changes[1].percent == Decimal(10)


def _batch(
    days_ago: int, *, gold: str, silver: str, fx: str
) -> tuple[MarketObservation, ...]:
    day = END - timedelta(days=days_ago)
    instant = _instant(day)
    original = _ratio_result()
    result = replace(
        original,
        ratio=replace(
            original.ratio,
            gold=replace(original.ratio.gold, price=Decimal(gold), timestamp=instant),
            silver=replace(
                original.ratio.silver, price=Decimal(silver), timestamp=instant
            ),
            calculated_at=instant,
        ),
    )
    usd = replace(_rates()[0], effective_date=day, rate=Decimal(fx))
    return create_daily_observations(day, instant, result, usd, None)


def test_relative_performance_uses_actual_aligned_inputs() -> None:
    previous = _batch(7, gold="100", silver="20", fx="90")
    latest = _batch(0, gold="110", silver="22", fx="99")
    history = MarketHistory((*previous, *latest))
    analytics = {
        item.instrument_id: history.analyze(
            Series.of(item), end_date=END, as_of=_instant(END)
        )
        for item in latest
    }
    assert (
        compare_returns(analytics[GOLD_USD], analytics[SILVER_USD])[1].percentage_points
        == 0
    )
    assert (
        compare_returns(analytics[GOLD_INR], analytics[SILVER_INR])[1].percentage_points
        == 0
    )
    assert compare_returns(analytics[GOLD_INR], analytics[GOLD_USD])[
        1
    ].percentage_points == Decimal("11")
    assert compare_returns(analytics[SILVER_INR], analytics[SILVER_USD])[
        1
    ].percentage_points == Decimal("11")
    assert analytics[GOLD_SILVER_RATIO].changes[1].percent == 0

    missing_silver = MarketHistory(
        (
            *_batch(8, gold="100", silver="20", fx="90"),
            *_batch(1, gold="110", silver="22", fx="99"),
        )
    )
    silver_result = missing_silver.analyze(
        analytics[SILVER_USD].series, end_date=END, as_of=_instant(END)
    )
    assert silver_result.changes[1].available
    assert (
        compare_returns(analytics[GOLD_USD], silver_result)[1].percentage_points is None
    )


def test_inr_history_excludes_unreproducible_or_late_fx_and_never_pairs_different_quotes() -> (
    None
):
    previous = _batch(7, gold="100", silver="20", fx="90")
    latest = _batch(0, gold="110", silver="22", fx="99")
    inr, gold, fx = (
        next(item for item in latest if item.instrument_id == instrument)
        for instrument in (GOLD_INR, GOLD_USD, USD_INR)
    )
    for bad_input in (
        replace(gold, value=Decimal(105)),
        replace(fx, collected_at=fx.collected_at + timedelta(hours=1)),
    ):
        rows = tuple(
            bad_input if item.selection_key == bad_input.selection_key else item
            for item in latest
        )
        result = MarketHistory((*previous, *rows)).analyze(
            Series.of(inr), end_date=END, as_of=_instant(END)
        )
        assert len(result.observations) == 1

    exact = replace(gold, selection_key="input:exact")
    linked = replace(
        inr,
        source_observations=tuple(
            (
                replace(link, selection_key=exact.selection_key)
                if link.selection_key == gold.selection_key
                else link
            )
            for link in inr.source_observations
        ),
    )
    history = MarketHistory((*previous, *latest, exact, linked))
    usd_result = history.analyze(Series.of(gold), end_date=END, as_of=_instant(END))
    inr_result = history.analyze(Series.of(inr), end_date=END, as_of=_instant(END))
    assert inr_result.changes[1].available
    assert compare_returns(usd_result, inr_result)[1].percentage_points is None
