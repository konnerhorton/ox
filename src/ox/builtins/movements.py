"""How often each movement or group is trained, short-term against long-term.

One row per movement (or per configured group): the training days in a short
and a long window, the last date it was trained, the days since, and its usual
gap, the median gap between its training days over the whole log. Rows sort by
days since ÷ usual gap, so something trained often before and rarely lately
comes first. It counts every completed session, including single-line entries
and entries with no sets, and counts a day once however many sessions hold it.

`-o overdue` lists what has lapsed instead. Something is overdue when it was
trained in two Sunday–Saturday weeks in a row within the last 3 months, and not
in the last 2 weeks. A configured group counts as one: training any member keeps
it current, so swapping a movement for a variation doesn't make it overdue. Each
group has one row, and so does each movement in no group; overdue rows come
first, longest since first.

Usage:
    movements
    movements -m squat-pistol,pullup-ring --short 2w
    movements -m 'tag:skill,swim*'
    movements --by group
    movements --sort last -n 8
    movements -o overdue

Config (an entry is a movement name, a pattern with `*`, `?` or `[`, or
`tag:<tag>` for the `@movement` definitions holding that tag):
    @plugin "movements" "{
      'watch': ['tag:skill', 'swim*'],
      'groups': {'grip': ['tag:grip', 'wrist-sledge*']},
    }"
"""

import statistics
from datetime import date, timedelta
from typing import NamedTuple

from ox.builtins._entries import definitions, match_entries
from ox.plugins import PluginContext, TableResult
from ox.sql_utils import Window, time_window, week_start

SORTS = ("ratio", "last", "name", "short", "long")
BYS = ("movement", "group")
OUTPUTS = ("table", "overdue")
CONFIG_KEYS = ("watch", "groups")

# What the table's flags default to; `-o overdue` takes no other value
DEFAULTS = {"short": "4w", "long": "6m", "by": "movement", "sort": "ratio"}

RECENT = "3m"
"""Overdue looks for training in consecutive weeks within this window..."""
LAPSED = "2w"
"""...and for none in this one."""


def _window(value: str, flag: str, today: date) -> Window:
    """`time_window(since=value)`, its errors naming `flag` instead of `--since`."""
    try:
        return time_window(since=value, today=today)
    except ValueError as e:
        msg = str(e)
        if msg.startswith("--since"):
            msg = flag + msg[len("--since") :]
        raise ValueError(msg) from None


def _training_dates(db, today: date) -> dict[str, list[date]]:
    """Each movement's distinct completed training dates up to `today`, sorted."""
    rows = db.execute(
        "SELECT DISTINCT m.name, s.date FROM sessions s "
        "JOIN movements m ON m.session_id = s.id "
        "WHERE s.completed = 1 AND s.date <= ? ORDER BY s.date",
        (today.isoformat(),),
    ).fetchall()
    dates: dict[str, list[date]] = {}
    for name, d in rows:
        dates.setdefault(name, []).append(date.fromisoformat(d))
    return dates


def _usual_gap(dates: list[date]) -> float | None:
    """Median days between consecutive dates; None with fewer than 3 dates."""
    if len(dates) < 3:
        return None
    return statistics.median((b - a).days for a, b in zip(dates, dates[1:]))


def _fmt_gap(gap: float | None) -> str:
    """A gap as a whole number when whole, else with one decimal; blank for None."""
    if gap is None:
        return ""
    return str(int(gap)) if gap == int(gap) else f"{gap:.1f}"


def _stats(dates: list[date], short_w: Window, long_w: Window, today: date) -> dict:
    """The raw values behind one row, from its sorted training dates."""
    last = dates[-1] if dates else None
    return {
        "short": sum(short_w.contains(d) for d in dates),
        "long": sum(long_w.contains(d) for d in dates),
        "last": last,
        "since": (today - last).days if last else None,
        "gap": _usual_gap(dates),
    }


class _Lapse(NamedTuple):
    """A group, or a movement in no group, as `-o overdue` lists it."""

    name: str
    overdue: bool
    since: int
    last: date
    days: int  # training days in the last 3 months


def _lapse(name: str, dates: list[date], today: date) -> _Lapse:
    """One row of `-o overdue`, from its sorted training dates (at least one)."""
    recent_w = time_window(RECENT, today=today)
    recent = [d for d in dates if recent_w.contains(d)]
    weeks = {week_start(d) for d in recent}
    consecutive = any(w + timedelta(weeks=1) in weeks for w in weeks)
    lapsed = not time_window(LAPSED, today=today).contains(dates[-1])
    since = (today - dates[-1]).days
    return _Lapse(name, consecutive and lapsed, since, dates[-1], len(recent))


