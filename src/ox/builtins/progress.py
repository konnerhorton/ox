"""What changed in each recent session since the previous session of the same name.

One row per change, newest session first: a movement whose sets changed, shown
before and after in the log's notation (`60lb 3x5 → BW 3x10`), a movement added
or dropped, or a changed sRPE. A session with nothing changed gets one
`no changes` row, and the first session of a name a `first session` row.

Only completed sessions with a name are listed or compared, matched exactly.
Movement entries with no sets (a note only) are left out of the comparison,
and notes are never compared. It records changes without judging them: no
column says which way a change went.

Usage:
    progress
    progress --session upper-gymnastics --since 6m
    progress -n 10
"""

from collections import defaultdict, deque
from datetime import date

from ox.builtins._entries import session_window
from ox.data import Movement, TrainingSession
from ox.duration import format_iso_duration
from ox.plugins import PluginContext, TableResult
from ox.sql_utils import LATEST_PARAM, SINCE_PARAM, UNTIL_PARAM

DEFAULT_LIMIT = 5
COLUMNS = ["date", "session", "movement", "change"]


def same_sets(a: Movement, b: Movement) -> bool:
    """Whether two entries have the same reps, weight, duration and distance per set."""

    def key(m: Movement) -> list[tuple]:
        return [(s.reps, s.weight, s.duration, s.distance) for s in m.sets]

    return key(a) == key(b)


def sets_notation(m: Movement) -> str:
    """The movement's sets in the log's notation, without its name or note."""
    text = Movement(m.name, m.sets, None).to_ox()
    return text[len(m.name) + 1 :].strip()


def srpe_text(s: TrainingSession) -> str | None:
    """The session's sRPE as `<rating> <duration>`, or None without one."""
    if s.srpe_rating is None:
        return None
    return f"{s.srpe_rating} {format_iso_duration(s.srpe_duration)}"


def pair_movements(
    prev: TrainingSession, cur: TrainingSession
) -> list[tuple[Movement | None, Movement | None]]:
    """The movements of two sessions as `(before, now)` pairs.

    `cur`'s movements in order, each with the entry of the same name in `prev`
    or None, then `prev`'s that `cur` doesn't have, with None as `now`.
    Repeated names pair up in order. An entry with no sets isn't compared: one
    in `cur` is kept with no `before`, one in `prev` is left out.
    """
    queues: dict[str, deque[Movement]] = defaultdict(deque)
    for m in prev.movements:
        if m.sets:
            queues[m.name].append(m)

    pairs: list[tuple[Movement | None, Movement | None]] = []
    for m in cur.movements:
        before = queues[m.name].popleft() if m.sets and queues[m.name] else None
        pairs.append((before, m))

    left = {id(m) for q in queues.values() for m in q}
    return pairs + [(m, None) for m in prev.movements if id(m) in left]


def session_changes(
    prev: TrainingSession, cur: TrainingSession
) -> list[tuple[str, str]]:
    """The `(movement, change)` rows from `prev` to `cur`.

    Changed and added movements in `cur`'s order, then dropped ones in `prev`'s
    order, then sRPE; `[("", "no changes")]` when nothing changed.
    """
    rows: list[tuple[str, str]] = []
    for before, now in pair_movements(prev, cur):
        if now is None:
            rows.append((before.name, f"dropped: {sets_notation(before)}"))
        elif not now.sets:
            continue
        elif before is None:
            rows.append((now.name, f"added: {sets_notation(now)}"))
        elif not same_sets(before, now):
            change = f"{sets_notation(before)} → {sets_notation(now)}"
            rows.append((now.name, change))

    before, after = srpe_text(prev), srpe_text(cur)
    if before != after:
        if before is None:
            rows.append(("(srpe)", f"added: {after}"))
        elif after is None:
            rows.append(("(srpe)", f"dropped: {before}"))
        else:
            rows.append(("(srpe)", f"{before} → {after}"))

    return rows or [("", "no changes")]


def progress_report(
    ctx: PluginContext,
    session: str | None = None,
    limit: int | None = None,
    since: str | None = None,
    until: str | None = None,
    latest: str | None = None,
    today: date | None = None,
) -> TableResult:
    """What changed in each recent session since the previous one of its name.

    Args:
        ctx: Plugin context
        session: List only sessions with this exact name
        limit: Keep the newest N sessions (default 5 when no session or window
            is given, else no limit)
        since: Start of the window (`6m`, `2026-01-01`, ...)
        until: End of the window
        latest: The window's length, ending at the newest completed session
        today: The date relative windows count back from (default `date.today()`)

    Raises:
        ValueError: A bad window or a limit below 1
    """
    if limit is not None and limit < 1:
        raise ValueError("-n/--limit must be at least 1")
    window, warnings = session_window(ctx.db, since, until, latest, today)
    if limit is None and session is since is until is latest is None:
        limit = DEFAULT_LIMIT

    named = [s for s in ctx.log.sessions if s.completed and s.name is not None]
    if session is not None and not any(s.name == session for s in named):
        return TableResult(
            COLUMNS, [], warnings=(f"no completed session named '{session}'",)
        )

    shown = sorted(
        (
            s
            for s in named
            if (session is None or s.name == session) and window.contains(s.date)
        ),
        key=lambda s: s.date,
    )
    shown.reverse()

    rows = []
    for cur in shown[:limit]:
        prev = ctx.log.last_session(cur.name, before=cur)
        changes = session_changes(prev, cur) if prev else [("", "first session")]
        for i, (movement, change) in enumerate(changes):
            first = i == 0
            rows.append(
                (
                    cur.date.isoformat() if first else "",
                    cur.name if first else "",
                    movement,
                    change,
                )
            )
    return TableResult(COLUMNS, rows, warnings=warnings)


def register():
    return [
        {
            "name": "progress",
            "fn": progress_report,
            "description": "What changed in recent sessions since the last of the same name",
            "params": [
                {"name": "session", "type": str, "required": False},
                {"name": "limit", "type": int, "required": False, "short": "n"},
                SINCE_PARAM,
                UNTIL_PARAM,
                LATEST_PARAM,
            ],
        }
    ]
