"""The full-screen interface, `ox <file> tui` (docs/work/tui.md acceptance criteria).

`App.run_test()` is async and the dev group has no async test plugin, so each
test wraps an async body in `asyncio.run`.
"""

import asyncio
import os
from pathlib import Path

import pytest
from rich.console import Console

from ox.cli import load_log
from ox.plugins import load_plugins
from ox.tui import (
    OxApp,
    editor_command,
    SessionItem,
    SessionList,
    ordered_sessions,
    previous_session,
    session_label,
)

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
    app = OxApp(path, log, db, ctx)
    app.poll_interval = 3600  # tests call check_for_changes() themselves
    return app


def append(path: Path, text: str) -> None:
    """Append to `path` and move its mtime on, so a poll sees the change."""
    st = path.stat()
    with path.open("a") as f:
        f.write(text)
    os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000_000))


def status(app: OxApp) -> str:
    return app.query_one("#status").content.plain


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


def detail_at(app: OxApp, index: int) -> str:
    """Set the highlight to `index` and return the pane's text."""
    app.query_one(SessionList).index = index
    return pane_text(app)


# AC 3
def test_down_shows_the_newest_session(tui_log):
    async def body(app, pilot):
        await pilot.press("down")
        await pilot.pause()
        assert app.query_one(SessionList).index == 0
        assert app.query_one("#main").border_title == "2026-11-20 upper"
        text = pane_text(app)
        assert text.splitlines()[0] == "upper  2026-11-20  planned  log.ox:19"
        assert "@session\ndate: 2026-11-20\nname: upper\ncompleted: false" in text
        assert "Since 2026-11-08" in text
        assert "pullup" in text and "BW 3x8 → BW 3x10" in text
        assert "dip" not in text.split("Since")[1]

    run_app(make_app(tui_log), body)


@pytest.mark.parametrize("key", ["j", "k", "up"])
def test_any_first_move_highlights_the_newest(tui_log, key):
    async def body(app, pilot):
        await pilot.press(key)
        await pilot.pause()
        assert app.query_one(SessionList).index == 0

    run_app(make_app(tui_log), body)


def test_detail_cases(tui_log):
    async def body(app, pilot):
        await pilot.press("j", "j")
        await pilot.pause()
        text = pane_text(app)
        assert text.splitlines()[0] == "(no name)  2026-11-08  log.ox:17"
        assert "No name, so nothing to compare." in text

        await pilot.press("j")
        await pilot.pause()
        text = pane_text(app)
        assert "Since 2026-11-01" in text
        assert "BW 3x5 → BW 3x8" in text

        await pilot.press("j")
        await pilot.pause()
        text = pane_text(app)
        assert text.splitlines()[0] == "lower  2026-11-05  more.ox:3"
        assert "First session named lower." in text

        await pilot.press("end")
        await pilot.pause()
        assert app.query_one(SessionList).index == 4
        assert "First session named upper." in pane_text(app)

        await pilot.press("home")
        await pilot.pause()
        assert app.query_one(SessionList).index == 0

    run_app(make_app(tui_log), body)


def test_unchanged_session_says_no_changes(tmp_path):
    path = tmp_path / "log.ox"
    block = "@session\ndate: {}\nname: a\nsquat: 100kg 5x5\n@end\n\n"
    path.write_text(block.format("2026-01-01") + block.format("2026-01-08"))

    async def body(app, pilot):
        await pilot.press("down")
        await pilot.pause()
        text = pane_text(app)
        assert "Since 2026-01-01" in text
        assert "No changes." in text

    run_app(make_app(path), body)


# AC 4
def test_escape_goes_home(tui_log):
    async def body(app, pilot):
        await pilot.press("down", "down")
        await pilot.pause()
        assert app.selected is not None
        await pilot.press("escape")
        await pilot.pause()
        assert app.query_one(SessionList).index is None
        assert app.selected is None
        assert app.query_one("#main").border_title == "Summary"
        assert "progress -n 3" in pane_text(app)
        await pilot.press("down")
        await pilot.pause()
        assert app.query_one(SessionList).index == 0

    run_app(make_app(tui_log), body)


def test_tab_moves_focus_to_the_main_pane(tui_log):
    async def body(app, pilot):
        assert app.focused is app.query_one(SessionList)
        await pilot.press("tab")
        assert app.focused is app.query_one("#main")

    run_app(make_app(tui_log), body)


def _sessions(text: str, tmp_path):
    path = tmp_path / "log.ox"
    path.write_text(text)
    log, db, _ = load_log(path)
    db.close()
    return log