def _lapses(
    picked: list[str],
    groups: dict[str, set[str]],
    trained: dict[str, list[date]],
    today: date,
) -> list[_Lapse]:
    """The picked movements by group: overdue first, longest since first, then
    the rest, most recently trained first.

    A picked movement shows as each group it's in, with all the group's training
    days, or alone if it's in none. What was never trained is left out.

    Args:
        picked: Movement names
        groups: Each group's member movements
        trained: Each movement's training dates
        today: The date to count to
    """
    grouped = set().union(*groups.values())
    units = [(g, ms) for g, ms in groups.items() if not ms.isdisjoint(picked)]
    units += [(name, {name}) for name in picked if name not in grouped]
    rows = []
    for name, movements in units:
        dates = sorted({d for m in movements for d in trained.get(m, [])})
        if dates:
            rows.append(_lapse(name, dates, today))
    rows.sort(key=lambda r: (not r.overdue, -r.since if r.overdue else r.since, r.name))
    return rows


def _brief(lapses: list[_Lapse]) -> tuple[str, ...]:
    """What's overdue, for the TUI's small panel; empty with nothing trained."""
    if not lapses:
        return ()
    if not any(r.days for r in lapses):
        return ("nothing trained in 3 months",)
    lines = [f"{r.name} {r.since} days" for r in lapses if r.overdue]
    if not lines:
        return ("nothing overdue",)
    if len(lines) > 2:
        lines[1] += f", +{len(lines) - 2} more"
    return tuple(lines[:2])


def _sort_key(sort: str):
    """The key for `sort` over `(name, stats)` pairs; ties break by name."""
    if sort == "ratio":

        def key(item):
            name, s = item
            if s["gap"]:
                return (0, -s["since"] / s["gap"], "", name)
            if s["last"]:
                return (1, 0, s["last"].isoformat(), name)
            return (2, 0, "", name)

    elif sort == "last":

        def key(item):
            name, s = item
            return (s["last"] is None, s["last"] or date.min, name)

    elif sort == "name":

        def key(item):
            return item[0]

    else:

        def key(item):
            return (-item[1][sort], item[0])

    return key


def _read_config(
    raw: object,
) -> tuple[list[str] | None, dict[str, list[str]], list[str]]:
    """The `watch` list (None if unset), the groups, and warnings about the config."""
    warnings: list[str] = []
    if raw is None:
        return None, {}, warnings
    if not isinstance(raw, dict):
        return None, {}, ["movements config must be a dict; ignored"]
    for key in raw:
        if key not in CONFIG_KEYS:
            warnings.append(f"movements config: unknown key {key!r}")

    def strings(v):
        return isinstance(v, list) and all(isinstance(x, str) for x in v)

    watch = raw.get("watch")
    if watch is not None and not strings(watch):
        warnings.append("movements config: 'watch' must be a list of strings")
        watch = None

    groups: dict[str, list[str]] = {}
    raw_groups = raw.get("groups")
    if raw_groups is not None and not isinstance(raw_groups, dict):
        warnings.append("movements config: 'groups' must be a dict of lists of strings")
    elif raw_groups:
        for name, entries in raw_groups.items():
            if strings(entries):
                groups[str(name)] = entries
            else:
                warnings.append(
                    f"movements config: group {str(name)!r} must be a list of strings; ignored"
                )
    return watch, groups, warnings


