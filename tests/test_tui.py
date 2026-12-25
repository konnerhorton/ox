"""The full-screen interface, `ox <file> tui`.

"AC n" is an acceptance criterion of docs/work/tui.md, and "panels AC n" one of
docs/work/tui-panels.md.

`App.run_test()` is async and the dev group has no async test plugin, so each
test wraps an async body in `asyncio.run`.
"""

import asyncio
import os
import re
from datetime import date
from pathlib import Path

import pytest
from rich.console import Console
from rich.text import Text
from textual import events

from ox.load import load_log
from ox.tui import (
    OxApp,
    PanelBox,
    SessionItem,
    SessionList,
    collapsed,
    column_width,
    ordered_sessions,
    plot_width,
    session_label,
    split,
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
    (tmp_path / "more.ox").write_text(INCLUDE)
    path = tmp_path / "log.ox"
    path.write_text(LOG)
    return path


OCT31 = date(2026, 10, 31)  # a Saturday


def make_app(path: Path, today: date | None = OCT31) -> OxApp:
    app = OxApp(load_log(path), today=today)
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
    return plain(app.query_one("#upper").body)


def title(widget) -> str:
    """A widget's border title as it shows (Textual keeps it as escaped markup)."""
    return Text.from_markup(widget.border_title).plain


def pane_title(app: OxApp) -> str:
    return title(app.query_one("#upper"))


def lower_text(app: OxApp) -> str | None:
    """What the lower pane shows, or None when the main pane isn't split."""
    lower = app.query_one("#lower")
    return plain(lower.body) if lower.display else None


def heights(app: OxApp) -> tuple[int, int]:
    return tuple(app.query_one(pane).outer_size.height for pane in ("#upper", "#lower"))


def scrolls(app: OxApp) -> tuple[int, int]:
    return tuple(round(app.query_one(p).scroll_y) for p in ("#upper", "#lower"))


def screen_lines(app: OxApp) -> list[str]:
    """The screen's text as drawn."""
    strips = app.screen._compositor.render_strips()
    return ["".join(segment.text for segment in strip) for strip in strips]


def boxes(app: OxApp) -> list[tuple[str, str]]:
    """Each small panel's title and brief, top to bottom."""
    return [(title(b), b.content.plain) for b in app.query(PanelBox)]


def selected_boxes(app: OxApp) -> list[str]:
    """The titles of the boxes drawn as selected."""
    column = [*app.query(PanelBox), app.query_one("#sessions-box")]
    return [title(b) for b in column if b.has_class("-selected")]


def cells(text: str) -> list[list[str]]:
    """Each line of a printed table as its cells."""
    return [re.split(r"\s{2,}", line.strip()) for line in text.splitlines()]


def list_items(app: OxApp) -> list[SessionItem]:
    return list(app.query_one(SessionList).options)


# AC 1
def test_list_order_and_labels(tui_log):
    loaded = load_log(tui_log)
    log, db = loaded.log, loaded.db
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


def test_a_long_log_adds_no_widgets(tmp_path):
    # A widget for each session made a log of 1,200 take 6 seconds to open
    async def count(app, pilot):
        counts.append(len(app.query("*")))

    counts = []
    for n in (1, 300):
        path = tmp_path / f"{n}.ox"
        path.write_text("2026-01-01 T squat: 100kg 5x5\n" * n)
        run_app(make_app(path), count)
    assert counts[0] == counts[1]


def test_the_highlight_stops_at_the_ends(tui_log):
    async def body(app, pilot):
        sessions = app.query_one(SessionList)
        await pilot.press("0", "up")
        assert sessions.highlighted == 0
        await pilot.press("end", "down")
        assert sessions.highlighted == 4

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
    loaded = load_log(tui_log)
    log, db = loaded.log, loaded.db
    db.close()
    assert log.issues == ()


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


# docs/work/log-loading.md AC 16
def test_a_missing_include_that_appears_reloads(tui_log):
    include = tui_log.parent / "more.ox"
    include.unlink()

    async def body(app, pilot):
        assert len(list_items(app)) == 4
        assert status(app).startswith("1 error: ")
        await app.check_for_changes()
        assert app.load_count == 0
        include.write_text(INCLUDE)
        await app.check_for_changes()
        await pilot.pause()
        assert (app.load_count, len(list_items(app)), status(app)) == (1, 5, "")

    run_app(make_app(tui_log), body)


def test_a_plugin_file_that_changes_reloads(full_log):
    plugin = full_log.parent / "mine.py"
    plugin.write_text(USER_PLUGIN)
    full_log.write_text('@plugin "mine.py"\n' + full_log.read_text())

    async def body(app, pilot):
        async def after(change) -> tuple[str, bool]:
            count = app.load_count
            change()
            await app.check_for_changes()
            await pilot.pause()
            assert app.load_count == count + 1
            return boxes(app)[0][1], status(app).startswith("1 error: ")

        assert boxes(app)[0] == ("1 mine", "first\nsecond")
        edited = USER_PLUGIN.replace("first", "other")  # the same size
        assert await after(lambda: plugin.write_text(edited)) == (
            "other\nsecond",
            False,
        )
        gone = ("unknown plugin: mine", True)
        assert await after(plugin.unlink) == gone
        assert await after(lambda: plugin.write_text("oops(")) == gone
        assert await after(lambda: plugin.write_text(USER_PLUGIN)) == (
            "first\nsecond",
            False,
        )

    run_app(make_app(with_panels(full_log, "['mine']")), body)


# AC 9
def test_failed_reload_keeps_the_last_good_log(tui_log, monkeypatch):
    import ox.tui

    async def body(app, pilot):
        await pilot.press("0")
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
        assert app.query_one(SessionList).highlighted == 0

        monkeypatch.setattr(ox.tui, "load_log", load_log)
        await app.reload()
        await pilot.pause()
        assert status(app) == ""

    run_app(make_app(tui_log), body)


# AC 10
def test_reload_keeps_the_highlighted_session(tui_log):
    async def body(app, pilot):
        await pilot.press("0", "down", "down")
        await pilot.pause()
        assert app.selected_session().date.isoformat() == "2026-11-08"
        assert app.selected_session().name == "upper"

        append(tui_log, "\n2026-10-01 T row: 50kg 3x10\n")
        await app.check_for_changes()
        await pilot.pause()
        assert app.selected_session().name == "upper"
        assert app.selected_session().date.isoformat() == "2026-11-08"
        assert app.query_one(SessionList).highlighted == 2

        append(tui_log, "\n2026-11-25 T row: 50kg 3x10\n")
        await app.check_for_changes()
        await pilot.pause()
        assert app.selected_session().name == "upper"
        assert app.query_one(SessionList).highlighted == 3
        assert pane_title(app) == "2026-11-08 upper"

    run_app(make_app(tui_log), body)


def test_reload_falls_back_to_the_same_position(tui_log):
    async def body(app, pilot):
        await pilot.press("0", "end")
        await pilot.pause()
        tui_log.write_text(LOG.replace("date: 2026-11-01", "date: 2026-11-02"))
        os.utime(tui_log, ns=(0, tui_log.stat().st_mtime_ns + 1_000_000_000))
        await app.check_for_changes()
        await pilot.pause()
        assert app.query_one(SessionList).highlighted == 4
        assert app.selected_session().date.isoformat() == "2026-11-02"

    run_app(make_app(tui_log), body)


ONE_ERROR = "1 error: parts of the log are left out."


# AC 11
def test_parse_errors_in_the_status_line(tmp_path):
    path = tmp_path / "log.ox"
    path.write_text("2026-01-01 T squat: 100kg 5x5\nthis is not ox\n")

    async def body(app, pilot):
        assert status(app) == f"{ONE_ERROR} Run 'ox {path} lint'."
        assert len(list_items(app)) == 1

    run_app(make_app(path), body)


# default-log AC 16
def test_parse_error_hint_keeps_the_dot_slash(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    Path("training.txt").write_text("nonsense line\n")

    async def body(app, pilot):
        assert "Run 'ox ./training.txt lint'." in status(app)

    run_app(make_app(Path("./training.txt")), body)


# AC 16
def test_read_only(tui_log):
    files = [tui_log, tui_log.parent / "more.ox"]
    before = [(f.read_bytes(), f.stat().st_mtime_ns) for f in files]
    app = make_app(tui_log)

    async def body(app, pilot):
        await pilot.press("0", "j", "j", "j", "end", "escape", "2", "J", "tab", "K")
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
def test_e_opens_the_included_session(tui_log, monkeypatch):
    fake = FakeEditor()
    app = editor_app(tui_log, monkeypatch, fake, EDITOR="vim -u NONE")

    async def body(app, pilot):
        await pilot.press("0", "down", "down", "down")
        await pilot.pause()
        assert app.selected_session().name == "lower"
        await pilot.press("e")
        await pilot.pause()
        include = str((tui_log.parent / "more.ox").resolve())
        assert fake.calls == [["vim", "-u", "NONE", "+3", include]]

    run_app(app, body)


# panels AC 14
def test_visual_wins_and_a_panel_opens_the_log(tui_log, monkeypatch):
    fake = FakeEditor()
    app = editor_app(tui_log, monkeypatch, fake, EDITOR="vi", VISUAL="nano")

    async def body(app, pilot):
        await pilot.press("0", "1", "e")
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


def footer(app: OxApp) -> list[tuple[str, str]]:
    return [(k.key_display, k.description) for k in app.query("FooterKey")]


OTHER_KEYS = [("0", "sessions"), ("J/K", "scroll"), ("e", "edit"), ("q", "quit")]


# panels, decision 14
@pytest.mark.parametrize(
    "panels, first",
    [
        ("[]", []),
        ("['mix']", [("1", "panel")]),
        ("['mix', 'srpe']", [("1-2", "panel")]),
        (str(["mix"] * 10), [("1-9", "panel")]),
    ],
)
def test_footer_shows_the_range_of_panels(full_log, panels, first):
    async def body(app, pilot):
        assert footer(app) == first + OTHER_KEYS

    run_app(make_app(with_panels(full_log, panels)), body)


def test_footer_follows_a_reload(full_log):
    async def body(app, pilot):
        assert footer(app) == [("1-4", "panel")] + OTHER_KEYS
        with_panels(full_log, "['mix', 'srpe']")
        await app.reload()
        expected = [("1-2", "panel")] + OTHER_KEYS
        for _ in range(40):  # the footer redraws itself some time after
            if footer(app) == expected:
                break
            await pilot.pause(0.05)
        assert footer(app) == expected
        await pilot.press("2", "1")
        await pilot.pause()
        assert selected_boxes(app) == ["1 mix"]

    run_app(make_app(full_log), body)


# --- The left column and the selection (docs/work/tui-panels.md) ---

FULL = """\
@plugin "mix" "{'categories': {'legs': ['squat'], 'cardio': ['run']}}"

2026-10-10 W 184.8lb
2026-10-24 W 185.2lb

@session
date: 2026-10-08
name: a
srpe: 5 PT60M
squat: 100kg 5x5
run: 5km
@end

@session
date: 2026-10-14
name: a
srpe: 5 PT60M
squat: 100kg 5x5
@end

@session
date: 2026-10-30
name: b [x]
srpe: 5 PT40M
run: 5km
@end
"""
# Load: 5 × 40 on 10-30; the full weeks from Sunday 10-11 are 300 and 0 (the week of
# 10-25 is still running), so 150 on average.
# Movements: squat's days are in two weeks in a row, the last 17 days ago.
# Mix: legs 150 + 300 and cardio 150 + 200 of 800 AU, 56.25 and 43.75%.
# Weight: 0.4 lb in 14 days.
FULL_BOXES = [
    ("1 Load", "200 last 7 days\n150 8-week average"),
    ("2 Movements", "squat 17 days"),
    ("3 Mix", "legs 56%, cardio 44%"),
    ("4 Weight", "185.2 lb latest\n+0.2 lb per week"),
]


@pytest.fixture
def full_log(tmp_path) -> Path:
    path = tmp_path / "full.ox"
    path.write_text(FULL)
    return path


def with_panels(path: Path, panels: str) -> Path:
    """Add a `summary` config with these panels to the log."""
    text = path.read_text()
    path.write_text(f'@plugin "summary" "{{\'panels\': {panels}}}"\n{text}')
    return path


def test_column_width():
    assert [column_width(w) for w in (80, 99, 100, 200)] == [28, 28, 36, 36]


@pytest.mark.parametrize(
    "height, count, expected",
    [(22, 4, False), (21, 4, True), (22, 5, True), (38, 8, False), (10, 0, False)],
)
def test_collapsed(height, count, expected):
    """Four rows for each panel and six for the sessions list have to fit."""
    assert collapsed(height, count) is expected


# panels AC 10
def test_start_shows_the_default_panels(full_log):
    async def body(app, pilot):
        assert boxes(app) == FULL_BOXES
        assert selected_boxes(app) == ["1 Load"]
        assert pane_title(app) == "Load"
        text = pane_text(app)
        assert ["last 7 days", "200", "from 2026-10-25"] in cells(text)
        assert "row(s)" not in text
        assert title(app.query_one("#lower")) == "srpe -o plot --latest 6m"
        assert "█" in lower_text(app)
        assert len(list_items(app)) == 3

    run_app(make_app(full_log), body)


# panels AC 11
def test_configured_panels(tui_log):
    async def body(app, pilot):
        assert [title for title, _ in boxes(app)] == ["1 progress -n 3", "2 nosuch -x"]
        assert boxes(app)[1][1] == "unknown plugin: nosuch"
        await pilot.press("2")
        await pilot.pause()
        assert pane_title(app) == "nosuch -x"
        assert pane_text(app) == "unknown plugin: nosuch\n"
        assert app.is_running

    run_app(make_app(tui_log), body)


USER_PLUGIN = """\
from ox.plugins import TextResult


def register():
    return {
        "name": "mine",
        "fn": lambda ctx: TextResult("first\\n\\nsecond\\nthird"),
        "description": "",
        "params": [],
    }
"""


def test_a_user_plugin_without_a_brief(full_log):
    (full_log.parent / "mine.py").write_text(USER_PLUGIN)
    full_log.write_text('@plugin "mine.py"\n' + full_log.read_text())

    async def body(app, pilot):
        assert boxes(app) == [
            ("1 movements -m '[rs]*'", "squat 17 days"),
            ("2 mine", "first\nsecond"),
        ]
        await pilot.press("2")
        await pilot.pause()
        assert pane_text(app).split() == ["first", "second", "third"]

    panels = "['movements -m \\'[rs]*\\'', 'mine']"
    run_app(make_app(with_panels(full_log, panels)), body)


def test_no_panels_opens_on_the_newest_session(full_log):
    async def body(app, pilot):
        assert boxes(app) == []
        assert selected_boxes(app) == ["0 Sessions"]
        assert pane_title(app) == "2026-10-30 b [x]"
        await pilot.press("j", "escape")
        await pilot.pause()
        assert selected_boxes(app) == ["0 Sessions"]
        assert pane_title(app) == "2026-10-14 a"

    run_app(make_app(with_panels(full_log, "[]")), body)


def test_empty_log_opens_on_the_sessions_list(tmp_path):
    path = tmp_path / "empty.ox"
    path.write_text("")

    async def body(app, pilot):
        await pilot.press("0", "j", "end", "pagedown", "J", "1", "escape")
        await pilot.pause()
        assert selected_boxes(app) == ["0 Sessions"]
        assert pane_text(app) == "No sessions.\n"

    run_app(make_app(path), body)


# panels AC 12
def test_selection_keys(full_log):
    async def after(app, pilot, *keys) -> tuple[list[str], str]:
        await pilot.press(*keys)
        await pilot.pause()
        return selected_boxes(app), pane_title(app)

    async def body(app, pilot):
        for n, name in enumerate(["Load", "Movements", "Mix", "Weight"], start=1):
            assert await after(app, pilot, str(n)) == ([f"{n} {name}"], name)
        assert await after(app, pilot, "9") == (["4 Weight"], "Weight")
        # The list's keys do nothing while a panel is selected
        assert (await after(app, pilot, "j", "down", "end"))[1] == "Weight"

        sessions = ["0 Sessions"]
        assert await after(app, pilot, "tab") == (sessions, "2026-10-30 b [x]")
        assert await after(app, pilot, "tab") == (["1 Load"], "Load")
        assert await after(app, pilot, "shift+tab") == (sessions, "2026-10-30 b [x]")
        assert await after(app, pilot, "shift+tab") == (["4 Weight"], "Weight")

        assert await after(app, pilot, "0", "j") == (sessions, "2026-10-14 a")
        assert await after(app, pilot, "down") == (sessions, "2026-10-08 a")
        assert await after(app, pilot, "k") == (sessions, "2026-10-14 a")
        assert await after(app, pilot, "up") == (sessions, "2026-10-30 b [x]")
        assert await after(app, pilot, "end") == (sessions, "2026-10-08 a")
        assert await after(app, pilot, "home", "j") == (sessions, "2026-10-14 a")
        assert await after(app, pilot, "escape") == (["1 Load"], "Load")
        assert await after(app, pilot, "0") == (sessions, "2026-10-14 a")

    run_app(make_app(full_log), body)


def test_clicks_select(full_log):
    async def body(app, pilot):
        await pilot.click(app.query(PanelBox)[2])
        await pilot.pause()
        assert (selected_boxes(app), pane_title(app)) == (["3 Mix"], "Mix")
        await pilot.click(SessionList, offset=(2, 1))
        await pilot.pause()
        assert selected_boxes(app) == ["0 Sessions"]
        assert pane_title(app) == "2026-10-14 a"

    run_app(make_app(full_log), body)


def test_selection_survives_the_terminal_losing_focus(full_log):
    async def body(app, pilot):
        await pilot.press("0", "j")
        app.post_message(events.AppBlur())
        await pilot.pause()
        assert selected_boxes(app) == ["0 Sessions"]
        app.post_message(events.AppFocus())
        await pilot.press("j")
        await pilot.pause()
        assert pane_title(app) == "2026-10-08 a"

    run_app(make_app(full_log), body)


# panels AC 17
def test_80_by_24(full_log):
    async def body(app, pilot):
        assert app.query_one("#column").size.width == 28
        assert [b.outer_size.height for b in app.query(PanelBox)] == [4] * 4
        assert app.query_one("#sessions-box").outer_size.height == 6
        assert boxes(app) == FULL_BOXES
        top = next(line for line in screen_lines(app) if "┌" in line)
        assert top.rstrip(" │").endswith("┐")

    run_app(make_app(full_log), body, size=(80, 24))


SIX = "['movements', 'mix', 'progress', 'weighin', 'srpe', 'srpe -o load']"


def test_80_by_24_with_six_panels(full_log):
    async def body(app, pilot):
        def heights():
            return [b.outer_size.height for b in app.query(PanelBox)]

        assert heights() == [4, 1, 1, 1, 1, 1]
        assert app.query_one("#sessions-box").outer_size.height == 13
        await pilot.press("6")
        await pilot.pause()
        assert heights() == [1, 1, 1, 1, 1, 4]
        await pilot.press("0")
        await pilot.pause()
        assert heights() == [1] * 6

    run_app(make_app(with_panels(full_log, SIX)), body, size=(80, 24))


def test_more_panels_than_rows(full_log):
    """The column scrolls to the selected panel; one past the ninth has no number."""

    async def body(app, pilot):
        assert boxes(app)[8][0] == "9 movements -n 9"
        assert boxes(app)[9][0] == "movements -n 10"
        await pilot.press("shift+tab", "shift+tab")
        await pilot.pause()
        assert pane_title(app) == "movements -n 30"
        assert app.query_one("#sessions-box").outer_size.height == 6
        container, last = app.query_one("#panels"), app.query(PanelBox)[29]
        assert container.region.contains_region(last.region)

    panels = str([f"movements -n {i}" for i in range(1, 31)])
    run_app(make_app(with_panels(full_log, panels)), body, size=(80, 24))


# panels AC 19
def test_reload_keeps_the_selected_panel_by_its_command(full_log):
    async def reload_with(app, pilot, text):
        full_log.write_text(text)
        await app.reload()
        await pilot.pause()
        return selected_boxes(app), pane_title(app)

    original = full_log.read_text()

    async def body(app, pilot):
        await pilot.press("4")
        no_mix = original[original.index("\n") :]  # without mix's config
        assert await reload_with(app, pilot, no_mix) == (["3 Weight"], "Weight")
        no_weight = "\n".join(
            line for line in original.splitlines() if " W " not in line
        )
        assert await reload_with(app, pilot, no_weight) == (["1 Load"], "Load")
        empty = await reload_with(app, pilot, "")
        assert empty == (["0 Sessions"], "Sessions")
        assert boxes(app) == []

    run_app(make_app(full_log), body)


def test_reload_with_a_command_there_twice_keeps_the_position(full_log):
    async def body(app, pilot):
        await pilot.press("3")
        await app.reload()
        await pilot.pause()
        assert selected_boxes(app) == ["3 mix"]

    run_app(make_app(with_panels(full_log, "['mix', 'srpe', 'mix']")), body)


def test_reload_updates_the_briefs(full_log):
    async def body(app, pilot):
        append(full_log, "\n2026-10-30 T squat: 100kg 5x5\n")
        await app.check_for_changes()
        await pilot.pause()
        assert boxes(app)[1] == ("2 Movements", "nothing overdue")

    run_app(make_app(full_log), body)


def test_failed_reload_keeps_every_panel(full_log, monkeypatch):
    import ox.tui

    async def body(app, pilot):
        def boom(file):
            raise OSError("disk on fire")

        monkeypatch.setattr(ox.tui, "load_log", boom)
        await app.reload()
        await pilot.press("4")
        await pilot.pause()
        assert boxes(app) == FULL_BOXES
        assert "185.2" in pane_text(app)

    run_app(make_app(full_log), body)


# --- The split main pane ---


def test_plot_width():
    # Terminal, less the column, the border and the scrollbar; never over 60
    assert [plot_width(w) for w in (40, 80, 91, 99, 100, 200)] == [
        30,
        49,
        60,
        60,
        60,
        60,
    ]


@pytest.mark.parametrize(
    "upper, lower, expected",
    [
        (10, 20, (10, 30)),  # both fit: the lower gets the rest
        (10, 60, (10, 30)),  # only the lower is too tall
        (60, 10, (30, 10)),  # only the upper is
        (60, 60, (20, 20)),  # both are: half each
        (25, 18, (22, 18)),  # just over: the lower's content still fits
    ],
)
def test_split(upper, lower, expected):
    assert split(40, upper, lower) == expected


def test_split_fills_the_height(full_log):
    async def body(app, pilot):
        assert sum(heights(app)) == 38
        await pilot.press("2")
        await pilot.pause()
        assert lower_text(app) is None
        assert heights(app)[0] == 38

    run_app(make_app(full_log), body)


# panels AC 13
@pytest.mark.parametrize("start", ["1", "0"])
def test_j_and_k_scroll_both_parts_as_one_page(tmp_path, start):
    movements = "".join(f'm{i}: BW 1x5 "note {i}"\n' for i in range(30))
    path = tmp_path / "log.ox"
    path.write_text(
        "@plugin \"summary\" \"{'panels': [['movements', 'movements -n 25']]}\"\n"
        f"@session\ndate: 2026-10-30\nname: long\n{movements}@end\n"
    )

    async def body(app, pilot):
        await pilot.press(start)
        await pilot.pause()
        assert heights(app) == (19, 19)
        ends = tuple(app.query_one(p).max_scroll_y for p in ("#upper", "#lower"))
        assert min(ends) > 3
        # Three lines a press, those left over at the end going to the lower part
        total = 0
        while total < sum(ends):
            await pilot.press("J")
            await pilot.pause()
            total = min(total + 3, sum(ends))
            upper = min(total, ends[0])
            assert scrolls(app) == (upper, total - upper)
        await pilot.press("J")
        assert scrolls(app) == ends
        while total > 0:
            await pilot.press("K")
            await pilot.pause()
            total = max(total - 3, 0)
            lower = max(0, ends[1] - (sum(ends) - total))
            assert scrolls(app) == (total - lower, lower)

    run_app(make_app(path), body)


def test_a_new_selection_starts_at_the_top(full_log):
    async def body(app, pilot):
        await pilot.press("4", "J", "J")
        await pilot.pause()
        assert sum(scrolls(app)) > 0
        kept = scrolls(app)
        await app.reload()
        await pilot.pause()
        assert scrolls(app) == kept  # the same panel after a reload
        await pilot.press("1")
        await pilot.pause()
        assert scrolls(app) == (0, 0)

    run_app(make_app(full_log), body, size=(80, 24))


# panels AC 16
def test_notes_in_the_lower_pane(full_log):
    text = full_log.read_text().replace("name: b [x]", 'name: b [x]\nnote: "slow"')
    full_log.write_text(text + '\n2026-10-30 note "rain"\n')

    async def body(app, pilot):
        await pilot.press("0")
        await pilot.pause()
        assert title(app.query_one("#lower")) == "Notes"
        assert lower_text(app) == "slow\nrain\n"
        await pilot.press("j")
        await pilot.pause()
        assert lower_text(app) is None

    run_app(make_app(full_log), body)


# panels AC 18
def test_resize_redraws_the_plots(full_log):
    def plot_columns(app) -> int:
        return max(len(line) for line in lower_text(app).splitlines())

    async def body(app, pilot):
        await pilot.press("4")
        await pilot.pause()
        assert plot_columns(app) == 60
        await pilot.resize_terminal(80, 24)
        await pilot.pause()
        assert plot_columns(app) == 49
        assert (selected_boxes(app), pane_title(app)) == (["4 Weight"], "Weight")
        assert app.query_one("#column").size.width == 28
        assert sum(heights(app)) == 22

    run_app(make_app(full_log), body)


# panels AC 19, and docs/work/log-loading.md AC 12
def test_failed_reload_then_a_resize_changes_nothing(full_log):
    """The old log's own plugin still runs."""
    (full_log.parent / "mine.py").write_text(USER_PLUGIN)
    good = '@plugin "mine.py"\n' + full_log.read_text()
    full_log.write_text(good)
    with_panels(full_log, "['mine', 'weighin']")

    async def body(app, pilot):
        before = boxes(app)
        assert before[0] == ("1 mine", "first\nsecond")
        full_log.write_bytes(b"\xff")  # not UTF-8, and no @plugin line
        await app.reload()
        await pilot.pause()
        assert status(app).startswith("reload failed: ")
        await pilot.resize_terminal(80, 24)
        await pilot.press("2", "1")
        await pilot.pause()
        assert boxes(app) == before
        assert pane_text(app).split() == ["first", "second", "third"]

    run_app(make_app(full_log), body)


# panels AC 25
def test_old_data_says_so(tmp_path):
    path = tmp_path / "old.ox"
    path.write_text(
        "@plugin \"mix\" \"{'categories': {'legs': ['squat']}}\"\n\n"
        "2026-07-01 W 186lb\n2026-07-12 W 185.2lb\n\n"
        "@session\ndate: 2026-04-20\nsrpe: 5 PT60M\nsquat: 100kg 5x5\n@end\n\n"
        "@session\ndate: 2026-04-30\nsrpe: 5 PT60M\nsquat: 100kg 5x5\n@end\n"
    )

    async def body(app, pilot):
        briefs = dict(boxes(app))
        assert briefs["3 Mix"] == "legs 100%\nnone in last 8 weeks"
        assert briefs["4 Weight"] == "185.2 lb on 2026-07-12\nnone in last 3 months"
        assert ["last 7 days", "0", "from 2026-10-25"] in cells(pane_text(app))
        assert "█" in lower_text(app)
        assert "2026-04-" in lower_text(app)  # which weeks have labels varies (#18)
        await pilot.press("4")
        await pilot.pause()
        assert pane_text(app).splitlines()[-1] == (
            "no weigh-ins in the last 3 months; showing the 3 months to 2026-07-12"
        )

    run_app(make_app(path), body)


# panels AC 20
def test_config_warnings_in_the_status_line(tmp_path):
    path = tmp_path / "log.ox"
    typo = "@plugin \"summary\" \"{'panel': ['mix']}\"\n"
    warning = "summary config: unknown key 'panel'; ignored"

    async def body(app, pilot):
        assert status(app) == warning
        # After the issues
        path.write_text(typo + "this is not ox\n")
        await app.reload()
        assert status(app) == f"{ONE_ERROR} Run 'ox {path} lint'. · {warning}"
        path.write_text("")
        await app.reload()
        assert status(app) == ""

    path.write_text(typo)
    run_app(make_app(path), body)


def test_failed_reload_hides_the_warnings(tmp_path, monkeypatch):
    import ox.tui

    path = tmp_path / "log.ox"
    path.write_text("@plugin \"summary\" \"{'panel': ['mix']}\"\n")

    async def body(app, pilot):
        def boom(file):
            raise OSError("disk on fire")

        monkeypatch.setattr(ox.tui, "load_log", boom)
        await app.reload()
        assert status(app).startswith("reload failed: disk on fire")

    run_app(make_app(path), body)


def test_overdue_drops_a_column_in_a_narrow_pane(tmp_path):
    path = tmp_path / "log.ox"
    path.write_text(
        "2026-10-07 T squat-zercher: 60kg 5x5\n2026-10-14 T squat-zercher: 60kg 5x5\n"
    )

    async def body(app, pilot):
        wide = "\n".join(screen_lines(app))
        assert "days 3m" in wide
        await pilot.resize_terminal(80, 24)
        await pilot.pause()
        narrow = "\n".join(screen_lines(app))
        assert "days 3m" not in narrow
        assert "squat-zercher" in narrow.split("Movements")[2]
        assert "2026-10-14" in narrow

    run_app(make_app(path), body)