def test_previous_session_date_ties_and_planned(tmp_path):
    block = "@session\ndate: {}\nname: a\n{}squat: {}kg 5x5\n@end\n\n"
    log = _sessions(
        block.format("2026-01-01", "", 100)
        + block.format("2026-01-08", "", 105)
        + block.format("2026-01-08", "", 110)
        + block.format("2026-01-09", "completed: false\n", 120)
        + block.format("2026-01-10", "", 115),
        tmp_path,
    )
    s = log.sessions
    assert previous_session(log, s[0]) is None
    assert previous_session(log, s[1]) is s[0]
    assert previous_session(log, s[2]) is s[1]  # same date: load order
    assert previous_session(log, s[3]) is s[2]  # planned: the last completed
    assert previous_session(log, s[4]) is s[2]  # a planned one is skipped


# AC 8
def test_change_to_an_include_reloads(tui_log):
    async def body(app, pilot):
        assert app.load_count == 0
        await app.check_for_changes()
        assert app.load_count == 0
        append(tui_log.parent / "more.ox", "\n2026-11-15 T bench-press: 80kg 5x5\n")
        await app.check_for_changes()
        await pilot.pause()
        assert app.load_count == 1
        labels = [i.label.plain for i in list_items(app)]
        assert "2026-11-15 bench-press" in labels
        await app.check_for_changes()
        assert app.load_count == 1

    run_app(make_app(tui_log), body)


def test_a_file_gone_missing_reloads(tui_log):
    async def body(app, pilot):
        (tui_log.parent / "more.ox").unlink()
        await app.check_for_changes()
        await pilot.pause()
        assert app.load_count == 1
        assert len(list_items(app)) == 4

    run_app(make_app(tui_log), body)


# AC 9
def test_failed_reload_keeps_the_last_good_log(tui_log, monkeypatch):
    import ox.tui

    async def body(app, pilot):
        await pilot.press("down")
        await pilot.pause()
        before = pane_text(app)

        def boom(file):
            raise OSError("disk on fire")

        monkeypatch.setattr(ox.tui, "load_log", boom)
        await app.reload()
        await pilot.pause()
        assert status(app).startswith(
            "reload failed: disk on fire (showing the log as of "
        )
        assert len(list_items(app)) == 5
        assert pane_text(app) == before
        assert app.query_one(SessionList).index == 0

        monkeypatch.setattr(ox.tui, "load_log", load_log)
        await app.reload()
        await pilot.pause()
        assert status(app) == ""

    run_app(make_app(tui_log), body)


# AC 10
def test_reload_keeps_the_highlighted_session(tui_log):
    async def body(app, pilot):
        await pilot.press("down", "down", "down")
        await pilot.pause()
        assert app.selected.date.isoformat() == "2026-11-08"
        assert app.selected.name == "upper"

        append(tui_log, "\n2026-10-01 T row: 50kg 3x10\n")
        await app.check_for_changes()
        await pilot.pause()
        assert app.selected.name == "upper"
        assert app.selected.date.isoformat() == "2026-11-08"
        assert app.query_one(SessionList).index == 2

        append(tui_log, "\n2026-11-25 T row: 50kg 3x10\n")
        await app.check_for_changes()
        await pilot.pause()
        assert app.selected.name == "upper"
        assert app.query_one(SessionList).index == 3
        assert app.query_one("#main").border_title == "2026-11-08 upper"

    run_app(make_app(tui_log), body)


def test_reload_falls_back_to_the_same_position(tui_log):
    async def body(app, pilot):
        await pilot.press("end")
        await pilot.pause()
        tui_log.write_text(LOG.replace("date: 2026-11-01", "date: 2026-11-02"))
        os.utime(tui_log, ns=(0, tui_log.stat().st_mtime_ns + 1_000_000_000))
        await app.check_for_changes()
        await pilot.pause()
        assert app.query_one(SessionList).index == 4
        assert app.selected.date.isoformat() == "2026-11-02"

    run_app(make_app(tui_log), body)


def test_reload_from_home_stays_home(tui_log):
    async def body(app, pilot):
        append(tui_log, "\n2026-11-25 T row: 50kg 3x10\n")
        await app.check_for_changes()
        await pilot.pause()
        assert app.query_one(SessionList).index is None
        assert app.selected is None
        assert "progress -n 3" in pane_text(app)

    run_app(make_app(tui_log), body)


# AC 11
def test_parse_errors_in_the_status_line(tmp_path):
    path = tmp_path / "log.ox"
    path.write_text("2026-01-01 T squat: 100kg 5x5\nthis is not ox\n")

    async def body(app, pilot):
        assert status(app) == f"1 parse error(s): run 'ox {path} lint'"
        assert len(list_items(app)) == 1

    run_app(make_app(path), body)


