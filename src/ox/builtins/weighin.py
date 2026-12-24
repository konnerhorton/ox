"""Weigh-in statistics and plot report for ox.

Tracks body weight over time, with support for multiple scales.

Usage:
    weighin
    weighin -o plot
    weighin -o stats
    weighin -u kg
    weighin -o plot -w 14
    weighin -o stats -s 3m
    weighin -o stats --latest 3m

Example .ox lines:
    2025-01-10 W 185lb
    2025-01-10 W 83.9kg T07:30 "morning"
    2025-01-11 W 185.2lb "home scale"
"""

from collections import defaultdict
from datetime import date as _date, timedelta as _timedelta

from ox import plot
from ox.plugins import PlotResult, PluginContext, TableResult
from ox.sql_utils import (
    LATEST_PARAM,
    SINCE_PARAM,
    UNTIL_PARAM,
    Window,
    latest_words,
    old_data_warning,
    time_window,
)
from ox.units import Q_


def _rolling_avg(data, window_days):
    """Compute rolling average for each data point.

    For each point at date D, averages all measurements in the window
    [D - (window_days - 1), D]. Only actual measurements are included;
    days with no measurement are ignored.

    Args:
        data: List of (date_str, weight, scale) sorted by date
        window_days: Number of calendar days in the trailing window

    Returns:
        List of (date_str, avg_weight) aligned with input data
    """
    result = []
    for date_str, _weight, _scale in data:
        d = _date.fromisoformat(date_str)
        cutoff = d - _timedelta(days=window_days - 1)
        window_weights = [
            w for ds, w, _ in data if cutoff <= _date.fromisoformat(ds) <= d
        ]
        result.append((date_str, sum(window_weights) / len(window_weights)))
    return result


def _windowed_rolling_avg(data, window_days, span: Window):
    """`_rolling_avg` over all of `data`, keeping the points `span` contains.

    So the first point in the window still averages the weigh-ins before it.
    """
    return [p for p in _rolling_avg(data, window_days) if span.contains(p[0])]


def _linear_trend(pairs):
    """Least-squares slope in units per day.

    Args:
        pairs: List of (date_str, weight) sorted by date

    Returns:
        Slope in units/day, or None if fewer than 2 points or zero x-variance
    """
    if len(pairs) < 2:
        return None
    dates = [_date.fromisoformat(d) for d, _ in pairs]
    weights = [w for _, w in pairs]
    x = [(d - dates[0]).days for d in dates]
    n = len(x)
    mean_x = sum(x) / n
    mean_y = sum(weights) / n
    num = sum((xi - mean_x) * (yi - mean_y) for xi, yi in zip(x, weights))
    den = sum((xi - mean_x) ** 2 for xi in x)
    if den == 0:
        return None
    return num / den


def _brief(shown, unit, old_latest) -> tuple[str, ...]:
    """The latest weight and the trend per week, for the TUI's small panel.

    The trend covers only the scale of the latest weigh-in: scales read
    differently, so one across several can come just from switching.

    Args:
        shown: The window's (date_str, weight, scale), sorted; not empty
        unit: The weights' unit
        old_latest: The `--latest` value when its data is old, else None
    """
    last_date, weight, scale = shown[-1]
    if old_latest is not None:
        none_in = f"none in last {latest_words(old_latest)}"
        return f"{weight:.1f} {unit} on {last_date}", none_in
    latest = f"{weight:.1f} {unit} latest"
    trend = _linear_trend([(d, w) for d, w, s in shown if s == scale])
    if trend is None:
        return (latest,)
    per_week = round(trend * 7, 1) + 0.0  # + 0.0 turns -0.0 into 0.0
    return latest, f"{per_week:+.1f} {unit} per week"


def _newest_weigh_in(db, today: _date) -> _date | None:
    """The date of the newest weigh-in on or before `today`."""
    row = db.execute(
        "SELECT MAX(date) FROM weigh_ins WHERE date <= ?", (today.isoformat(),)
    ).fetchone()
    return _date.fromisoformat(row[0]) if row[0] else None


