"""Helpers the builtins share: movement entries, and windows over the sessions.

An entry is a movement name, a pattern with `*`, `?` or `[` (matched with
`fnmatchcase`), or `tag:<tag>` for the `@movement` definitions holding that tag.
"""

from datetime import date
from fnmatch import fnmatchcase

from ox.sql_utils import Window, old_data_warning, time_window


def definitions(db) -> tuple[list[str], dict[str, set[str]]]:
    """The defined movement names, and each tag's defined movements."""
    names = [r[0] for r in db.execute("SELECT name FROM movement_definitions")]
    tags: dict[str, set[str]] = {}
    for name, tag in db.execute(
        "SELECT d.name, t.tag FROM movement_tags t "
        "JOIN movement_definitions d ON d.id = t.movement_definition_id"
    ):
        tags.setdefault(tag, set()).add(name)
    return names, tags


def match_entry(entry: str, names: list[str], tags: dict[str, set[str]]) -> set[str]:
    """The names an entry matches: `tag:<t>`, a pattern, or an exact name."""
    if entry.startswith("tag:"):
        return set(tags.get(entry[len("tag:") :], ()))
    if any(c in entry for c in "*?["):
        return {n for n in names if fnmatchcase(n, entry)}
    return {entry} if entry in names else set()


def match_entries(
    entries: list[str],
    names: list[str],
    tags: dict[str, set[str]],
    warnings: list[str],
    prefix: str = "",
) -> set[str]:
    """The union of the entries' matches; each entry matching nothing warns."""
    matched: set[str] = set()
    for entry in entries:
        found = match_entry(entry, names, tags)
        if not found:
            warnings.append(f"{prefix}'{entry}' matches no movement")
        matched |= found
    return matched


def newest_session(db, today: date) -> date | None:
    """The date of the newest completed session on or before `today`."""
    row = db.execute(
        "SELECT MAX(date) FROM sessions WHERE completed = 1 AND date <= ?",
        (today.isoformat(),),
    ).fetchone()
    return date.fromisoformat(row[0]) if row[0] else None


def session_window(
    db,
    since: str | None,
    until: str | None,
    latest: str | None,
    today: date | None = None,
) -> tuple[Window, tuple[str, ...]]:
    """The window for a plugin that reports on sessions, and its warnings.

    `latest` counts back from the newest completed session, whatever it holds,
    so every plugin given the same value shows the same dates.

    Raises:
        ValueError: A bad value; see `ox.sql_utils.time_window`
    """
    today = today or date.today()
    newest = newest_session(db, today)
    window = time_window(since, until, today, latest=latest, newest=newest)
    warning = old_data_warning(latest, newest, today, "sessions")
    return window, (warning,) if warning else ()
