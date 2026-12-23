"""A session as the TUI shows it (docs/work/tui-panels.md AC 15 and 16)."""

import pytest
from rich.console import Console, Group
from rich.table import Table

from ox.cli import parse_file
from ox.session_view import CHANGED, notes_renderable, session_renderable

LOG = """\
@session
date: 2026-10-24
name: lower
srpe: 6 PT45M
squat: 100kg 5x5
row: 24kg 3x10
skill: "last time's, not shown"
plank: PT30S 3x1
squat: 80kg 3x5
dip: BW 3x8
@end

@session
date: 2026-10-31
name: lower
format: "emom PT2M"
srpe: 7 PT45M "hard"
note: "slept badly"
squat: 105kg 5x5 "felt [good]"
row: 24kg 3x10
skill: "armbar"
bike: PT20M
squat: 80kg 3x5
dip: BW 3x8
@end

2026-10-31 note "rained all day"
2026-10-30 note "another day"

2026-10-30 T run: 5km

@session
date: 2026-11-02
name: lower
completed: false
squat: 110kg 5x5
@end
"""


@pytest.fixture
def log(tmp_path):
    path = tmp_path / "log.ox"
    path.write_text(LOG)
    log = parse_file(path)
    assert log.diagnostics == ()
    return log


def _view(log, index: int):
    """The session's header, table (header row, then rows), changed rows, last line."""
    s = log.sessions[index]
    group = session_renderable(log, s, s.file.parent)
    assert isinstance(group, Group)
    header, table, *rest = group.renderables
    assert isinstance(table, Table)
    columns = [list(c.cells) for c in table.columns]
    rows = [[c.plain for c in row] for row in zip(*columns)]
    styles = [{str(c.style) for c in row} for row in zip(*columns)]
    changed = [row[0] for row, style in zip(rows, styles) if style == {CHANGED}]
    assert all(style in ({CHANGED}, {""}) for style in styles)
    headings = [str(c.header) for c in table.columns]
    return header.plain, headings, rows, changed, [r.plain for r in rest]


def test_changes_since_last_time(log):
    header, headings, rows, changed, rest = _view(log, 1)
    assert header == "lower  2026-10-31  emom PT2M  log.ox:13"
    assert headings == ["movement", "this time", "last time (2026-10-24)"]
    assert rows == [
        ["squat", "105kg 5x5", "100kg 5x5"],
        ["row", "24kg 3x10", "24kg 3x10"],
        ["skill", "", ""],
        ["bike", "PT20M", "new"],
        ["squat", "80kg 3x5", "80kg 3x5"],
        ["dip", "BW 3x8", "BW 3x8"],
        ["plank", "dropped", "PT30S 3x1"],
        ["(srpe)", "7 PT45M", "6 PT45M"],
    ]
    assert changed == ["squat", "bike", "plank", "(srpe)"]
    assert rest == []


def test_first_session_of_a_name(log):
    header, headings, rows, changed, rest = _view(log, 0)
    assert header == "lower  2026-10-24  log.ox:1"
    assert headings == ["movement", "this time"]
    assert rows[0] == ["squat", "100kg 5x5"]
    assert rows[-1] == ["(srpe)", "6 PT45M"]
    assert changed == []
    assert rest == ["First session named lower."]


def test_unnamed_session(log):
    header, headings, rows, _changed, rest = _view(log, 2)
    assert header == "(no name)  2026-10-30  log.ox:30"
    assert headings == ["movement", "this time"]
    assert rows == [["run", "5km"]]
    assert rest == ["No name, so nothing to compare."]


def test_planned_session_compares_with_the_last_done(log):
    header, headings, rows, changed, _rest = _view(log, 3)
    assert header == "lower  2026-11-02  planned  log.ox:32"
    assert headings[2] == "last time (2026-10-31)"
    assert rows[0] == ["squat", "110kg 5x5", "105kg 5x5"]
    assert rows[-1] == ["(srpe)", "dropped", "7 PT45M"]
    assert "(srpe)" in changed


def test_prints_plainly(log):
    s = log.sessions[1]
    console = Console(width=60, color_system=None)
    with console.capture() as capture:
        console.print(session_renderable(log, s, s.file.parent))
    assert "last time (2026-10-24)" in capture.get()


# AC 16
def test_notes_in_order(log):
    assert notes_renderable(log, log.sessions[1]).plain.splitlines() == [
        "slept badly",
        "srpe: hard",
        "squat: felt [good]",
        "skill: armbar",
        "rained all day",
    ]


def test_no_notes(log):
    assert notes_renderable(log, log.sessions[3]) is None
