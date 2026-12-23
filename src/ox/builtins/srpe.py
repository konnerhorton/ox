"""Session Rate of Perceived Exertion (sRPE) plugin for ox.

Computes training load in arbitrary units (AU) from sRPE entries.
AU = rating × duration_minutes.

sRPE is a first-class session field, written as `srpe: <rating> <duration>`
inside a session block and stored on the sessions table.

Usage:
    srpe
    srpe -b monthly
    srpe -o plot
    srpe -o acwr
    srpe -o monotony
    srpe -o strain
    srpe -o load
    srpe -o load --since 2026-09-01
    srpe -o acwr -s 4w
    srpe --since 2025-01-01 --until 2025-12-31
    srpe -o plot --latest 6m
"""

import dataclasses
import math
import statistics
from collections import defaultdict
from datetime import date as _date, timedelta as _timedelta

from ox import plot
from ox.builtins._entries import session_window
from ox.plugins import PlotResult, PluginContext, TableResult
from ox.sql_utils import LATEST_PARAM, SINCE_PARAM, UNTIL_PARAM, Window


def _extract_srpe_data(ctx: PluginContext) -> list[tuple[str, float, float, float]]:
    """Extract the sRPE entries of completed sessions from the database.

    Planned sessions (`completed: false`) are left out: their rating is a
    guess, not load.

    Returns list of (date, rating, duration_minutes, AU).
    """
    rows = ctx.db.execute(
        """
        SELECT date, srpe_rating, srpe_duration_seconds
        FROM sessions
        WHERE srpe_rating IS NOT NULL AND srpe_duration_seconds IS NOT NULL
          AND completed = 1
        ORDER BY date
        """
    ).fetchall()

    results = []
    for date_str, rating, duration_seconds in rows:
        duration_min = duration_seconds / 60
        results.append((date_str, float(rating), duration_min, rating * duration_min))
    return results


def _planned_warning(ctx: PluginContext) -> tuple[str, ...]:
    """A warning naming the planned sessions that carry an `srpe:` line.

    Covers the whole log, whatever the window; earliest first, the first three
    dates and then `…`. Empty when there are none.
    """
    dates = [
        r[0]
        for r in ctx.db.execute(
            """
            SELECT date FROM sessions
            WHERE srpe_rating IS NOT NULL AND completed = 0
            ORDER BY date
            """
        ).fetchall()
    ]
    if not dates:
        return ()
    shown = ", ".join(dates[:3]) + (", …" if len(dates) > 3 else "")
    if len(dates) == 1:
        return (f"1 planned session has an srpe: line and isn't counted: {shown}",)
    return (
        f"{len(dates)} planned sessions have an srpe: line and aren't counted: {shown}",
    )


def _daily_au(data: list[tuple[str, float, float, float]]) -> dict[_date, float]:
    """Aggregate sRPE data into total AU per calendar day."""
    daily: dict[_date, float] = defaultdict(float)
    for date_str, _rating, _dur, au in data:
        daily[_date.fromisoformat(date_str)] += au
    return dict(daily)


def _week_start(d: _date) -> _date:
    """The Sunday on or before *d*: srpe's weeks run Sunday to Saturday."""
    return d - _timedelta(days=(d.weekday() + 1) % 7)


def _weekly_daily_buckets(
    daily: dict[_date, float],
) -> dict[_date, list[float]]:
    """Bucket daily AU into weeks (Sun-Sat), filling missing days with 0.

    Returns {sunday_date: [au_per_day, ...]} spanning first to last observed day.
    """
    if not daily:
        return {}
    all_dates = sorted(daily.keys())
    first, last = all_dates[0], all_dates[-1]
    weeks: dict[_date, list[float]] = defaultdict(list)
    d = first
    while d <= last:
        weeks[_week_start(d)].append(daily.get(d, 0.0))
        d += _timedelta(days=1)
    return weeks


