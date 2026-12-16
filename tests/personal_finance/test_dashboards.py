"""Headless dashboard structure, availability and resource tests."""

from collections.abc import Sequence
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal
from io import BytesIO
from math import isnan
from typing import cast
from unittest.mock import patch

import pytest
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from PIL import Image

from personal_finance.dashboards import (
    DASHBOARD_HEIGHT,
    DASHBOARD_WIDTH,
    DashboardData,
    DashboardKind,
    DashboardRenderer,
    _relative_text,
    performance_label,
)
from personal_finance.history.analytics import MarketHistory, Series, compare_returns
from personal_finance.history.models import MarketObservation, ObservationType
from personal_finance.history.observation_factory import (
    GOLD_SILVER_RATIO,
    GOLD_USD,
    SILVER_USD,
    USD_INR,
    create_daily_observations,
)
from tests.personal_finance.test_market_analytics import END, _batch, _fx, _instant
from tests.personal_finance.test_market_history import _rates, _ratio_result


def synthetic_dashboard_data(
    *, sparse: bool = False, length: int = 103
) -> DashboardData:
    """Use realistic gaps, distinct currencies, and a separately fetched live quote."""
    rows: list[MarketObservation] = []
    current: tuple[MarketObservation, ...] = ()
    if sparse:
        current = (_fx(0, "91.20", collected_ago=0),)
        rows.extend((_fx(3, "91.05", collected_ago=3), *current))
    else:
        usd, eur = _rates()
        for i in range(103 - length, 103):
            day = END - timedelta(days=102 - i)
            instant = _instant(day)
            if day.weekday() < 5 and i not in {49, 79}:
                usd = replace(
                    usd,
                    effective_date=day,
                    rate=Decimal("83") + Decimal(i) / 18 + Decimal(i % 5) / 8,
                    source="Synthetic FX",
                )
                if day != END:
                    eur = replace(
                        eur,
                        effective_date=day,
                        rate=Decimal("104") - Decimal(i) / 33 + Decimal(i % 7) / 10,
                        source="Synthetic FX",
                    )
            if i in {24, 50, 74, 95}:
                continue
            original = _ratio_result()
            ratio = replace(
                original.ratio,
                gold=replace(
                    original.ratio.gold,
                    timestamp=instant,
                    source="Synthetic metals",
                    price=Decimal(3300 + 7 * i + i % 17 * 9 - 22 * max(0, i - 91)),
                ),
                silver=replace(
                    original.ratio.silver,
                    timestamp=instant,
                    source="Synthetic metals",
                    price=Decimal("49")
                    - Decimal(i) / 8
                    + Decimal(i % 11) / 5
                    + Decimal(max(0, i - 88)) / 4,
                ),
                calculated_at=instant,
            )
            current = create_daily_observations(
                day, instant, replace(original, ratio=ratio), usd, eur
            )
            rows.extend(current)

        # Simulate a second current quote after the day already has canonical rows.
        live_at = _instant(END) + timedelta(minutes=2)
        live_ratio = replace(
            ratio,
            gold=replace(ratio.gold, price=Decimal("3742.25"), timestamp=live_at),
            silver=replace(ratio.silver, timestamp=live_at),
            calculated_at=live_at,
        )
        current = create_daily_observations(
            END, live_at, replace(original, ratio=live_ratio), usd, eur
        )

    # Match the repository's first-seen FX deduplication.
    unique: dict[str, MarketObservation] = {}

    def as_synthetic(row: MarketObservation) -> MarketObservation:
        if row.instrument_id == GOLD_SILVER_RATIO:
            return replace(row, source="Derived from synthetic metals")
        return row

    current = tuple(as_synthetic(row) for row in current)
    for row in rows:
        unique.setdefault(row.selection_key, as_synthetic(row))
    history = MarketHistory(unique.values())
    results = {
        row.instrument_id: history.analyze(
            Series.of(row), end_date=END, as_of=_instant(END)
        )
        for row in current
    }
    live = {row.instrument_id: row for row in current}
    relative = (
        compare_returns(results[GOLD_USD], results[SILVER_USD])
        if GOLD_USD in results and SILVER_USD in results
        else ()
    )
    return DashboardData(END, live, results, relative, synthetic=True)


@pytest.fixture(scope="module")
def dashboard_data() -> DashboardData:
    return synthetic_dashboard_data()


@pytest.mark.parametrize("kind", list(DashboardKind))
def test_headless_dashboard_png_and_cleanup(
    dashboard_data: DashboardData, kind: DashboardKind
) -> None:
    inspected: list[tuple[Figure, BytesIO]] = []
    original = FigureCanvasAgg.print_figure

    def inspect(canvas: FigureCanvasAgg, buffer: BytesIO, **kwargs: object) -> None:
        inspected.append((canvas.figure, buffer))
        canvas.figure.draw_without_rendering()
        title, subtitle = canvas.figure.texts[:2]
        assert title.get_window_extent().y0 - subtitle.get_window_extent().y1 > 12
        original(canvas, buffer, format="png")

    with patch.object(FigureCanvasAgg, "print_figure", inspect):
        png = DashboardRenderer().render(kind, dashboard_data)
    assert png is not None and len(png) < 2_000_000
    with Image.open(BytesIO(png)) as image:
        assert image.format == "PNG"
        assert image.size == (DASHBOARD_WIDTH, DASHBOARD_HEIGHT)
        image.verify()
    figure, buffer = inspected[0]
    assert buffer.closed and not figure.axes and figure.canvas is None


