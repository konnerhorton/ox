"""`ox [FILE] tui`: a full-screen interface for browsing the log, like lazygit.

A left column holds the log's panels, each showing its brief, above the
sessions list, newest first. Either one panel or the sessions list is selected,
and the main pane shows that panel's full result, or the highlighted session. It
splits in two when the panel has a second command, or the session has notes.
The app reads the log and never writes it.
"""

import os
import sqlite3
import subprocess
from datetime import date, datetime
from pathlib import Path

from rich.console import RenderableType
from rich.text import Text
from textual import events
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Footer, OptionList, Static
from textual.widgets.option_list import Option

from ox import plot
from ox.builtins.summary import PanelPair, tui_panels
from ox.cli import err_console, load_log
from ox.config import log_argument
from ox.data import TrainingLog, TrainingSession
from ox.editor import editor_command
from ox.plugins import LOAD_WARNINGS, PLUGINS, USER_PLUGINS, PluginContext
from ox.render import brief_renderable, full_renderable
from ox.session_view import notes_renderable, session_renderable

PANEL_ROWS = 4  # a panel's border and two lines
MIN_SESSIONS_ROWS = 6
BELOW_ROWS = 2  # the status line and the footer
PANEL_FRAME = 4  # columns of border and padding around a brief
PANE_FRAME = 3  # columns of border and scrollbar around the main pane's content
PANE_BORDER = 2  # rows of border


def column_width(width: int) -> int:
    """The left column's width in a terminal `width` columns wide."""
    return 36 if width >= 100 else 28


def collapsed(height: int, count: int) -> bool:
    """Whether `count` panels in a column `height` rows high leave the sessions
    list too little room, so that the unselected ones shrink to their title."""
    return count * PANEL_ROWS + MIN_SESSIONS_ROWS > height


def plot_width(width: int) -> int:
    """How wide to draw plots, to fit the main pane without stretching them."""
    return max(30, min(60, width - column_width(width) - PANE_FRAME))


