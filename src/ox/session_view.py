"""What the TUI's main pane shows of a session: a header, one table, and its notes.

No Textual here: these build `rich` renderables, and `ox.tui` places them.
"""

import os
from pathlib import Path

from rich.console import Group, RenderableType
from rich.table import Table
from rich.text import Text

from ox.builtins.progress import pair_movements, same_sets, sets_notation, srpe_text
from ox.data import TrainingLog, TrainingSession
from ox.render import DEFAULT_TABLE_BOX

CHANGED = "bold yellow"
"""The style of a row that differs from last time, for better or worse."""

NEW, DROPPED = "new", "dropped"


def _header(s: TrainingSession, root: Path) -> Text:
    header = Text(s.name or "(no name)", style="bold")
    header = Text.assemble(header, f"  {s.date.isoformat()}")
    if not s.completed:
        header.append("  ").append("planned", style="yellow")
    if s.format is not None:
        header.append("  " + s.format.strip('"'))
    if s.file is not None:
        where = f"{os.path.relpath(s.file, root)}:{s.line}"
        header.append(f"  {where}", style="dim")
    return header


def _rows(
    prev: TrainingSession, cur: TrainingSession
) -> list[tuple[str, str, str, bool]]:
    """(movement, this time, last time, changed) for each row of the table."""
    rows = []
    for before, now in pair_movements(prev, cur):
        if now is None:
            rows.append((before.name, DROPPED, sets_notation(before), True))
        elif not now.sets:
            rows.append((now.name, "", "", False))
        elif before is None:
            rows.append((now.name, sets_notation(now), NEW, True))
        else:
            changed = not same_sets(before, now)
            rows.append((now.name, sets_notation(now), sets_notation(before), changed))
    before, now = srpe_text(prev), srpe_text(cur)
    if before is not None or now is not None:
        rows.append(("(srpe)", now or DROPPED, before or NEW, before != now))
    return rows


def session_renderable(
    log: TrainingLog, s: TrainingSession, root: Path
) -> RenderableType:
    """A session as one table, beside the previous one of its name.

    Rows that differ from last time are highlighted. An entry with no sets has
    blank cells and isn't compared.

    Args:
        log: The loaded log, which `s` is one of
        s: The session to show
        root: The directory the header's `file:line` is relative to
    """
    table = Table(box=DEFAULT_TABLE_BOX)
    table.add_column("movement")
    table.add_column("this time")
    parts: list[RenderableType] = [_header(s, root)]

    prev = log.last_session(s.name, before=s) if s.name is not None else None
    if prev is not None:
        table.add_column(f"last time ({prev.date.isoformat()})")
        for *cells, changed in _rows(prev, s):
            style = CHANGED if changed else ""
            table.add_row(*(Text(cell, style=style) for cell in cells))
        parts.append(table)
        return Group(*parts)

    for m in s.movements:
        table.add_row(Text(m.name), Text(sets_notation(m)))
    if (srpe := srpe_text(s)) is not None:
        table.add_row(Text("(srpe)"), Text(srpe))
    if table.row_count:
        parts.append(table)
    if s.name is None:
        parts.append(Text("No name, so nothing to compare.", style="dim"))
    else:
        parts.append(Text(f"First session named {s.name}.", style="dim"))
    return Group(*parts)


def notes_renderable(log: TrainingLog, s: TrainingSession) -> Text | None:
    """A session's notes, one per line, or None when it has none.

    Its own notes, the sRPE's, its movements', then the log's dated notes from
    the same day.
    """
    lines = [n.text for n in s.notes]
    if s.srpe_note:
        lines.append(f"srpe: {s.srpe_note}")
    lines += [f"{m.name}: {m.note}" for m in s.movements if m.note]
    lines += [n.text for n in log.notes if n.date == s.date]
    return Text("\n".join(lines)) if lines else None