def test_figure_and_buffer_are_released_after_failure(
    dashboard_data: DashboardData,
) -> None:
    inspected: list[tuple[Figure, BytesIO]] = []

    def fail(canvas: FigureCanvasAgg, buffer: BytesIO, **kwargs: object) -> None:
        inspected.append((canvas.figure, buffer))
        raise ValueError("synthetic PNG write error")

    with (
        patch.object(FigureCanvasAgg, "print_figure", fail),
        pytest.raises(ValueError, match="synthetic PNG write"),
    ):
        DashboardRenderer().render(DashboardKind.COMMODITIES, dashboard_data)
    figure, buffer = inspected[0]
    assert buffer.closed and not figure.axes and figure.canvas is None


def test_empty_or_single_observation_has_no_dashboard() -> None:
    rate = _fx(0, "90", collected_ago=0)
    history = MarketHistory((rate,))
    single = history.analyze(Series.of(rate), end_date=END, as_of=_instant(END))
    for data in (
        DashboardData(END, {}, {}),
        DashboardData(END, {USD_INR: rate}, {USD_INR: single}),
    ):
        for kind in DashboardKind:
            assert DashboardRenderer().render(kind, data) is None


def test_partial_currency_connects_weekend_and_compacts_unavailable_panel() -> None:
    data = synthetic_dashboard_data(sparse=True)
    found: dict[str, object] = {}

    def inspect(canvas: FigureCanvasAgg, buffer: BytesIO, **kwargs: object) -> None:
        current, performance = canvas.figure.axes
        points = cast(Sequence[float], current.lines[0].get_ydata())
        found["values"] = tuple(points)
        found["currency"] = {text.get_text() for text in canvas.figure.texts}
        assert current.get_position().height > 0.2
        found["bars"] = len(performance.patches)
        found["annotations"] = [text.get_text() for text in performance.texts]

    with patch.object(FigureCanvasAgg, "print_figure", inspect):
        DashboardRenderer().render(DashboardKind.CURRENCY, data)
    assert found["values"] == (91.05, 91.2)
    assert "₹91.20" in str(found["currency"])
    assert "Effective 14 Dec 2026  |  Synthetic FX" in str(found["currency"])
    assert "EUR/INR: history unavailable" in str(found["currency"])
    assert found["bars"] == 1
    assert {"N/A", "+0.2%\n11 Dec"} <= set(cast(list[str], found["annotations"]))
    assert DashboardRenderer().render(DashboardKind.RATIO, data) is None


def test_live_card_and_history_plot_show_different_same_day_quotes(
    dashboard_data: DashboardData,
) -> None:
    found: dict[str, object] = {}

    def inspect(canvas: FigureCanvasAgg, buffer: BytesIO, **kwargs: object) -> None:
        gold = canvas.figure.axes[0]
        found["last"] = cast(Sequence[float], gold.lines[0].get_ydata())[-1]
        found["text"] = [text.get_text() for text in canvas.figure.texts]

    with patch.object(FigureCanvasAgg, "print_figure", inspect):
        DashboardRenderer().render(DashboardKind.COMMODITIES, dashboard_data)
    stored = dashboard_data.analytics[GOLD_USD].observations[-1]
    assert found["last"] == float(stored.value) != 3742.25
    assert "$3,742.25" in str(found["text"]) and "Stored Gold USD / troy oz" in str(
        found["text"]
    )
    assert (
        f"Latest stored: ${stored.value:,.2f}  |  {stored.observation_date:%d %b %Y}"
        in cast(list[str], found["text"])
    )


@pytest.mark.parametrize(
    ("kind", "labels"),
    [
        (DashboardKind.COMMODITIES, [("Gold", "Silver"), ("Gold", "Silver")]),
        (DashboardKind.CURRENCY, [("USD/INR", "EUR/INR")]),
    ],
)
def test_grouped_charts_have_legends_and_clear_footers(
    dashboard_data: DashboardData, kind: DashboardKind, labels: list[tuple[str, str]]
) -> None:
    def inspect(canvas: FigureCanvasAgg, buffer: BytesIO, **kwargs: object) -> None:
        canvas.figure.draw_without_rendering()
        figure = canvas.figure
        axes = figure.axes[-len(labels) :]
        source = next(
            text for text in figure.texts if text.get_text().startswith("Sources:")
        )
        for axis, expected in zip(axes, labels, strict=True):
            legend = axis.get_legend()
            assert legend is not None
            assert tuple(item.get_text() for item in legend.get_texts()) == expected
            assert legend.get_window_extent().y0 > axis.get_window_extent().y1
            assert any(bar.get_hatch() == "//" for bar in axis.patches)
            assert min(
                tick.get_window_extent().y0 for tick in axis.get_xticklabels()
            ) > (source.get_window_extent().y1 + 8)

    with patch.object(FigureCanvasAgg, "print_figure", inspect):
        DashboardRenderer().render(kind, dashboard_data)


