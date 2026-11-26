"""The full-screen interface, `ox <file> tui` (docs/work/tui.md acceptance criteria).

`App.run_test()` is async and the dev group has no async test plugin, so each
test wraps an async body in `asyncio.run`.
"""

import asyncio
from pathlib import Path

import pytest
from rich.console import Console

from ox.cli import load_log
from ox.plugins import load_plugins
from ox.tui import OxApp, SessionItem, SessionList, ordered_sessions, session_label

LOG = """\
@plugin "summary" "{'panels': ['progress -n 3', 'nosuch -x']}"

@session
date: 2026-11-01
name: upper
pullup: BW 3x5
dip: BW 3x8
@end

@session
date: 2026-11-08
name: upper
pullup: BW 3x8
dip: BW 3x8
@end

2026-11-08 T squat: 100kg 5x5

@session
date: 2026-11-20
name: upper
completed: false
pullup: BW 3x10
dip: BW 3x8
@end

@include "more.ox"
"""

INCLUDE = """\
# included

@session
date: 2026-11-05
name: lower
squat: 90kg 5x5
@end
"""

# Newest first; the two 2026-11-08 entries in reverse load order.
ORDER = [
    ("2026-11-20", "upper", False),
    ("2026-11-08", None, True),
    ("2026-11-08", "upper", True),
    ("2026-11-05", "lower", True),
    ("2026-11-01", "upper", True),
]


@pytest.fixture
def tui_log(tmp_path) -> Path:
    load_plugins()
    (tmp_path / "more.ox").write_text(INCLUDE)
    path = tmp_path / "log.ox"
    path.write_text(LOG)
    return path


def make_app(path: Path) -> OxApp:
    log, db, ctx = load_log(path)
    return OxApp(path, log, db, ctx)


def run_app(app: OxApp, body, size=(120, 40)):
    """Run `body(app, pilot)` inside `app.run_test()`."""

    async def main():
        async with app.run_test(size=size) as pilot:
            await pilot.pause()
            await body(app, pilot)

    asyncio.run(main())


def plain(renderable, width: int = 100) -> str:
    console = Console(width=width, record=True, file=open("/dev/null", "w"))
    console.print(renderable)
    return console.export_text()


def pane_text(app: OxApp) -> str:
    return plain(app.query_one("#pane").content)


def list_items(app: OxApp) -> list[SessionItem]:
    return list(app.query_one(SessionList).query(SessionItem))


# AC 1
def test_list_order_and_labels(tui_log):
    log, db, _ = load_log(tui_log)
    db.close()
    got = [(s.date.isoformat(), s.name, s.completed) for s in ordered_sessions(log)]
    assert got == ORDER

    labels = [session_label(s).plain for s in ordered_sessions(log)]
    assert labels == [
        "2026-11-20 upper planned",
        "2026-11-08 squat",
        "2026-11-08 upper",
        "2026-11-05 lower",
        "2026-11-01 upper",
    ]
    unnamed = session_label(ordered_sessions(log)[1])
    assert unnamed.spans[0].style == "dim"

    async def body(app, pilot):
        items = list_items(app)
        assert [i.label.plain for i in items] == labels
        assert items[3].session.file == (tui_log.parent / "more.ox").resolve()

    run_app(make_app(tui_log), body)


def test_empty_log_says_no_sessions(tmp_path):
    path = tmp_path / "empty.ox"
    path.write_text("")

    async def body(app, pilot):
        assert list_items(app) == []
        assert app.query_one("#empty").display

    run_app(make_app(path), body)


# AC 2
def test_home_at_start(tui_log):
    async def body(app, pilot):
        assert app.query_one(SessionList).index is None
        assert app.query_one("#main").border_title == "Summary"
        text = pane_text(app)
        assert "progress -n 3" in text
        assert "nosuch -x" in text
        assert "unknown plugin: nosuch" in text
        assert app.is_running

    run_app(make_app(tui_log), body)


# AC 12
def test_q_quits_with_zero(tui_log):
    app = make_app(tui_log)

    async def body(app, pilot):
        await pilot.press("q")
        await pilot.pause()

    run_app(app, body)
    assert app.return_code == 0


def test_fixture_has_no_parse_errors(tui_log):
    log, db, _ = load_log(tui_log)
    db.close()
    assert log.diagnostics == ()