def split(height: int, upper: int, lower: int) -> tuple[int, int]:
    """The heights of the main pane's two parts, which fill `height` rows.

    The upper one is as tall as its content and the lower gets the rest. When
    they don't both fit, neither is squeezed below half unless its content is
    shorter. All heights include the borders.

    Args:
        height: The rows there are
        upper: The rows the upper part's content needs
        lower: The rows the lower part's content needs
    """
    top = min(upper, max(height // 2, height - lower))
    return top, height - top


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


class SessionItem(Option):
    """A list line that knows its session."""

    def __init__(self, session: TrainingSession):
        self.session = session
        self.label = session_label(session)
        super().__init__(self.label)


class SessionList(OptionList):
    """The sessions list. One widget draws every line: a widget for each session
    takes seconds to lay out on a long log."""

    BINDINGS = [
        Binding("k", "cursor_up", show=False),
        Binding("j", "cursor_down", show=False),
        Binding("pageup", "page(-1)", show=False),
        Binding("pagedown", "page(1)", show=False),
    ]

    def __init__(self, sessions: list[TrainingSession], id: str):
        super().__init__(*map(SessionItem, sessions), id=id, compact=True)
        self.highlighted = None  # OptionList starts on the first line

    @property
    def session(self) -> TrainingSession | None:
        """The highlighted session, or None."""
        item = self.highlighted_option
        return item.session if isinstance(item, SessionItem) else None

    def move(self, step: int) -> None:
        """Move the highlight by `step` lines, stopping at the ends."""
        if self.option_count:
            index = (self.highlighted or 0) + step
            self.highlighted = min(self.option_count - 1, max(0, index))

    # OptionList's own go round from one end to the other
    def action_cursor_up(self) -> None:
        self.move(-1)

    def action_cursor_down(self) -> None:
        self.move(1)

    def action_page(self, direction: int) -> None:
        self.move(direction * max(1, self.scrollable_content_region.height - 1))


class Pane(VerticalScroll, can_focus=False):
    """One bordered part of the main pane. `J` and `K` scroll it, so it takes no
    focus."""

    body: RenderableType = ""

    def compose(self) -> ComposeResult:
        yield Static()

    def show(self, title: str, body: RenderableType) -> None:
        self.border_title = Text(title)
        self.body = body
        self.query_one(Static).update(body)

    def rows_needed(self, width: int) -> int:
        """The rows, borders included, that show the content whole at `width`."""
        console = self.app.console
        options = console.options.update(width=width, height=None)
        return len(console.render_lines(self.body, options)) + PANE_BORDER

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
        text-wrap: nowrap;
        text-overflow: ellipsis;
    }}
    """
    BINDINGS = [
        # One for each range the footer can show; check_action picks the real one
        *(
            Binding("1", f"select_1_of({n})", "panel", key_display=f"1-{n}")
            for n in range(2, 10)
        ),
        Binding("1", "select_1_of(1)", "panel"),
        *(Binding(str(n), f"select_panel({n})", show=False) for n in range(2, 10)),
        Binding("0", "select_sessions", "sessions"),
        Binding("J", "scroll_main(1)", "scroll", key_display="J/K"),
        Binding("K", "scroll_main(-1)", show=False),
        Binding("e", "edit", "edit"),
        Binding("q", "quit_app", "quit"),
        Binding("escape", "select_first", show=False),
        # Priority, or Textual would move its own focus
        Binding("tab", "cycle(1)", show=False, priority=True),
        Binding("shift+tab", "cycle(-1)", show=False, priority=True),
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
        self.load_warnings = list(LOAD_WARNINGS)
        self.config_warnings: list[str] = []
        self.plot_width = plot_width(80)
        self.selection: int | None = None
        self.shown: PanelPair | TrainingSession | None = None
        self.ready = False
        self.load_count = 0
        self.reload_error: str | None = None
        self.message: str | None = None
        self.loaded_at = datetime.now()
        self.mtimes = file_times(log.files)

    def compose(self) -> ComposeResult:
        with Horizontal():
            with Vertical(id="column"):
                yield VerticalScroll(id="panels", can_focus=False)
                sessions = ordered_sessions(self.ox_log)
                box = SessionsBox(id="sessions-box")
                box.border_title = "0 Sessions"
                with box:
                    yield SessionList(sessions, id="sessions")
                    empty = Static("No sessions.", id="empty")
                    empty.display = not sessions
                    yield empty
            with Vertical():
                yield Pane(id="upper")
                yield Pane(id="lower")
        yield Static(id="status")
        yield Footer()

    async def on_mount(self) -> None:
        self.run_panels()
        await self.show_panels()
        self.select(0 if self.panels else None)
        self.update_status()
        self.ready = True
        self.set_interval(self.poll_interval, self.check_for_changes)

    def on_resize(self) -> None:
        if self.ready:  # the first resize comes before on_mount
            self.call_next(self.fit_terminal)  # once `size` has the new size

    async def fit_terminal(self) -> None:
        """Lay everything out again, redrawing the plots if their width changed."""
        if plot_width(self.size.width) != self.plot_width:
            await self.rerun_panels()
        else:
            await self.show_panels()
        self.fit_panes()

    # The panels

    def run_panels(self) -> None:
        """Run every panel's commands on the loaded log.

        All of them, so that the panels shown later come from this log too, and
        plots are drawn to fit the main pane.
        """
        self.plot_width = plot_width(self.size.width)
        with plot.default_width(self.plot_width):
            self.panels, self.config_warnings = tui_panels(self.ctx, self.today)

    async def rerun_panels(self) -> None:
        """Run the panels again, keeping the selected one if it's still there."""
        if self.selection is None:
            self.run_panels()
            await self.show_panels()
            return
        old = self.panels[self.selection]
        self.run_panels()
        index, same = self.find_panel(old, self.selection)
        self.selection = index
        await self.show_panels()
        if index is None:
            self.select(None)
        else:
            self.show_selection(keep_scroll=same)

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
        self.refresh_bindings()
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
            if sessions.highlighted is None and sessions.option_count:
                sessions.highlighted = 0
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
        upper, lower = self.query_one("#upper", Pane), self.query_one("#lower", Pane)
        lower.display = False
        if isinstance(target, PanelPair):
            upper.show(target.title, full_renderable(target.first))
            if target.second is not None:
                lower.show(target.second.title, full_renderable(target.second))
                lower.display = True
        elif target is not None:
            title = f"{target.date.isoformat()} {target.name or '(no name)'}"
            upper.show(title, session_renderable(self.ox_log, target, self.root))
            notes = notes_renderable(self.ox_log, target)
            if notes is not None:
                lower.show("Notes", notes)
                lower.display = True
        else:
            upper.show("Sessions", Text("No sessions.", style="dim"))
        self.fit_panes()
        if not keep_scroll:
            upper.to_top()
            lower.to_top()

    def fit_panes(self) -> None:
        """Divide the main pane's height between its parts."""
        upper, lower = self.query_one("#upper", Pane), self.query_one("#lower", Pane)
        rows = max(0, self.size.height - BELOW_ROWS)
        top = rows
        if lower.display:
            width = self.size.width - column_width(self.size.width) - PANE_FRAME
            width = max(1, width)
            needed = upper.rows_needed(width), lower.rows_needed(width)
            top, lower.styles.height = split(rows, *needed)
        upper.styles.height = top

    def on_option_list_option_highlighted(self) -> None:
        if self.selection is None:
            self.show_selection()

    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool:
        """Enable only the `1` binding whose range is the panels there are."""
        if action == "select_1_of":
            return parameters == (min(len(self.panels), 9),)
        return True

    def action_select_1_of(self, _count: int) -> None:
        self.action_select_panel(1)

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
        """Scroll the main pane, its two parts as one page: down through the
        upper one and then the lower, and back up the same way."""
        lines = direction * self.SCROLL_LINES
        panes = [p for p in self.query(Pane) if p.display]
        for pane in panes if direction > 0 else reversed(panes):
            lines = pane.scroll_by(lines)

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
        registry = dict(PLUGINS), set(USER_PLUGINS), list(LOAD_WARNINGS)
        try:
            log, db, ctx = load_log(self.file)
        except Exception as e:
            restore_plugins(*registry)  # the panels still run on the old log
            self.mtimes = file_times(self.mtimes)
            self.reload_error = str(e) or type(e).__name__
            self.update_status()
            return
        self.db.close()
        self.ox_log, self.db, self.ctx = log, db, ctx
        self.load_warnings = list(LOAD_WARNINGS)
        self.mtimes = file_times(log.files)
        self.reload_error = None
        self.loaded_at = datetime.now()

        same_session = self.replace_sessions()
        await self.rerun_panels()
        if self.selection is None:
            self.show_selection(keep_scroll=same_session)
        self.update_status()

    def replace_sessions(self) -> bool:
        """Fill the list from the new log, keeping the highlighted session; return
        whether it's still there. If not, the highlight stays at its position."""
        sessions = self.query_one(SessionList)
        old, old_index = sessions.session, sessions.highlighted
        ordered = ordered_sessions(self.ox_log)
        sessions.set_options(SessionItem(s) for s in ordered)
        self.query_one("#empty").display = not ordered
        if not ordered:
            return False
        if old is None:
            if self.selection is None:
                sessions.highlighted = 0
            return False
        key = (old.file, old.date, old.name)
        for i, s in enumerate(ordered):
            if (s.file, s.date, s.name) == key:
                sessions.highlighted = i
                return True
        sessions.highlighted = min(old_index or 0, len(ordered) - 1)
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
        """The most urgent message for the status line, or an empty line.

        A failed reload, then a message from `e`, hide the rest: the parse
        errors, and the first warning about the plugins and `summary`'s config.
        """
        if self.reload_error is not None:
            at = self.loaded_at.strftime("%H:%M:%S")
            return Text(
                f"reload failed: {self.reload_error} (showing the log as of {at})",
                style="red",
            )
        if self.message is not None:
            return Text(self.message)
        parts = []
        if n := len(self.ox_log.diagnostics):
            parts.append(f"{n} parse error(s): run 'ox {log_argument(self.file)} lint'")
        if warnings := self.load_warnings + self.config_warnings:
            more = f" (+{len(warnings) - 1} more)" if len(warnings) > 1 else ""
            parts.append(warnings[0] + more)
        return Text(" · ".join(parts), style="yellow")

    def update_status(self) -> None:
        self.query_one("#status", Static).update(self.status_text())

    def action_quit_app(self) -> None:
        self.exit(return_code=0)

    def on_unmount(self) -> None:
        self.db.close()


def restore_plugins(
    plugins: dict[str, dict], user_plugins: set[str], warnings: list[str]
) -> None:
    """Put the plugin registry back as it was before a load that failed."""
    PLUGINS.clear()
    PLUGINS.update(plugins)
    USER_PLUGINS.clear()
    USER_PLUGINS.update(user_plugins)
    LOAD_WARNINGS[:] = warnings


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
