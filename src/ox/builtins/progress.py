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

from ox.data import Movement, TrainingSession
from ox.duration import format_iso_duration
from ox.plugins import PluginContext, TableResult
from ox.sql_utils import SINCE_PARAM, UNTIL_PARAM, time_window

DEFAULT_LIMIT = 5
COLUMNS = ["date", "session", "movement", "change"]


def _sets(m: Movement) -> list[tuple]:
    """The comparison key: (reps, weight, duration, distance) per set."""
    return [(s.reps, s.weight, s.duration, s.distance) for s in m.sets]


def _notation(m: Movement) -> str:
    """The movement's sets in the log's notation, without its name or note."""
    text = Movement(m.name, m.sets, None).to_ox()
    return text[len(m.name) + 1 :].strip()


def _srpe(s: TrainingSession) -> str | None:
    """The session's sRPE as `<rating> <duration>`, or None without one."""
    if s.srpe_rating is None:
        return None
    return f"{s.srpe_rating} {format_iso_duration(s.srpe_duration)}"


def session_changes(
    prev: TrainingSession, cur: TrainingSession
) -> list[tuple[str, str]]:
    """The `(movement, change)` rows from `prev` to `cur`.

    Changed and added movements in `cur`'s order, then dropped ones in `prev`'s
    order, then sRPE; `[("", "no changes")]` when nothing changed. `progress`
    builds its rows from it, and the TUI's session detail shows it.
    """
    queues: dict[str, deque[Movement]] = defaultdict(deque)
    for m in prev.movements:
        if m.sets:
            queues[m.name].append(m)

    rows: list[tuple[str, str]] = []
    for m in cur.movements:
        if not m.sets:
            continue
        if queues[m.name]:
            before = queues[m.name].popleft()
            if _sets(before) != _sets(m):
                rows.append((m.name, f"{_notation(before)} → {_notation(m)}"))
        else:
            rows.append((m.name, f"added: {_notation(m)}"))

    paired = {id(m) for q in queues.values() for m in q}
    for m in prev.movements:
        if id(m) in paired:
            rows.append((m.name, f"dropped: {_notation(m)}"))

    before, after = _srpe(prev), _srpe(cur)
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
    today: date | None = None,
) -> TableResult:
    """What changed in each recent session since the previous one of its name.

    Args:
        ctx: Plugin context
        session: List only sessions with this exact name
        limit: Keep the newest N sessions (default 5 when no session, since or
            until is given, else no limit)
        since: Start of the window (`6m`, `2026-01-01`, ...)
        until: End of the window
        today: The date relative windows count back from (default `date.today()`)

    Raises:
        ValueError: A bad window or a limit below 1
    """
    if limit is not None and limit < 1:
        raise ValueError("-n/--limit must be at least 1")
    window = time_window(since, until, today)
    if limit is None and session is None and since is None and until is None:
        limit = DEFAULT_LIMIT

    named = sorted(
        (s for s in ctx.log.sessions if s.completed and s.name is not None),
        key=lambda s: s.date,
    )
    if session is not None and not any(s.name == session for s in named):
        return TableResult(
            COLUMNS, [], warnings=(f"no completed session named '{session}'",)
        )

    last: dict[str, TrainingSession] = {}
    pairs: list[tuple[TrainingSession | None, TrainingSession]] = []
    for s in named:
        prev = last.get(s.name)
        last[s.name] = s
        if (session is None or s.name == session) and window.contains(s.date):
            pairs.append((prev, s))
    pairs.reverse()
    if limit is not None:
        pairs = pairs[:limit]

    rows = []
    for prev, cur in pairs:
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
    return TableResult(COLUMNS, rows)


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
            ],
        }
    ]