def test_fx_plot_bridges_only_friday_to_monday() -> None:
    offsets = (17, 13, 10, 7, 5, 3, 0)
    rates = tuple(
        _fx(offset, str(90 + i), collected_ago=offset)
        for i, offset in enumerate(offsets)
    )
    result = MarketHistory(rates).analyze(
        Series.of(rates[-1]), end_date=END, as_of=_instant(END)
    )
    data = DashboardData(END, {USD_INR: rates[-1]}, {USD_INR: result})

    def inspect(canvas: FigureCanvasAgg, buffer: BytesIO, **kwargs: object) -> None:
        line = canvas.figure.axes[0].lines[0]
        pairs = list(
            zip(
                cast(Sequence[int], line.get_xdata()),
                cast(Sequence[float], line.get_ydata()),
                strict=True,
            )
        )
        actual = [(row.observation_date.toordinal(), float(row.value)) for row in rates]
        assert [(day, value) for day, value in pairs if not isnan(value)] == actual
        # Friday to Tuesday and missing weekdays retain breaks.
        assert [day for day, value in pairs if isnan(value)] == [
            (END - timedelta(days=offset)).toordinal() for offset in (16, 12, 6, 4)
        ]

    with patch.object(FigureCanvasAgg, "print_figure", inspect):
        DashboardRenderer().render(DashboardKind.CURRENCY, data)


def test_relative_summary_names_leader_and_keeps_actual_dates(
    dashboard_data: DashboardData,
) -> None:
    text = _relative_text(dashboard_data.relative)
    assert "7D   Silver led by 6.1 percentage points  |  06 Dec to 14 Dec" in text
    assert "30D   Gold led by 0.3 percentage points  |  14 Nov to 14 Dec" in text
    weekly = dashboard_data.relative[1]
    assert _relative_text((replace(weekly, percentage_points=Decimal(0)),)) == (
        "7D   Equal returns  |  06 Dec to 14 Dec"
    )
    assert _relative_text((replace(weekly, percentage_points=None),)) == (
        "7D   Aligned comparison unavailable"
    )


def test_ratio_averages_only_show_eligible_windows(
    dashboard_data: DashboardData,
) -> None:
    short = (
        *_batch(1, gold="100", silver="20", fx="90"),
        *_batch(0, gold="100", silver="20", fx="90"),
    )
    latest = next(
        row for row in reversed(short) if row.instrument_id == GOLD_SILVER_RATIO
    )
    result = MarketHistory(short).analyze(
        Series.of(latest), end_date=END, as_of=_instant(END)
    )
    counts: list[int] = []

    def inspect(canvas: FigureCanvasAgg, buffer: BytesIO, **kwargs: object) -> None:
        counts.append(len(canvas.figure.axes[0].lines))

    with patch.object(FigureCanvasAgg, "print_figure", inspect):
        for data in (
            dashboard_data,
            DashboardData(END, {}, {GOLD_SILVER_RATIO: result}),
        ):
            DashboardRenderer().render(DashboardKind.RATIO, data)
    assert counts == [3, 1]


def test_return_labels_and_incompatible_type_filtering(
    dashboard_data: DashboardData,
) -> None:
    previous = _fx(3, "90", collected_ago=3)
    latest = _fx(0, "90", collected_ago=0)
    incompatible = replace(
        _fx(1, "110", collected_ago=1),
        observation_type=ObservationType.SCHEDULED_SPOT,
    )
    result = MarketHistory((previous, latest, incompatible)).analyze(
        Series.of(latest), end_date=END, as_of=_instant(END)
    )
    assert performance_label(result.changes[0]) == "0.0%\n11 Dec"
    assert performance_label(result.changes[1]) == "N/A"
    assert performance_label(dashboard_data.analytics[GOLD_USD].changes[0]).endswith(
        "\n1D"
    )
    weekly = dashboard_data.analytics[GOLD_USD].changes[1]
    assert weekly.percent is not None and weekly.percent < 0
    assert not weekly.exact_date
    assert weekly.comparison is not None
    assert performance_label(weekly).endswith(
        f"\n{weekly.comparison.observation_date:%d %b}"
    )


@pytest.mark.parametrize(("length", "month_available"), [(12, False), (42, True)])
def test_partial_windows_keep_eligible_returns_only(
    length: int, month_available: bool
) -> None:
    data = synthetic_dashboard_data(length=length)
    gold = data.analytics[GOLD_USD]
    assert 2 <= len(gold.observations) <= length
    assert gold.changes[1].available
    assert gold.changes[2].available is month_available
    assert not gold.changes[3].available
    assert DashboardRenderer().render(DashboardKind.COMMODITIES, data) is not None