# AC 16
def test_read_only(tui_log):
    files = [tui_log, tui_log.parent / "more.ox"]
    before = [(f.read_bytes(), f.stat().st_mtime_ns) for f in files]
    app = make_app(tui_log)

    async def body(app, pilot):
        await pilot.press("down", "j", "end", "escape", "tab", "down")
        await app.reload()
        await pilot.pause()
        await pilot.press("q")

    run_app(app, body)
    assert [(f.read_bytes(), f.stat().st_mtime_ns) for f in files] == before


class FakeEditor:
    """Stands in for `OxApp.run_editor`: records each argv, runs `action`."""

    def __init__(self, code: int = 0, action=None):
        self.calls: list[list[str]] = []
        self.code, self.action = code, action

    def __call__(self, argv: list[str]) -> int:
        self.calls.append(argv)
        if self.action is not None:
            self.action()
        return self.code


def editor_app(path: Path, monkeypatch, fake: FakeEditor, **env) -> OxApp:
    for var in ("VISUAL", "EDITOR"):
        monkeypatch.delenv(var, raising=False)
    for var, value in env.items():
        monkeypatch.setenv(var, value)
    app = make_app(path)
    app.run_editor = fake
    return app


# AC 5
def test_editor_command():
    f = Path("/x/log.ox")
    assert editor_command({}, f, 3) is None
    assert editor_command({"EDITOR": ""}, f, 3) is None
    assert editor_command({"EDITOR": "vi"}, f, 3) == ["vi", "+3", "/x/log.ox"]
    assert editor_command({"EDITOR": "code -w"}, f, 3) == [
        "code",
        "-w",
        "+3",
        "/x/log.ox",
    ]
    assert editor_command({"EDITOR": "vi", "VISUAL": "nvim"}, f, 1)[0] == "nvim"
    with pytest.raises(ValueError):
        editor_command({"EDITOR": "vi 'x"}, f, 1)


def test_e_opens_the_included_session(tui_log, monkeypatch):
    fake = FakeEditor()
    app = editor_app(tui_log, monkeypatch, fake, EDITOR="vim -u NONE")

    async def body(app, pilot):
        await pilot.press("down", "down", "down", "down")
        await pilot.pause()
        assert app.selected.name == "lower"
        await pilot.press("e")
        await pilot.pause()
        include = str((tui_log.parent / "more.ox").resolve())
        assert fake.calls == [["vim", "-u", "NONE", "+3", include]]

    run_app(app, body)


def test_visual_wins_and_home_opens_the_log(tui_log, monkeypatch):
    fake = FakeEditor()
    app = editor_app(tui_log, monkeypatch, fake, EDITOR="vi", VISUAL="nano")

    async def body(app, pilot):
        await pilot.press("e")
        await pilot.pause()
        assert fake.calls == [["nano", "+1", str(tui_log.resolve())]]

    run_app(app, body)


# AC 6
def test_no_editor(tui_log, monkeypatch):
    fake = FakeEditor()
    app = editor_app(tui_log, monkeypatch, fake)

    async def body(app, pilot):
        await pilot.press("e")
        await pilot.pause()
        assert fake.calls == []
        assert status(app) == "set $EDITOR (or $VISUAL) to edit"
        await pilot.press("down")
        await pilot.pause()
        assert status(app) == ""

    run_app(app, body)


def test_editor_fails_to_start_or_exits_non_zero(tui_log, monkeypatch):
    def missing(argv):
        raise FileNotFoundError(2, "No such file or directory")

    app = editor_app(tui_log, monkeypatch, FakeEditor(), EDITOR="nosuch-editor")
    app.run_editor = missing

    async def body(app, pilot):
        await pilot.press("e")
        await pilot.pause()
        assert status(app).startswith("couldn't run nosuch-editor: ")
        assert app.load_count == 0

    run_app(app, body)

    app = editor_app(tui_log, monkeypatch, FakeEditor(code=3), EDITOR="vi")

    async def body(app, pilot):
        await pilot.press("e")
        await pilot.pause()
        assert status(app) == "vi exited with 3"
        assert app.load_count == 1

    run_app(app, body)


# AC 7
def test_reload_after_edit(tui_log, monkeypatch):
    fake = FakeEditor(action=lambda: append(tui_log, "\n2026-11-25 T row: 50kg 3x10\n"))
    app = editor_app(tui_log, monkeypatch, fake, EDITOR="vi")

    async def body(app, pilot):
        await pilot.press("e")
        await pilot.pause()
        assert app.load_count == 1
        assert list_items(app)[0].label.plain == "2026-11-25 row"
        await app.check_for_changes()
        assert app.load_count == 1

    run_app(app, body)


def test_footer_lists_the_keys(tui_log):
    async def body(app, pilot):
        keys = [(k.key_display, k.description) for k in app.query("FooterKey")]
        assert keys == [("e", "edit"), ("esc", "home"), ("q", "quit")]

    run_app(make_app(tui_log), body)
