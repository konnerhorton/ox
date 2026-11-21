"""How often each movement is trained, short-term against long-term.

One row per movement: the training days in a short and a long window, the last
date it was trained, the days since, and its usual gap, the median gap between
its training days over the whole log. Rows sort by days since ÷ usual gap, so
something trained often before and rarely lately comes first. It counts every
completed session, including single-line entries and entries with no sets, and
counts a day once however many sessions hold it.

Usage:
    movements
    movements -m squat-pistol,pullup-ring --short 2w
    movements -m 'tag:skill,swim*'
    movements --sort last -n 8
"""

import statistics
from datetime import date
from fnmatch import fnmatchcase

from ox.plugins import PluginContext, TableResult
from ox.sql_utils import Window, time_window

SORTS = ("ratio", "last", "name", "short", "long")
BYS = ("movement",)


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


def _definitions(db) -> tuple[list[str], dict[str, set[str]]]:
    """The defined movement names, and each tag's defined movements."""
    names = [r[0] for r in db.execute("SELECT name FROM movement_definitions")]
    tags: dict[str, set[str]] = {}
    for name, tag in db.execute(
        "SELECT d.name, t.tag FROM movement_tags t "
        "JOIN movement_definitions d ON d.id = t.movement_definition_id"
    ):
        tags.setdefault(tag, set()).add(name)
    return names, tags


def _match_entry(entry: str, names: list[str], tags: dict[str, set[str]]) -> set[str]:
    """The names an entry matches: `tag:<t>`, a pattern, or an exact name."""
    if entry.startswith("tag:"):
        return set(tags.get(entry[len("tag:") :], ()))
    if any(c in entry for c in "*?["):
        return {n for n in names if fnmatchcase(n, entry)}
    return {entry} if entry in names else set()


def _match_entries(
    entries: list[str],
    names: list[str],
    tags: dict[str, set[str]],
    warnings: list[str],
    prefix: str = "",
) -> set[str]:
    """The union of the entries' matches; each entry matching nothing warns."""
    matched: set[str] = set()
    for entry in entries:
        found = _match_entry(entry, names, tags)
        if not found:
            warnings.append(f"{prefix}'{entry}' matches no movement")
        matched |= found
    return matched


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


def movements_report(
    ctx: PluginContext,
    movements: str | None = None,
    short: str = "4w",
    long: str = "6m",
    by: str = "movement",
    sort: str = "ratio",
    limit: int | None = None,
    today: date | None = None,
) -> TableResult:
    """How often each movement or group was trained, short-term against long-term.

    Args:
        ctx: Plugin context
        movements: Comma-separated entries: names, patterns with `*`, `?` or
            `[`, or `tag:<t>` for the definitions holding that tag
        short: The short window (`4w`, `2026-01-01`, ...), ending today
        long: The long window, ending today
        by: `movement` (one row per movement)
        sort: `ratio` (days since ÷ usual gap, largest first), `last`, `name`,
            `short` or `long`
        limit: Keep the first N rows after sorting
        today: The date windows and gaps count to (default `date.today()`)

    Raises:
        ValueError: A bad window, `by`, `sort` or `limit`
    """
    today = today or date.today()
    short_w = _window(short, "--short", today)
    long_w = _window(long, "--long", today)
    if by not in BYS:
        raise ValueError(f"--by must be one of: {', '.join(BYS)}")
    if sort not in SORTS:
        raise ValueError(f"--sort must be one of: {', '.join(SORTS)}")
    if limit is not None and limit < 1:
        raise ValueError("-n/--limit must be at least 1")

    warnings: list[str] = []
    trained = _training_dates(ctx.db, today)
    defined, tags = _definitions(ctx.db)
    names = sorted(set(trained) | set(defined))

    if movements is not None:
        entries = [e.strip() for e in movements.split(",") if e.strip()]
        selected = sorted(_match_entries(entries, names, tags, warnings))
    else:
        selected = names
    rows_dates = [(n, trained.get(n, [])) for n in selected]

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
    return TableResult(columns, rows, warnings=tuple(dict.fromkeys(warnings)))


def register():
    return [
        {
            "name": "movements",
            "fn": movements_report,
            "description": "How often each movement or group is trained, lately and before",
            "params": [
                {"name": "movements", "type": str, "required": False, "short": "m"},
                {"name": "short", "type": str, "default": "4w", "required": False},
                {"name": "long", "type": str, "default": "6m", "required": False},
                {"name": "by", "type": str, "default": "movement", "required": False},
                {"name": "sort", "type": str, "default": "ratio", "required": False},
                {"name": "limit", "type": int, "required": False, "short": "n"},
            ],
        }
    ]