def _acwr_report(
    data: list[tuple[str, float, float, float]],
    acute_days: int = 7,
    chronic_days: int = 28,
) -> TableResult:
    """Acute:Chronic Workload Ratio rolling report.

    For each day that has sRPE data, compute:
    - acute  = sum of AU in the last *acute_days* days
    - chronic = average weekly AU over the last *chronic_days* days
    - ACWR   = acute / chronic
    """
    daily = _daily_au(data)
    if not daily:
        return TableResult(["date", "acute_AU", "chronic_AU", "ACWR", "zone"], [])

    all_dates = sorted(daily.keys())
    first, last = all_dates[0], all_dates[-1]

    # Build a complete date range so rest days count as 0
    date_range = []
    d = first
    while d <= last:
        date_range.append(d)
        d += _timedelta(days=1)

    full_daily = {d: daily.get(d, 0.0) for d in date_range}
    dates_list = sorted(full_daily.keys())

    rows = []
    for i, d in enumerate(dates_list):
        # Only report rows for dates that actually have training data
        if d not in daily:
            continue

        acute_start = d - _timedelta(days=acute_days - 1)
        acute = sum(full_daily[dd] for dd in dates_list if acute_start <= dd <= d)

        chronic_start = d - _timedelta(days=chronic_days - 1)
        chronic_days_list = [
            full_daily[dd] for dd in dates_list if chronic_start <= dd <= d
        ]
        # Chronic = rolling average expressed as weekly rate
        if chronic_days_list:
            chronic_total = sum(chronic_days_list)
            chronic_weeks = len(chronic_days_list) / 7.0
            chronic = chronic_total / chronic_weeks if chronic_weeks > 0 else 0.0
        else:
            chronic = 0.0

        acwr = round(acute / chronic, 2) if chronic > 0 else None
        zone = _acwr_zone(acwr)

        rows.append(
            (
                d.isoformat(),
                round(acute, 1),
                round(chronic, 1),
                acwr,
                zone,
            )
        )

    return TableResult(["date", "acute_AU", "chronic_AU", "ACWR", "zone"], rows)


def _acwr_zone(acwr: float | None) -> str:
    """Classify ACWR into a training zone."""
    if acwr is None:
        return "N/A"
    if acwr < 0.8:
        return "undertraining"
    if acwr <= 1.3:
        return "sweet spot"
    if acwr <= 1.5:
        return "caution"
    return "danger"


def _monotony_report(
    data: list[tuple[str, float, float, float]],
) -> TableResult:
    """Weekly training monotony report.

    Monotony = mean daily TL / SD of daily TL (over a 7-day window).
    High monotony (>2.0) with high load predicts overtraining.
    """
    weeks = _weekly_daily_buckets(_daily_au(data))
    if not weeks:
        return TableResult(
            ["week", "weekly_AU", "mean_daily_AU", "sd_daily_AU", "monotony"],
            [],
        )

    rows = []
    for sunday in sorted(weeks.keys()):
        vals = weeks[sunday]
        weekly_au = sum(vals)
        mean = weekly_au / len(vals)
        if len(vals) > 1:
            sd = math.sqrt(sum((v - mean) ** 2 for v in vals) / len(vals))
        else:
            sd = 0.0
        monotony = round(mean / sd, 2) if sd > 0 else None

        rows.append(
            (
                sunday.isoformat(),
                round(weekly_au, 1),
                round(mean, 1),
                round(sd, 1),
                monotony,
            )
        )

    return TableResult(
        ["week", "weekly_AU", "mean_daily_AU", "sd_daily_AU", "monotony"],
        rows,
    )


def _strain_report(
    data: list[tuple[str, float, float, float]],
) -> TableResult:
    """Weekly training strain report.

    Strain = weekly TL × monotony.
    High strain combined with high monotony predicts illness/overtraining.
    """
    weeks = _weekly_daily_buckets(_daily_au(data))
    if not weeks:
        return TableResult(
            ["week", "weekly_AU", "monotony", "strain", "risk"],
            [],
        )

    rows = []
    for sunday in sorted(weeks.keys()):
        vals = weeks[sunday]
        weekly_au = sum(vals)
        mean = weekly_au / len(vals)
        if len(vals) > 1:
            sd = math.sqrt(sum((v - mean) ** 2 for v in vals) / len(vals))
        else:
            sd = 0.0
        monotony = mean / sd if sd > 0 else None
        strain = round(weekly_au * monotony, 1) if monotony is not None else None
        risk = _strain_risk(monotony, strain)

        rows.append(
            (
                sunday.isoformat(),
                round(weekly_au, 1),
                round(monotony, 2) if monotony is not None else None,
                strain,
                risk,
            )
        )

    return TableResult(
        ["week", "weekly_AU", "monotony", "strain", "risk"],
        rows,
    )


_DAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
_LOAD_COLUMNS = ["measure", "AU", "note"]
_TOO_EARLY_SHARE = 0.25


def _weeks(n: int) -> str:
    return f"{n} week" if n == 1 else f"{n} weeks"


def _au_range(totals: list[float]) -> str:
    return f"{round(min(totals))}–{round(max(totals))}"


def _load_report(
    data: list[tuple[str, float, float, float]],
    as_of: _date,
    since: _date | None,
) -> TableResult:
    """Where training load stands on *as_of*: the last 7 days and the current
    week, against the full weeks since *since*.

    Weeks run Sunday to Saturday. Full weeks are those wholly between the
    start (*since*, or the first session) and the day before the current
    week's Sunday; an empty one counts as 0. The projection divides the week
    so far by the share of a full week's AU usually done by the same day
    (pooled over the full weeks), and is left blank under 25%. The 8-week
    average uses the last 8 full weeks; the median week uses all of them. The
    brief is the last 7 days and the 8-week average.
    """
    daily = {d: au for d, au in _daily_au(data).items() if d <= as_of}
    if not daily:
        return TableResult(_LOAD_COLUMNS, [])

    def au_between(first: _date, last: _date) -> float:
        return sum(au for d, au in daily.items() if first <= d <= last)

    day = _DAY_NAMES[as_of.weekday()]
    w0 = _week_start(as_of)
    k = (as_of - w0).days + 1
    week_ago = as_of - _timedelta(days=6)
    last_7 = round(au_between(week_ago, as_of))
    brief = (f"{last_7} last 7 days",)
    so_far = au_between(w0, as_of)
    rows = [
        (
            "last 7 days",
            last_7,
            f"from {week_ago.isoformat()}",
        ),
        (
            "this week so far",
            round(so_far),
            "Sun, day 1 of 7" if k == 1 else f"Sun–{day}, day {k} of 7",
        ),
    ]

    start = since or min(daily)
    first_sunday = start + _timedelta(days=(6 - start.weekday()) % 7)
    sundays = []
    w = first_sunday
    while w + _timedelta(days=6) < w0:
        sundays.append(w)
        w += _timedelta(days=7)
    if not sundays:
        note = f"none since {start.isoformat()}"
        rows += [
            ("this week, projected", None, note),
            ("8-week average", None, note),
            ("median week", None, note),
        ]
        return TableResult(_LOAD_COLUMNS, rows, brief=brief)

    totals = [au_between(w, w + _timedelta(days=6)) for w in sundays]
    done = sum(au_between(w, w + _timedelta(days=k - 1)) for w in sundays)
    if sum(totals) == 0:
        rows.append(("this week, projected", None, "nothing to compare"))
    else:
        share = done / sum(totals)
        by_day = f"{round(share * 100)}% by {day}"
        if share < _TOO_EARLY_SHARE:
            rows.append(("this week, projected", None, f"too early: {by_day}"))
        else:
            projected = round(so_far / share)
            rows.append(("this week, projected", projected, f"{by_day}, usually"))

    recent = totals[-8:]
    recent_note = f"range {_au_range(recent)}"
    if len(recent) < 8:
        recent_note = f"{_weeks(len(recent))}, {_au_range(recent)}"
    average = round(statistics.mean(recent))
    rows.append(("8-week average", average, recent_note))
    rows.append(
        (
            "median week",
            round(statistics.median(totals)),
            f"{_weeks(len(totals))}, {_au_range(totals)}",
        )
    )
    brief += (f"{average} 8-week average",)
    return TableResult(_LOAD_COLUMNS, rows, brief=brief)


def _strain_risk(monotony: float | None, strain: float | None) -> str:
    """Classify weekly strain risk level."""
    if monotony is None or strain is None:
        return "N/A"
    if monotony > 2.0 and strain > 6000:
        return "HIGH"
    if monotony > 2.0 or strain > 4000:
        return "moderate"
    return "low"


