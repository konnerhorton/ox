"""Movement entries, shared by the builtins that take them in their config or flags.

An entry is a movement name, a pattern with `*`, `?` or `[` (matched with
`fnmatchcase`), or `tag:<tag>` for the `@movement` definitions holding that tag.
"""

from fnmatch import fnmatchcase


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