def weigh_in_report(
    ctx: PluginContext,
    unit="lb",
    output="table",
    window=0,
    since=None,
    until=None,
    latest=None,
    today=None,
):
    """Weigh-in statistics over time.

    `since` and `until`, or `latest`, limit the output to a window (see
    `ox.sql_utils.time_window`): the table, the plot's points and the stats
    cover only the weigh-ins in it, while the plot's rolling average still
    uses the weigh-ins before the start. `latest` counts back from the newest
    weigh-in, whatever the sessions. `today` is for tests.
    """
    today = today or _date.today()
    newest = _newest_weigh_in(ctx.db, today)
    span = time_window(since, until, today, latest=latest, newest=newest)
    old = old_data_warning(latest, newest, today, "weigh-ins")
    warnings = (old,) if old else ()
    if output not in ("table", "plot", "stats"):
        raise ValueError("output must be 'table', 'plot', or 'stats'")

    rows = ctx.db.execute(
        """
        SELECT date, weight_magnitude, weight_unit, scale
        FROM weigh_ins
        ORDER BY date, time_of_day
        """
    ).fetchall()

    data = []
    for date_str, mag, raw_unit, scale in rows:
        converted = round(float(Q_(mag, raw_unit).to(unit).magnitude), 2)
        data.append((date_str, converted, scale))
    shown = [r for r in data if span.contains(r[0])]

    if not shown:
        if output == "plot":
            return PlotResult(["No weigh-in data found."])
        if output == "stats":
            return TableResult(
                [
                    "scale",
                    "count",
                    f"current ({unit})",
                    f"min ({unit})",
                    f"max ({unit})",
                    f"avg ({unit})",
                    f"trend ({unit}/wk)",
                ],
                [],
            )
        return TableResult(["date", f"weight ({unit})", "scale"], [])

    brief = _brief(shown, unit, latest if old else None)
    if output == "table":
        return TableResult(
            ["date", f"weight ({unit})", "scale"],
            [(d, w, s or "") for d, w, s in shown],
            warnings=warnings,
            brief=brief,
        )

    if output == "plot":
        if len(shown) < 2:
            return PlotResult(["Not enough data to plot."], brief=brief)
        scales = list(dict.fromkeys(s for _, _, s in shown))
        series: list[plot.Series] = []
        for s in scales:
            scale_data = [(d, w) for d, w, sc in shown if sc == s]
            series.append(
                plot.Series(
                    label=s if s is not None else "(no scale)",
                    dates=[d for d, _ in scale_data],
                    values=[w for _, w in scale_data],
                    style="scatter",
                )
            )
        if window > 0:
            avg_data = _windowed_rolling_avg(data, window, span)
            series.append(
                plot.Series(
                    label=f"{window}-day rolling avg",
                    dates=[d for d, _ in avg_data],
                    values=[v for _, v in avg_data],
                    style="line",
                )
            )
        lines = plot.multi_series(series, y_label=f"weight ({unit})")
        return PlotResult(lines, brief=brief)

    # stats
    by_scale = defaultdict(list)
    for date_str, weight, scale in shown:
        by_scale[scale].append((date_str, weight))

    all_pairs = [(d, w) for d, w, _ in shown]

    def make_row(label, pairs):
        weights = [w for _, w in pairs]
        n = len(weights)
        trend = _linear_trend(pairs)
        return (
            label,
            n,
            weights[-1],
            round(min(weights), 2),
            round(max(weights), 2),
            round(sum(weights) / n, 2),
            round(trend * 7, 3) if trend is not None else None,
        )

    stats_rows = []
    for scale in sorted(by_scale.keys(), key=lambda s: s or ""):
        label = scale if scale is not None else "(no scale)"
        stats_rows.append(make_row(label, by_scale[scale]))
    if len(by_scale) > 1:
        stats_rows.append(make_row("(all)", all_pairs))

    columns = [
        "scale",
        "count",
        f"current ({unit})",
        f"min ({unit})",
        f"max ({unit})",
        f"avg ({unit})",
        f"trend ({unit}/wk)",
    ]
    return TableResult(columns, stats_rows, warnings=warnings, brief=brief)


def register():
    return [
        {
            "name": "weighin",
            "fn": weigh_in_report,
            "description": "Weigh-in statistics over time",
            "params": [
                {
                    "name": "unit",
                    "type": str,
                    "default": "lb",
                    "required": False,
                    "short": "u",
                },
                {
                    "name": "output",
                    "type": str,
                    "default": "table",
                    "required": False,
                    "short": "o",
                },
                {
                    "name": "window",
                    "type": int,
                    "default": 0,
                    "required": False,
                    "short": "w",
                },
                SINCE_PARAM,
                UNTIL_PARAM,
                LATEST_PARAM,
            ],
        }
    ]
