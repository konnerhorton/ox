"""Training mix by category over a window: days, sessions and sRPE load.

One row per configured category, then `(uncategorized)` when something in the
window is in no category, then `(total)`. `days` and `sessions` count a session
under each category it holds, so they don't sum to the total. `AU` is each
session's sRPE load (rating × minutes) split among its movement entries: each
entry has weight 1, shared equally among its movement's categories, and a
category gets AU × its weights ÷ the number of entries. `AU %` sums to 100.
Every completed session counts, including single-line entries and entries with
no sets; a session with no movement entries is `(uncategorized)`.

Usage:
    mix
    mix --since 4w
    mix --since 2026-09-01 --until 2026-10-31
    mix --latest 8w

Config: `categories` is a list of tags, each a category of the movements with
that tag, or a dict from a category name to entries (a movement name, a pattern
with `*`, `?` or `[`, or `tag:<tag>`):
    @plugin "mix" "{'categories': ['strength', 'skill', 'conditioning']}"
    @plugin "mix" "{'categories': {'strength': ['tag:strength', 'tag:power']}}"
"""

from datetime import date

from ox.builtins._entries import definitions, match_entries, session_window
from ox.plugins import PluginContext, TableResult
from ox.sql_utils import LATEST_PARAM, SINCE_PARAM, UNTIL_PARAM, Window

CONFIG_KEYS = ("categories",)
UNCATEGORIZED = "(uncategorized)"
TOTAL = "(total)"
DEFAULT_SINCE = "8w"


def _strings(v: object) -> bool:
    return isinstance(v, list) and all(isinstance(x, str) for x in v)


def _read_config(raw: object) -> tuple[dict[str, list[str]] | None, list[str]]:
    """The categories and their entries (None if unset), and config warnings."""
    warnings: list[str] = []
    if raw is None:
        return None, warnings
    if not isinstance(raw, dict):
        return None, ["mix config must be a dict; ignored"]
    for key in raw:
        if key not in CONFIG_KEYS:
            warnings.append(f"mix config: unknown key {key!r}")
    cats = raw.get("categories")
    if cats is None:
        return None, warnings
    if _strings(cats):
        return {s: [f"tag:{s}"] for s in cats}, warnings
    if not isinstance(cats, dict):
        warnings.append(
            "mix config: 'categories' must be a list of tags or a dict of lists of entries"
        )
        return None, warnings
    categories: dict[str, list[str]] = {}
    for name, entries in cats.items():
        if _strings(entries):
            categories[str(name)] = entries
        else:
            warnings.append(
                f"mix config: category {str(name)!r} must be a list of strings; ignored"
            )
    return categories, warnings


def _sessions(db, window: Window) -> list[tuple[int, str, float, list[str]]]:
    """Completed sessions in the window: id, date, AU, and movement entries in order."""
    where, params = window.sql("s.date")
    rows = db.execute(
        "SELECT s.id, s.date, "
        "COALESCE(s.srpe_rating * s.srpe_duration_seconds / 60.0, 0), m.name "
        "FROM sessions s LEFT JOIN movements m ON m.session_id = s.id "
        f"WHERE s.completed = 1 AND {where} ORDER BY s.date, s.id, m.id",
        params,
    ).fetchall()
    sessions: dict[int, tuple[int, str, float, list[str]]] = {}
    for sid, d, au, name in rows:
        entry = sessions.setdefault(sid, (sid, d, au, []))
        if name is not None:
            entry[3].append(name)
    return list(sessions.values())


def mix_report(
    ctx: PluginContext,
    since: str | None = None,
    until: str | None = None,
    latest: str | None = None,
    today: date | None = None,
) -> TableResult:
    """How the training in a window splits across the configured categories.

    Args:
        ctx: Plugin context
        since: The window's start (`8w`, `2026-09-01`, ...); see `time_window`.
            8 weeks ago when neither it nor `latest` is given
        until: The window's end
        latest: The window's length, ending at the newest completed session
        today: The date relative windows count back from (default `date.today()`)

    Raises:
        ValueError: A bad `since`, `until` or `latest`
    """
    if since is None and latest is None:
        since = DEFAULT_SINCE
    window, old = session_window(ctx.db, since, until, latest, today)
    columns = ["category", "days", "sessions", "AU", "AU %"]
    categories, warnings = _read_config(ctx.log.plugin_config("mix"))
    warnings = [*old, *warnings]
    if categories is None:
        warnings.append("no categories configured for mix")
        return TableResult(columns, [], warnings=tuple(dict.fromkeys(warnings)))

    defined, tags = definitions(ctx.db)
    trained = [r[0] for r in ctx.db.execute("SELECT DISTINCT name FROM movements")]
    names = sorted(set(trained) | set(defined))
    movement_cats: dict[str, list[str]] = {}
    for cat, entries in categories.items():
        for m in match_entries(entries, names, tags, warnings, f"category '{cat}': "):
            movement_cats.setdefault(m, []).append(cat)

    keys = [*categories, UNCATEGORIZED]
    days: dict[str, set[str]] = {k: set() for k in keys}
    held: dict[str, set[int]] = {k: set() for k in keys}
    au: dict[str, float] = dict.fromkeys(keys, 0.0)
    all_days: set[str] = set()
    total_au = 0.0
    seen: set[str] = set()

    for sid, d, session_au, entries in _sessions(ctx.db, window):
        all_days.add(d)
        total_au += session_au
        weights: dict[str, float] = {}
        for name in entries:
            seen.add(name)
            cats = movement_cats.get(name) or [UNCATEGORIZED]
            for cat in cats:
                weights[cat] = weights.get(cat, 0.0) + 1 / len(cats)
        if not entries:
            weights[UNCATEGORIZED] = 1.0
        n = len(entries) or 1
        for cat, w in weights.items():
            days[cat].add(d)
            held[cat].add(sid)
            au[cat] += session_au * w / n

    for name in sorted(seen):
        cats = movement_cats.get(name, [])
        if not cats:
            warnings.append(f"'{name}' is in no category")
        elif len(cats) > 1:
            warnings.append(f"'{name}' is in {len(cats)} categories: {', '.join(cats)}")

    def pct(value: float) -> str:
        return f"{value / total_au * 100:.1f}" if total_au else ""

    shown = list(categories) + ([UNCATEGORIZED] if held[UNCATEGORIZED] else [])
    rows = [(k, len(days[k]), len(held[k]), round(au[k]), pct(au[k])) for k in shown]
    n_sessions = len(set().union(*held.values()))
    rows.append(
        (TOTAL, len(all_days), n_sessions, round(total_au), "100.0" if total_au else "")
    )
    return TableResult(columns, rows, warnings=tuple(dict.fromkeys(warnings)))


def register():
    return [
        {
            "name": "mix",
            "fn": mix_report,
            "description": "Training mix by category: days, sessions and sRPE load",
            "params": [SINCE_PARAM, UNTIL_PARAM, LATEST_PARAM],
        }
    ]
