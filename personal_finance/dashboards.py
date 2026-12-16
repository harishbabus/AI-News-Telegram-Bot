"""Render point-in-time Personal Finance analytics as headless PNG dashboards."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, timedelta, timezone
from decimal import Decimal
from enum import StrEnum
from io import BytesIO
from itertools import pairwise
from math import nan
from typing import TYPE_CHECKING

from personal_finance.currency.formatter import format_inr_amount
from personal_finance.history.analytics import Change, RelativeChange, SeriesAnalytics
from personal_finance.history.models import MarketObservation, ObservationType
from personal_finance.history.observation_factory import (
    EUR_INR,
    GOLD_INR,
    GOLD_SILVER_RATIO,
    GOLD_USD,
    SILVER_INR,
    SILVER_USD,
    USD_INR,
)

if TYPE_CHECKING:
    from collections.abc import Iterable

    from matplotlib.axes import Axes
    from matplotlib.figure import Figure

DASHBOARD_WIDTH = 1080
DASHBOARD_HEIGHT = 1440
_DPI = 150
_PNG_LIMIT = 2_000_000
_IST = timezone(timedelta(hours=5, minutes=30))
_BACKGROUND = "#0b1423"
_PANEL = "#111f32"
_INK = "#f2f6fc"
_MUTED = "#bfccdc"
_GRID = "#37495e"
_GOLD = "#f4ce79"
_SILVER = "#b9cedf"
_MINT = "#79e2c3"
_LILAC = "#c1afff"

_LABELS = {
    GOLD_USD: "Gold USD / troy oz",
    GOLD_INR: "Gold INR / 10 g",
    SILVER_USD: "Silver USD / troy oz",
    SILVER_INR: "Silver INR / kg",
    GOLD_SILVER_RATIO: "Gold-Silver Ratio",
    USD_INR: "USD/INR",
    EUR_INR: "EUR/INR",
}
_COLORS = {
    GOLD_USD: _GOLD,
    GOLD_INR: _GOLD,
    SILVER_USD: _SILVER,
    SILVER_INR: _SILVER,
    GOLD_SILVER_RATIO: _GOLD,
    USD_INR: _MINT,
    EUR_INR: _LILAC,
}
_PERFORMANCE_LABELS = {
    GOLD_USD: "Gold",
    GOLD_INR: "Gold",
    SILVER_USD: "Silver",
    SILVER_INR: "Silver",
    USD_INR: "USD/INR",
    EUR_INR: "EUR/INR",
}


class DashboardKind(StrEnum):
    COMMODITIES = "commodities"
    RATIO = "gold-silver-ratio"
    CURRENCY = "currency"

    @property
    def heading(self) -> str:
        return _TITLES[self]

    @property
    def instruments(self) -> tuple[str, ...]:
        return _INSTRUMENTS[self]


_TITLES = {
    DashboardKind.COMMODITIES: "Commodities",
    DashboardKind.RATIO: "Gold-Silver Ratio",
    DashboardKind.CURRENCY: "Currency",
}
_INSTRUMENTS = {
    DashboardKind.COMMODITIES: (GOLD_USD, SILVER_USD, GOLD_INR, SILVER_INR),
    DashboardKind.RATIO: (GOLD_SILVER_RATIO,),
    DashboardKind.CURRENCY: (USD_INR, EUR_INR),
}


@dataclass(frozen=True, slots=True)
class DashboardData:
    report_date: date
    current: Mapping[str, MarketObservation]
    analytics: Mapping[str, SeriesAnalytics]
    relative: tuple[RelativeChange, ...] = ()
    synthetic: bool = False

    @property
    def chart_start(self) -> date:
        return self.report_date - timedelta(days=89)

    def recent_series(self, instrument: str) -> SeriesAnalytics | None:
        series = self.analytics.get(instrument)
        if (
            series is not None
            and series.observations
            and self.chart_start
            <= series.observations[-1].observation_date
            <= self.report_date
        ):
            return series
        return None

    def has_chart(self, kind: DashboardKind) -> bool:
        return any(
            sum(row.observation_date >= self.chart_start for row in result.observations)
            >= 2
            or any(change.available for change in result.changes)
            for instrument in kind.instruments
            if (result := self.recent_series(instrument)) is not None
        )


class DashboardRenderer:
    """Use one unmanaged Agg figure and a bounded-size upload per call."""

    def render(self, kind: DashboardKind, data: DashboardData) -> bytes | None:
        if not data.has_chart(kind):
            return None
        # Lazy imports keep backend initialization failures out of text delivery.
        from matplotlib import rc_context
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        from matplotlib.figure import Figure

        with rc_context(
            {
                "font.family": "DejaVu Sans",
                "text.parse_math": False,
                "text.usetex": False,
                "font.size": 11,
                "axes.formatter.useoffset": False,
            }
        ):
            figure = Figure(
                figsize=(DASHBOARD_WIDTH / _DPI, DASHBOARD_HEIGHT / _DPI),
                dpi=_DPI,
                facecolor=_BACKGROUND,
            )
            try:
                _draw(figure, kind, data)
                with BytesIO() as buffer:
                    FigureCanvasAgg(figure).print_figure(buffer, format="png")
                    if buffer.tell() > _PNG_LIMIT:
                        raise ValueError(
                            "Rendered dashboard exceeds the PNG upload budget."
                        )
                    return buffer.getvalue()
            finally:
                figure.clear()
                # Figure accepts detachment at runtime; the stub omits None.
                figure.set_canvas(None)  # type: ignore[arg-type]


def _draw(figure: Figure, kind: DashboardKind, data: DashboardData) -> None:
    figure.text(
        0.07, 0.978, kind.heading, fontsize=26, fontweight="bold", color=_INK, va="top"
    )
    label = "Synthetic sample" if data.synthetic else "Personal Finance"
    figure.text(
        0.07,
        0.916,
        f"{label}  |  {data.report_date:%d %b %Y}",
        color=_MUTED,
        fontsize=11,
    )
    figure.text(
        0.07, 0.889, "Current market data", color=_INK, fontsize=12, fontweight="bold"
    )
    for index, instrument in enumerate(kind.instruments):
        x = 0.07 + 0.47 * (index % 2)
        y = 0.852 - 0.077 * (index // 2)
        _current_card(figure, data, instrument, x, y)

    left, right, full_width, half_width = 0.105, 0.565, 0.835, 0.375
    if kind is DashboardKind.COMMODITIES:
        figure.text(
            0.37,
            0.889,
            "INR: converted international spot",
            color=_MUTED,
            fontsize=9,
        )
        for index, instrument in enumerate(kind.instruments):
            _trend(
                figure,
                data,
                instrument,
                left if index % 2 == 0 else right,
                0.560 - 0.163 * (index // 2),
                half_width,
                0.092,
            )
        _returns(
            figure,
            data,
            (GOLD_USD, SILVER_USD),
            0.228,
            0.101,
            "USD performance",
        )
        _returns(
            figure,
            data,
            (GOLD_INR, SILVER_INR),
            0.079,
            0.101,
            "INR performance",
        )
    elif kind is DashboardKind.RATIO:
        _trend(figure, data, GOLD_SILVER_RATIO, left, 0.492, full_width, 0.243)
        _returns(figure, data, kind.instruments, 0.244, 0.163, "Ratio performance")
        figure.text(
            0.07,
            0.16,
            "Gold versus silver  /  USD",
            color=_INK,
            fontsize=13,
            fontweight="bold",
        )
        figure.text(
            0.07,
            0.126,
            _relative_text(data.relative),
            color=_MUTED,
            fontsize=11,
            va="top",
        )
    else:
        available = [key for key in kind.instruments if data.recent_series(key)]
        if len(available) == 1:
            _trend(figure, data, available[0], left, 0.485, full_width, 0.242)
            missing = EUR_INR if available[0] == USD_INR else USD_INR
            _trend_unavailable(figure, missing, left, 0.419)
            returns_height = 0.260
        else:
            _trend(figure, data, USD_INR, left, 0.594, full_width, 0.139)
            _trend(figure, data, EUR_INR, left, 0.354, full_width, 0.139)
            returns_height = 0.176
        _returns(
            figure,
            data,
            kind.instruments,
            0.085,
            returns_height,
            "Currency performance",
        )

    sources = dict.fromkeys(
        source
        for instrument in kind.instruments
        for source in _sources(data, instrument)
    )
    if sources:
        figure.text(
            0.07, 0.031, f"Sources: {', '.join(sources)}", color=_MUTED, fontsize=8
        )
    figure.text(
        0.07,
        0.013,
        (
            "Returns use stored rates. Lines bridge Friday–Monday. "
            "Other missing dates remain gaps."
            if kind is DashboardKind.CURRENCY
            else "Stored endpoints drive returns. Missing dates remain gaps."
        ),
        color=_MUTED,
        fontsize=8,
    )


def _sources(data: DashboardData, instrument: str) -> tuple[str, ...]:
    values = []
    if (live := data.current.get(instrument)) is not None:
        values.append(live.source)
    if (stored := data.analytics.get(instrument)) is not None and stored.observations:
        values.append(stored.series.source)
    return tuple(values)


def _current_card(
    figure: Figure, data: DashboardData, instrument: str, x: float, y: float
) -> None:
    color = _COLORS[instrument]
    value = "Unavailable"
    detail = ""
    if (item := data.current.get(instrument)) is not None:
        value = _display_value(item)
        if instrument in (USD_INR, EUR_INR):
            detail = f"Effective {item.observation_date:%d %b %Y}  |  {item.source}"
        else:
            timestamp = (item.provider_timestamp or item.collected_at).astimezone(_IST)
            detail = f"{timestamp:%d %b %H:%M} IST"
    figure.text(x, y, _LABELS[instrument], color=_MUTED, fontsize=10)
    figure.text(x, y - 0.026, value, color=color, fontsize=19, fontweight="bold")
    figure.text(x, y - 0.043, detail, color=_MUTED, fontsize=9)
    series = data.analytics.get(instrument)
    if item is not None and series is not None and series.observations:
        latest = series.observations[-1]
        if latest.value != item.value:
            figure.text(
                x,
                y - 0.059,
                f"Latest stored: {_display_value(latest)}  |  "
                f"{latest.observation_date:%d %b %Y}",
                color=_MUTED,
                fontsize=9,
            )


def _display_value(item: MarketObservation) -> str:
    if item.currency == "INR":
        return format_inr_amount(item.value)
    prefix = "$" if item.currency == "USD" else ""
    return f"{prefix}{item.value:,.2f}"


def _axis(figure: Figure, bounds: tuple[float, float, float, float]) -> Axes:
    axis = figure.add_axes(bounds, facecolor=_PANEL)
    axis.set_axisbelow(True)
    axis.grid(axis="y", color=_GRID, linewidth=0.65)
    axis.tick_params(colors=_MUTED, labelsize=8, length=0, pad=4)
    for spine in axis.spines.values():
        spine.set_visible(False)
    return axis


def _trend(
    figure: Figure,
    data: DashboardData,
    instrument: str,
    x: float,
    y: float,
    width: float,
    height: float,
) -> None:
    from matplotlib.ticker import MaxNLocator, StrMethodFormatter

    color = _COLORS[instrument]
    series = data.recent_series(instrument)
    rows = (
        tuple(
            item
            for item in series.observations
            if data.chart_start <= item.observation_date <= data.report_date
        )
        if series is not None
        else ()
    )
    if not rows or series is None:
        _trend_unavailable(figure, instrument, x, y + height + 0.036)
        return

    axis = _axis(figure, (x, y, width, height))
    figure.text(
        x,
        y + height + 0.036,
        f"Stored {_LABELS[instrument]}",
        color=color,
        fontweight="bold",
        fontsize=10,
    )
    month = series.ranges[1]
    observed = "30D observed range unavailable"
    if (
        month.minimum is not None
        and month.maximum is not None
        and month.coverage.count >= 2
    ):
        observed = (
            f"30D observed  {month.minimum.value:,.2f} to {month.maximum.value:,.2f}"
        )
    coverage = (
        f"{rows[0].observation_date:%d %b} to {rows[-1].observation_date:%d %b}"
        f"  |  {len(rows)} obs."
    )
    figure.text(x, y + height + 0.019, observed, color=_MUTED, fontsize=8)
    figure.text(x, y + height + 0.005, coverage, color=_MUTED, fontsize=8)

    dates = [data.chart_start + timedelta(days=i) for i in range(90)]
    ordinals = [day.toordinal() for day in dates]
    values = {item.observation_date: float(item.value) for item in rows}
    xs, ys = (
        _fx_trend_points(rows)
        if series.series.observation_type is ObservationType.CURRENCY_REFERENCE
        else (ordinals, [values.get(day, nan) for day in dates])
    )
    axis.plot(
        xs,
        ys,
        color=color,
        marker=".",
        markersize=2.7,
        linewidth=1.5,
    )
    left_date = max(data.chart_start, rows[0].observation_date - timedelta(days=1))
    right_date = max(rows[-1].observation_date + timedelta(days=1), data.report_date)
    left, right = left_date.toordinal(), right_date.toordinal()
    ticks = list(dict.fromkeys(left + (right - left) * step // 3 for step in range(4)))
    axis.set_xticks(ticks, [f"{date.fromordinal(tick):%d %b}" for tick in ticks])
    axis.set_xlim(left, right)
    axis.yaxis.set_major_locator(MaxNLocator(nbins=3))
    axis.yaxis.set_major_formatter(
        StrMethodFormatter(
            "{x:,.2f}"
            if instrument in (USD_INR, EUR_INR, GOLD_SILVER_RATIO)
            else "{x:,.0f}"
        )
    )

    if instrument == GOLD_SILVER_RATIO:
        legend = []
        for averages, name, accent, style in (
            (series.averages_7d, "7D avg", _MINT, "--"),
            (series.averages_30d, "30D avg", _LILAC, "-."),
        ):
            plotted = tuple(
                point
                for point in averages
                if point.value is not None and point.coverage.end_date in values
            )
            mean = {
                point.coverage.end_date: float(point.value)
                for point in plotted
                if point.value is not None
            }
            if mean:
                axis.plot(
                    ordinals,
                    [mean.get(day, nan) for day in dates],
                    color=accent,
                    linestyle=style,
                    linewidth=1.5,
                    marker=".",
                    markersize=2,
                )
                is_partial = any(point.coverage.partial for point in plotted)
                legend.append(f"{name} (partial windows)" if is_partial else name)
        if legend:
            axis.legend(
                ["Ratio", *legend],
                fontsize=9,
                loc="upper left",
                facecolor=_PANEL,
                edgecolor=_GRID,
                labelcolor=_INK,
            )


def _trend_unavailable(figure: Figure, instrument: str, x: float, y: float) -> None:
    figure.text(
        x, y, f"{_LABELS[instrument]}: history unavailable", color=_MUTED, fontsize=10
    )


def _fx_trend_points(
    rows: tuple[MarketObservation, ...],
) -> tuple[list[int], list[float]]:
    """Use actual FX vertices and mark non-weekend gaps with line breaks."""
    first = rows[0]
    xs = [first.observation_date.toordinal()]
    ys = [float(first.value)]
    for previous, actual in pairwise(rows):
        start, end = previous.observation_date, actual.observation_date
        gap = (end - start).days
        weekend = start.weekday() == 4 and gap == 3
        if gap > 1 and not weekend:
            xs.append(start.toordinal() + 1)
            ys.append(nan)
        xs.append(end.toordinal())
        ys.append(float(actual.value))
    return xs, ys


def performance_label(change: Change | None) -> str:
    """Label actual fallback dates and distinguish exact one-day returns."""
    if change is None or change.percent is None or change.comparison is None:
        return "N/A"
    value = change.percent
    if not value:
        prefix = "0.0%"
    elif abs(value) < Decimal("0.005"):
        prefix = "-<0.01%" if value < 0 else "+<0.01%"
    elif abs(value) < Decimal("0.05"):
        prefix = f"{value:+.2f}%"
    else:
        prefix = f"{value:+.1f}%"
    if change.period == 1 and change.exact_date:
        return f"{prefix}\n1D"
    if not change.exact_date:
        return f"{prefix}\n{change.comparison.observation_date:%d %b}"
    return prefix


def _returns(
    figure: Figure,
    data: DashboardData,
    instruments: tuple[str, ...],
    y: float,
    height: float,
    title: str,
) -> None:
    from matplotlib.patches import Patch
    from matplotlib.ticker import MaxNLocator, StrMethodFormatter

    axis = _axis(figure, (0.105, y, 0.835, height))
    figure.text(
        0.105, y + height + 0.013, title, color=_INK, fontsize=10, fontweight="bold"
    )
    if len(instruments) > 1:
        legend = [
            Patch(facecolor=_COLORS[key], label=_PERFORMANCE_LABELS[key])
            for key in instruments
        ]
        axis.legend(
            handles=legend,
            loc="lower right",
            bbox_to_anchor=(1, 1.04),
            ncols=2,
            frameon=False,
            borderaxespad=0,
            labelcolor=_INK,
            fontsize=9,
            handlelength=1.2,
        )
    axis.axhline(0, color=_MUTED, linewidth=0.8)
    axis.set_xticks(range(4), ["Previous", "7D", "30D", "90D"])
    axis.set_xlim(-0.55, 3.55)
    axis.yaxis.set_major_locator(MaxNLocator(nbins=3))
    axis.yaxis.set_major_formatter(StrMethodFormatter("{x:g}%"))
    extents = [0.0]
    for column, instrument in enumerate(instruments):
        series = data.recent_series(instrument)
        offset = (column - (len(instruments) - 1) / 2) * 0.39
        color = _COLORS[instrument]
        for index in range(4):
            change = series.changes[index] if series is not None else None
            x = index + offset
            label = performance_label(change)
            if change is None or change.percent is None:
                axis.annotate(
                    label,
                    (x, 0),
                    xytext=(0, 4),
                    textcoords="offset points",
                    ha="center",
                    fontsize=8,
                    color=_MUTED,
                )
                continue
            value = float(change.percent)
            extents.append(value)
            if value:
                axis.bar(
                    x,
                    value,
                    width=0.28,
                    color=color,
                    edgecolor=_PANEL if value < 0 else color,
                    hatch="//" if value < 0 else "",
                )
            else:
                axis.plot(x, 0, marker="o", color=color, markersize=4)
            axis.annotate(
                label,
                (x, value),
                xytext=(0, 3 if value >= 0 else -3),
                textcoords="offset points",
                ha="center",
                va="bottom" if value >= 0 else "top",
                fontsize=8,
                color=color,
            )
    span = max(max(extents) - min(extents), 2)
    axis.set_ylim(min(extents) - 0.32 * span, max(extents) + 0.36 * span)


def _relative_text(comparisons: Iterable[RelativeChange]) -> str:
    lines = []
    for comparison in comparisons:
        points = comparison.percentage_points
        endpoint = comparison.left.comparison
        latest = comparison.left.latest
        period = comparison.left.period
        if period not in (7, 30, 90):
            continue
        if points is None or endpoint is None or latest is None:
            lines.append(f"{period}D   Aligned comparison unavailable")
            continue
        leader = "Gold" if points > 0 else "Silver"
        margin = abs(points)
        magnitude = f"{margin:.1f}" if margin >= Decimal("0.05") else "<0.1"
        outcome = (
            f"{leader} led by {magnitude} percentage points"
            if points
            else "Equal returns"
        )
        lines.append(
            f"{period}D   {outcome}  |  "
            f"{endpoint.observation_date:%d %b} to {latest.observation_date:%d %b}"
        )
    return "\n".join(lines) or "Aligned comparison unavailable"