def srpe_report(
    ctx: PluginContext,
    bin: str = "weekly",
    output: str = "table",
    since: str | None = None,
    until: str | None = None,
    latest: str | None = None,
    *,
    today: _date | None = None,
):
    """Training load from session RPE over time.

    The window limits what's shown: `acwr` is computed over every session and
    then filtered, so its rolling values still use the days before the start;
    the other outputs group only the sessions in the window, so their edge
    bins may be partial.

    Args:
        ctx: Plugin context with db and log
        bin: Time bin size ("daily", "weekly", "monthly")
        output: Output format ("table", "plot", "acwr", "monotony", "strain",
            "load")
        since: Start of the window (see `ox.sql_utils.time_window`); for
            `load`, the start of the full weeks it compares against
        until: End of the window; for `load`, the as-of date
        latest: The window's length, ending at the newest completed session
        today: The date relative windows count back from, and `load`'s
            default as-of date (default `date.today()`; tests pass it)

    Only completed sessions count. Every table carries a warning when the log
    has planned sessions with an `srpe:` line.
    """
    span, old = session_window(ctx.db, since, until, latest, today)
    result = _srpe_result(ctx, bin, output, span, today or _date.today())
    if isinstance(result, TableResult):
        warnings = (*old, *_planned_warning(ctx))
        result = dataclasses.replace(result, warnings=warnings)
    return result


def _srpe_result(
    ctx: PluginContext,
    bin: str,
    output: str,
    span: Window,
    today: _date,
):
    _valid_outputs = ("table", "plot", "acwr", "monotony", "strain", "load")
    if output not in _valid_outputs:
        raise ValueError(f"output must be one of: {', '.join(_valid_outputs)}")

    data = _extract_srpe_data(ctx)
    if output == "load":
        return _load_report(data, span.end or today, span.start)
    if output == "acwr":
        report = _acwr_report(data)
        rows = [r for r in report.rows if span.contains(r[0])]
        return TableResult(report.columns, rows)
    data = [r for r in data if span.contains(r[0])]
    if not data:
        if output == "plot":
            return PlotResult(["No sRPE data found."])
        if output == "monotony":
            return _monotony_report([])
        if output == "strain":
            return _strain_report([])
        return TableResult(["period", "sessions", "total_AU", "avg_AU", "max_AU"], [])

    # Dispatch to specialized reports
    if output == "monotony":
        return _monotony_report(data)
    if output == "strain":
        return _strain_report(data)

    # Group by time bin
    grouped = defaultdict(list)
    for date_str, rating, duration_min, au in data:
        # Compute the bin key using the same SQL logic, but in Python
        period = _compute_period(date_str, bin)
        grouped[period].append((rating, duration_min, au))

    periods = sorted(grouped.keys())

    if output == "plot":
        labels = [p for p in periods]
        values = [sum(e[2] for e in grouped[p]) for p in periods]
        return PlotResult(plot.bar(labels, values, y_label=f"total AU ({bin})"))

    # table output
    rows = []
    for period in periods:
        entries = grouped[period]
        count = len(entries)
        total_au = round(sum(e[2] for e in entries), 1)
        avg_au = round(total_au / count, 1)
        max_au = round(max(e[2] for e in entries), 1)
        rows.append((period, count, total_au, avg_au, max_au))

    return TableResult(
        ["period", "sessions", "total_AU", "avg_AU", "max_AU"],
        rows,
    )


def _compute_period(date_str: str, bin: str) -> str:
    """Compute the period string for a date given a bin size."""
    d = _date.fromisoformat(date_str)
    if bin == "daily":
        return d.isoformat()
    elif bin == "weekly":
        return _week_start(d).isoformat()
    elif bin == "weekly-num":
        # %U: Sunday-based week numbers
        return d.strftime("%Y-W%U")
    elif bin == "monthly":
        return d.strftime("%Y-%m")
    else:
        raise ValueError(f"Unknown bin: {bin}")


def register():
    return [
        {
            "name": "srpe",
            "fn": srpe_report,
            "description": "Training load from session RPE (AU = rating × duration)",
            "params": [
                {
                    "name": "bin",
                    "type": str,
                    "default": "weekly",
                    "required": False,
                    "short": "b",
                },
                {
                    "name": "output",
                    "type": str,
                    "default": "table",
                    "required": False,
                    "short": "o",
                },
                SINCE_PARAM,
                UNTIL_PARAM,
                LATEST_PARAM,
            ],
        }
    ]