def movements_report(
    ctx: PluginContext,
    movements: str | None = None,
    short: str = DEFAULTS["short"],
    long: str = DEFAULTS["long"],
    by: str = DEFAULTS["by"],
    sort: str = DEFAULTS["sort"],
    limit: int | None = None,
    output: str = "table",
    today: date | None = None,
) -> TableResult:
    """How often each movement or group was trained, short-term against long-term.

    Args:
        ctx: Plugin context
        movements: Comma-separated entries (names, patterns, `tag:<t>`) that
            replace the config's `watch` list; only with `by="movement"`
        short: The short window (`4w`, `2026-01-01`, ...), ending today
        long: The long window, ending today
        by: `movement` (one row per movement) or `group` (one per configured group)
        sort: `ratio` (days since ÷ usual gap, largest first), `last`, `name`,
            `short` or `long`
        limit: Keep the first N rows after sorting
        output: `table`, or `overdue` for what has lapsed, by group
        today: The date windows and gaps count to (default `date.today()`)

    Raises:
        ValueError: A bad window, `by`, `sort`, `limit` or `output`, `-m` with
            `by="group"`, or a flag that `overdue` doesn't take
    """
    today = today or date.today()
    if output not in OUTPUTS:
        raise ValueError(f"output must be one of: {', '.join(OUTPUTS)}")
    if output == "overdue":
        given = {"short": short, "long": long, "by": by, "sort": sort}
        for flag, value in given.items():
            if value != DEFAULTS[flag]:
                raise ValueError(f"--{flag} doesn't apply to -o overdue")
    short_w = _window(short, "--short", today)
    long_w = _window(long, "--long", today)
    if by not in BYS:
        raise ValueError(f"--by must be one of: {', '.join(BYS)}")
    if sort not in SORTS:
        raise ValueError(f"--sort must be one of: {', '.join(SORTS)}")
    if limit is not None and limit < 1:
        raise ValueError("-n/--limit must be at least 1")
    if movements is not None and by == "group":
        raise ValueError("-m applies to --by movement")

    watch, groups, warnings = _read_config(ctx.log.plugin_config("movements"))
    trained = _training_dates(ctx.db, today)
    defined, tags = definitions(ctx.db)
    names = sorted(set(trained) | set(defined))

    if movements is not None:
        entries = [e.strip() for e in movements.split(",") if e.strip()]
    else:
        entries = watch
    entry_warnings: list[str] = []
    if entries is None:
        picked = names
    else:
        picked = sorted(match_entries(entries, names, tags, entry_warnings))
    group_warnings: list[str] = []
    members = {
        g: match_entries(es, names, tags, group_warnings, f"group '{g}': ")
        for g, es in groups.items()
    }

    lapses = _lapses(picked, members, trained, today)
    brief = _brief(lapses)
    if output == "overdue":
        warnings += entry_warnings + group_warnings
        columns = ["movement", "overdue", "since", "last", f"days {RECENT}"]
        rows = [
            (r.name, "yes" if r.overdue else "", r.since, r.last.isoformat(), r.days)
            for r in lapses[:limit]
        ]
        return TableResult(
            columns,
            rows,
            warnings=tuple(dict.fromkeys(warnings)),
            brief=brief,
            spare=(columns[-1],),
        )

    # The groups' warnings show only where the table is about groups
    if by == "movement":
        warnings += entry_warnings
        rows_dates = [(n, trained.get(n, [])) for n in picked]
    else:
        warnings += group_warnings if groups else ["no groups configured for movements"]
        rows_dates = [
            (g, sorted({d for m in ms for d in trained.get(m, [])}))
            for g, ms in members.items()
        ]

    items = [(n, _stats(d, short_w, long_w, today)) for n, d in rows_dates]
    items.sort(key=_sort_key(sort))
    if limit is not None:
        items = items[:limit]

    columns = [by, f"days {short}", f"days {long}", "last", "since", "usual gap"]
    rows = [
        (
            n,
            s["short"],
            s["long"],
            s["last"].isoformat() if s["last"] else "",
            s["since"] if s["last"] else "",
            _fmt_gap(s["gap"]),
        )
        for n, s in items
    ]
    return TableResult(
        columns, rows, warnings=tuple(dict.fromkeys(warnings)), brief=brief
    )


def register():
    return [
        {
            "name": "movements",
            "fn": movements_report,
            "description": "How often each movement or group is trained, lately and before",
            "params": [
                {"name": "movements", "type": str, "required": False, "short": "m"},
                {
                    "name": "short",
                    "type": str,
                    "default": DEFAULTS["short"],
                    "required": False,
                },
                {
                    "name": "long",
                    "type": str,
                    "default": DEFAULTS["long"],
                    "required": False,
                },
                {
                    "name": "by",
                    "type": str,
                    "default": DEFAULTS["by"],
                    "required": False,
                },
                {
                    "name": "sort",
                    "type": str,
                    "default": DEFAULTS["sort"],
                    "required": False,
                },
                {"name": "limit", "type": int, "required": False, "short": "n"},
                {
                    "name": "output",
                    "type": str,
                    "default": "table",
                    "required": False,
                    "short": "o",
                },
            ],
        }
    ]
