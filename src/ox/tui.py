"""`ox [FILE] tui`: a full-screen interface for browsing the log, like lazygit.

A left column holds the log's panels, each showing its brief, above the
sessions list, newest first. Either one panel or the sessions list is selected,
and the main pane shows that panel's full result, or the highlighted session.
The app reads the log and never writes it.
"""

import os
import sqlite3
import subprocess
from datetime import date, datetime
from pathlib import Path

from rich.console import Group
from rich.text import Text
from textual import events
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Footer, Label, ListItem, ListView, Static

from ox.builtins.summary import PanelPair, tui_panels
from ox.cli import err_console, load_log
from ox.config import log_argument
from ox.data import TrainingLog, TrainingSession
from ox.editor import editor_command
from ox.plugins import PluginContext
from ox.render import brief_renderable, full_renderable
from ox.session_view import notes_renderable, session_renderable

PANEL_ROWS = 4  # a panel's border and two lines
MIN_SESSIONS_ROWS = 6
BELOW_ROWS = 2  # the status line and the footer
PANEL_FRAME = 4  # columns of border and padding around a brief


def column_width(width: int) -> int:
    """The left column's width in a terminal `width` columns wide."""
    return 36 if width >= 100 else 28


def collapsed(height: int, count: int) -> bool:
    """Whether `count` panels in a column `height` rows high leave the sessions
    list too little room, so that the unselected ones shrink to their title."""
    return count * PANEL_ROWS + MIN_SESSIONS_ROWS > height


def ordered_sessions(log: TrainingLog) -> list[TrainingSession]:
    """Every session, newest first; same-date sessions in reverse load order."""
    indexed = sorted(
        enumerate(log.sessions), key=lambda p: (p[1].date, p[0]), reverse=True
    )
    return [s for _, s in indexed]


def session_label(s: TrainingSession) -> Text:
    """One list line: the date, the name (or the movement names, dim), `planned`."""
    text = Text(no_wrap=True, overflow="ellipsis")
    text.append(s.date.isoformat())
    text.append(" ")
    if s.name is not None:
        text.append(s.name)
    else:
        text.append(", ".join(m.name for m in s.movements), style="dim")
    if not s.completed:
        text.append(" ")
        text.append("planned", style="yellow")
    return text


class PanelBox(Static):
    """A small panel in the left column. The app selects it when it's clicked."""

    def __init__(self, index: int):
        super().__init__()
        self.index = index

    def show(self, panel: PanelPair, width: int) -> None:
        """Show the panel's title and its brief, laid out for `width` columns."""
        number = f"{self.index + 1} " if self.index < 9 else ""
        self.border_title = Text(number + panel.title)
        self.update(brief_renderable(panel.first, width))

    def on_click(self) -> None:
        self.app.select(self.index)

    def on_resize(self) -> None:
        # Selecting a panel can make it taller, which is known only after the layout
        if self.has_class("-selected"):
            self.scroll_visible(animate=False)


class SessionsBox(Vertical):
    """The sessions list's box. A click anywhere in it selects the list."""

    def on_click(self) -> None:
        self.app.select(None)


class SessionItem(ListItem):
    """A list line that knows its session."""

    def __init__(self, session: TrainingSession):
        self.session = session
        self.label = session_label(session)
        super().__init__(Label(self.label))


class SessionList(ListView):
    """The sessions list."""

    BINDINGS = [
        Binding("k", "cursor_up", show=False),
        Binding("j", "cursor_down", show=False),
        Binding("home", "first", show=False),
        Binding("end", "last", show=False),
        Binding("pageup", "page(-1)", show=False),
        Binding("pagedown", "page(1)", show=False),
    ]

    @property
    def session(self) -> TrainingSession | None:
        """The highlighted session, or None."""
        item = self.highlighted_child
        return item.session if isinstance(item, SessionItem) else None

    def action_first(self) -> None:
        if len(self):
            self.index = 0

    def action_last(self) -> None:
        if len(self):
            self.index = len(self) - 1

    def action_page(self, direction: int) -> None:
        if not len(self):
            return
        step = max(1, self.scrollable_content_region.height - 1)
        self.index = min(len(self) - 1, max(0, (self.index or 0) + direction * step))


class Pane(VerticalScroll, can_focus=False):
    """One bordered part of the main pane. `J` and `K` scroll it, so it takes no
    focus."""

    def compose(self) -> ComposeResult:
        yield Static()

    def show(self, title: str, body) -> None:
        self.border_title = Text(title)
        self.body = body
        self.query_one(Static).update(body)

    def scroll_by(self, lines: int) -> int:
        """Scroll as far as there is to go; return the lines left over."""
        old = round(self.scroll_y)
        new = min(max(old + lines, 0), self.max_scroll_y)
        self.scroll_to(y=new, animate=False, immediate=True)
        return lines - (new - old)

    def to_top(self) -> None:
        self.scroll_to(y=0, animate=False, immediate=True)


class OxApp(App):
    """The TUI on one loaded log.

    `selection` is the selected panel's index, or None for the sessions list.
    Focus follows it and never sets it, because Textual drops the focus when the
    terminal loses its own.
    """

    TITLE = "ox"
    ENABLE_COMMAND_PALETTE = False
    AUTO_FOCUS = None
    CSS = f"""
    #panels {{
        height: auto;
        scrollbar-size-vertical: 0;
    }}
    PanelBox {{
        height: {PANEL_ROWS};
        padding: 0 1;
        border: round $secondary;
        border-title-color: $text;
    }}
    PanelBox.-collapsed {{
        height: 1;
        border: none;
        border-top: round $secondary;
    }}
    #sessions-box {{
        height: 1fr;
        min-height: {MIN_SESSIONS_ROWS};
        border: round $secondary;
        border-title-color: $text;
    }}
    PanelBox.-selected, #sessions-box.-selected {{
        border: round $accent;
        border-title-style: bold;
    }}
    #sessions {{
        height: auto;
        max-height: 100%;
    }}
    #sessions Label {{
        width: 100%;
        text-wrap: nowrap;
        text-overflow: ellipsis;
    }}
    Pane {{
        border: round $secondary;
        border-title-color: $text;
        scrollbar-size-vertical: 1;
        scrollbar-gutter: stable;
    }}
    #empty {{
        color: $text-muted;
        padding: 0 1;
    }}
    #status {{
        height: 1;
        padding: 0 1;
    }}
    """
    BINDINGS = [
        Binding("0", "select_sessions", "sessions"),
        Binding("J", "scroll_main(1)", "scroll", key_display="J/K"),
        Binding("K", "scroll_main(-1)", show=False),
        Binding("e", "edit", "edit"),
        Binding("q", "quit_app", "quit"),
        Binding("escape", "select_first", show=False),
        # Priority, or Textual would move its own focus
        Binding("tab", "cycle(1)", show=False, priority=True),
        Binding("shift+tab", "cycle(-1)", show=False, priority=True),
        *(Binding(str(n), f"select_panel({n})", show=False) for n in range(1, 10)),
    ]

    poll_interval = 1.0
    """Seconds between checks of the log's files for changes."""

    SCROLL_LINES = 3

    def __init__(
        self,
        file: Path,
        log: TrainingLog,
        db: sqlite3.Connection,
        ctx: PluginContext,
        today: date | None = None,
    ):
        """`today` is passed to the panels' plugins (for tests)."""
        super().__init__()
        self.file = file
        self.ox_log, self.db, self.ctx = log, db, ctx
        self.today = today
        self.root = file.resolve().parent
        self.panels: list[PanelPair] = []
        self.selection: int | None = None
        self.shown: PanelPair | TrainingSession | None = None
        self.load_count = 0
        self.reload_error: str | None = None
        self.message: str | None = None
        self.loaded_at = datetime.now()
        self.mtimes = file_times(log.files)

    def compose(self) -> ComposeResult:
        with Horizontal():
            with Vertical(id="column"):
                yield VerticalScroll(id="panels", can_focus=False)
                items = [SessionItem(s) for s in ordered_sessions(self.ox_log)]
                box = SessionsBox(id="sessions-box")
                box.border_title = "0 Sessions"
                with box:
                    yield SessionList(*items, id="sessions", initial_index=None)
                    empty = Static("No sessions.", id="empty")
                    empty.display = not items
                    yield empty
            yield Pane(id="main")
        yield Static(id="status")
        yield Footer()

    async def on_mount(self) -> None:
        self.run_panels()
        await self.show_panels()
        self.select(0 if self.panels else None)
        self.update_status()
        self.set_interval(self.poll_interval, self.check_for_changes)

    async def on_resize(self) -> None:
        if self.is_mounted:
            await self.show_panels()

    # The panels

    def run_panels(self) -> None:
        """Run every panel's commands on the loaded log."""
        self.panels, _warnings = tui_panels(self.ctx, self.today)

    async def show_panels(self) -> None:
        """Fill the left column with a box for each panel, sized for the terminal."""
        width = column_width(self.size.width)
        self.query_one("#column").styles.width = width
        container = self.query_one("#panels")
        boxes = list(container.query(PanelBox))
        for box in boxes[len(self.panels) :]:
            await box.remove()
        new = [PanelBox(i) for i in range(len(boxes), len(self.panels))]
        if new:
            await container.mount_all(new)
        for box, panel in zip(container.query(PanelBox), self.panels):
            box.show(panel, width - PANEL_FRAME)
        self.mark_selection()

    def mark_selection(self) -> None:
        """Highlight the selected box, and shrink the others if room is short."""
        rows = self.size.height - BELOW_ROWS
        shrink = collapsed(rows, len(self.panels))
        container = self.query_one("#panels")
        container.styles.max_height = max(1, rows - MIN_SESSIONS_ROWS)
        for box in container.query(PanelBox):
            selected = box.index == self.selection
            box.set_class(selected, "-selected")
            box.set_class(shrink and not selected, "-collapsed")
            if selected:
                self.call_after_refresh(box.scroll_visible, animate=False)
        sessions = self.query_one("#sessions-box")
        sessions.set_class(self.selection is None, "-selected")

    # The selection

    def select(self, index: int | None) -> None:
        """Select a panel by its index, or the sessions list with None."""
        self.selection = index
        sessions = self.query_one(SessionList)
        if index is None:
            if sessions.index is None and len(sessions):
                sessions.index = 0
            self.set_focus(sessions)
        else:
            self.set_focus(None)
        self.mark_selection()
        self.show_selection()

    def selected_session(self) -> TrainingSession | None:
        """The highlighted session while the sessions list is selected."""
        if self.selection is not None:
            return None
        return self.query_one(SessionList).session

    def show_selection(self, keep_scroll: bool = False) -> None:
        """Show whatever is selected in the main pane, from its top.

        Does nothing if it's already there, so it can follow any message.

        Args:
            keep_scroll: Leave the scroll position, because this is the same
                panel or session after a reload
        """
        if self.selection is not None:
            target = self.panels[self.selection]
        else:
            target = self.selected_session()
        if target is not None and target is self.shown:
            return
        self.shown = target
        main = self.query_one("#main", Pane)
        if isinstance(target, PanelPair):
            main.show(target.title, full_renderable(target.first))
        elif target is not None:
            title = f"{target.date.isoformat()} {target.name or '(no name)'}"
            body = session_renderable(self.ox_log, target, self.root)
            notes = notes_renderable(self.ox_log, target)
            main.show(title, Group(body, Text(""), notes) if notes else body)
        else:
            main.show("Sessions", Text("No sessions.", style="dim"))
        if not keep_scroll:
            main.to_top()

    def on_list_view_highlighted(self) -> None:
        if self.selection is None:
            self.show_selection()

    def action_select_panel(self, number: int) -> None:
        if number <= len(self.panels):
            self.select(number - 1)

    def action_select_sessions(self) -> None:
        self.select(None)

    def action_select_first(self) -> None:
        self.select(0 if self.panels else None)

    def action_cycle(self, step: int) -> None:
        """Select the next or previous box in screen order, the sessions list last."""
        count = len(self.panels)
        position = count if self.selection is None else self.selection
        position = (position + step) % (count + 1)
        self.select(None if position == count else position)

    def action_scroll_main(self, direction: int) -> None:
        self.query_one("#main", Pane).scroll_by(direction * self.SCROLL_LINES)

    # Reloading

    async def check_for_changes(self) -> None:
        """Reload if a file the log was read from changed or went missing."""
        if file_times(self.mtimes) != self.mtimes:
            await self.reload()

    async def reload(self) -> None:
        """Load the log again, keeping the selection and the place in the list.

        On an error the last good log stays on screen and the status line
        says why. The times are recorded either way, so a failed reload isn't
        retried until a file changes again.
        """
        self.load_count += 1
        try:
            log, db, ctx = load_log(self.file)
        except Exception as e:
            self.mtimes = file_times(self.mtimes)
            self.reload_error = str(e) or type(e).__name__
            self.update_status()
            return
        self.db.close()
        self.ox_log, self.db, self.ctx = log, db, ctx
        self.mtimes = file_times(log.files)
        self.reload_error = None
        self.loaded_at = datetime.now()

        same_session = await self.replace_sessions()
        old = self.panels[self.selection] if self.selection is not None else None
        self.run_panels()
        same_panel = False
        if old is not None:
            self.selection, same_panel = self.find_panel(old, self.selection)
        await self.show_panels()
        if old is not None and self.selection is None:
            self.select(None)  # no panels are left
        else:
            self.show_selection(keep_scroll=same_session if old is None else same_panel)
        self.update_status()

    async def replace_sessions(self) -> bool:
        """Fill the list from the new log, keeping the highlighted session; return
        whether it's still there. If not, the highlight stays at its position."""
        sessions = self.query_one(SessionList)
        old, old_index = sessions.session, sessions.index
        ordered = ordered_sessions(self.ox_log)
        await sessions.clear()
        await sessions.extend(SessionItem(s) for s in ordered)
        self.query_one("#empty").display = not ordered
        if not ordered:
            return False
        if old is None:
            if self.selection is None:
                sessions.index = 0
            return False
        key = (old.file, old.date, old.name)
        for i, s in enumerate(ordered):
            if (s.file, s.date, s.name) == key:
                sessions.index = i
                return True
        sessions.index = min(old_index or 0, len(ordered) - 1)
        return False

    def find_panel(self, old: PanelPair, index: int) -> tuple[int | None, bool]:
        """Where the panel that was at `index` is now, and whether it's still there.

        By its command, the same position winning if it's there twice. If it's
        gone, the first panel; None with no panels.
        """
        matches = [i for i, p in enumerate(self.panels) if p.command == old.command]
        if matches:
            return (index if index in matches else matches[0]), True
        return (0 if self.panels else None), False

    async def on_event(self, event: events.Event) -> None:
        if isinstance(event, events.Key) and self.message is not None:
            self.message = None  # a message from `e` lasts until the next key
            self.update_status()
        await super().on_event(event)

    async def action_edit(self) -> None:
        """Open $VISUAL or $EDITOR at the highlighted session (a panel: the log
        at line 1), then reload."""
        session = self.selected_session()
        if session is not None and session.file is not None:
            file, line = session.file, session.line or 1
        else:
            file, line = self.file.resolve(), 1
        try:
            argv = editor_command(os.environ, file, line)
        except ValueError as e:
            self.message = f"couldn't read $VISUAL or $EDITOR: {e}"
            self.update_status()
            return
        if argv is None:
            self.message = "set $EDITOR (or $VISUAL) to edit"
            self.update_status()
            return
        try:
            code = self.run_editor(argv)
        except OSError as e:
            self.message = f"couldn't run {argv[0]}: {e}"
            self.update_status()
            return
        if code != 0:
            self.message = f"{argv[0]} exited with {code}"
        await self.reload()
        self.update_status()

    def run_editor(self, argv: list[str]) -> int:
        """Give the terminal to the editor until it exits; return its exit code.

        Tests replace this method: the headless driver can't suspend.
        """
        with self.suspend():
            return subprocess.run(argv).returncode

    def status_text(self) -> Text:
        """The most urgent message for the status line, or an empty line."""
        if self.reload_error is not None:
            at = self.loaded_at.strftime("%H:%M:%S")
            return Text(
                f"reload failed: {self.reload_error} (showing the log as of {at})",
                style="red",
            )
        if self.message is not None:
            return Text(self.message)
        if n := len(self.ox_log.diagnostics):
            return Text(
                f"{n} parse error(s): run 'ox {log_argument(self.file)} lint'",
                style="yellow",
            )
        return Text("")

    def update_status(self) -> None:
        self.query_one("#status", Static).update(self.status_text())

    def action_quit_app(self) -> None:
        self.exit(return_code=0)

    def on_unmount(self) -> None:
        self.db.close()


def file_times(paths) -> dict[Path, int | None]:
    """Each path's `st_mtime_ns`, or None for a file that's missing."""
    times = {}
    for path in paths:
        try:
            times[path] = path.stat().st_mtime_ns
        except OSError:
            times[path] = None
    return times


def run(file: Path) -> int:
    """Load the log and run the TUI on it; return the exit code."""
    try:
        log, db, ctx = load_log(file)
    except Exception as e:
        err_console.print(f"[red]✗[/red] Error loading file: {e}", style="red")
        return 1
    app = OxApp(file, log, db, ctx)
    app.run()
    return app.return_code or 0
