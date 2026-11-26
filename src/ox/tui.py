"""`ox <file> tui`: a full-screen interface for browsing sessions and the summary.

The sessions list is on the left, newest first. The main pane shows the
`summary` plugin's panels (home) until a session is highlighted, then that
session. The app reads the log and never writes it.
"""

import os
import shlex
import sqlite3
import subprocess
from datetime import datetime
from pathlib import Path

from rich.console import Group, RenderableType
from rich.text import Text
from textual import events
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Footer, Label, ListItem, ListView, Static

from ox.builtins.progress import session_changes
from ox.cli import err_console, load_log
from ox.data import TrainingLog, TrainingSession
from ox.plugins import PLUGINS, PanelsResult, PluginContext, TableResult
from ox.render import panels_renderable, result_renderable
from ox.sql_utils import parse_plugin_args

LIST_WIDTH = 36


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


def previous_session(log: TrainingLog, s: TrainingSession) -> TrainingSession | None:
    """The session `s` is compared against, or None.

    The last completed session with `s`'s name that sorts before it, by date
    and then load order. For a completed session that is the one `progress`
    compares against; a planned one is compared the same way, against what was
    last done. None for a session with no name.
    """
    if s.name is None:
        return None
    position = next(i for i, x in enumerate(log.sessions) if x is s)
    before = [
        (x.date, i, x)
        for i, x in enumerate(log.sessions)
        if x.completed and x.name == s.name and (x.date, i) < (s.date, position)
    ]
    return max(before, key=lambda t: (t[0], t[1]))[2] if before else None


def _location(s: TrainingSession, root: Path) -> str | None:
    if s.file is None:
        return None
    return f"{os.path.relpath(s.file, root)}:{s.line}"


def detail_renderable(
    log: TrainingLog, s: TrainingSession, root: Path
) -> RenderableType:
    """The detail pane: a header, the session as `to_ox()` writes it, then the
    changes since the previous session of its name.

    Args:
        log: The loaded log, which `s` is one of
        s: The session to show
        root: The directory the header's `file:line` is relative to
    """
    header = Text()
    header.append(s.name or "(no name)", style="bold")
    header.append(f"  {s.date.isoformat()}")
    if not s.completed:
        header.append("  ")
        header.append("planned", style="yellow")
    if (where := _location(s, root)) is not None:
        header.append(f"  {where}", style="dim")

    parts: list[RenderableType] = [header, Text(""), Text(s.to_ox()), Text("")]
    if s.name is None:
        parts.append(Text("No name, so nothing to compare.", style="dim"))
        return Group(*parts)
    prev = previous_session(log, s)
    if prev is None:
        parts.append(Text(f"First session named {s.name}.", style="dim"))
        return Group(*parts)
    rows = session_changes(prev, s)
    parts.append(Text(f"Since {prev.date.isoformat()}", style="bold"))
    if rows == [("", "no changes")]:
        parts.append(Text("No changes.", style="dim"))
    else:
        table = TableResult(columns=["movement", "change"], rows=rows)
        parts.append(result_renderable(table, footer=False))
    return Group(*parts)


def home_renderable(ctx: PluginContext) -> RenderableType:
    """The registered `summary` plugin's result, run with no arguments.

    A user plugin named `summary` replaces the builtin, as at the REPL. Any
    failure shows on one red line.
    """
    entry = PLUGINS.get("summary")
    if entry is None:
        return Text("No summary plugin.", style="dim")
    try:
        kwargs = parse_plugin_args(entry["params"], "")
        result = entry["fn"](ctx, **kwargs)
    except ValueError as e:
        return Text(str(e), style="red")
    except Exception as e:
        return Text(f"error: {type(e).__name__}: {e}", style="red")

    warnings = [Text(w, style="yellow") for w in getattr(result, "warnings", ())]
    if isinstance(result, PanelsResult):
        body = (
            panels_renderable(result)
            if result.panels
            else Text("No panels.", style="dim")
        )
    else:
        body = result_renderable(result)
        if body is None:
            body = Text("No results.", style="dim")
    return Group(*warnings, body) if warnings else body


class SessionItem(ListItem):
    """A list line that knows its session."""

    def __init__(self, session: TrainingSession):
        self.session = session
        self.label = session_label(session)
        super().__init__(Label(self.label))


class SessionList(ListView):
    """The sessions list. With nothing highlighted, the first move in either
    direction highlights the newest session."""

    BINDINGS = [
        Binding("k", "cursor_up", show=False),
        Binding("j", "cursor_down", show=False),
        Binding("home", "first", show=False),
        Binding("end", "last", show=False),
        Binding("pageup", "page(-1)", show=False),
        Binding("pagedown", "page(1)", show=False),
    ]

    def action_cursor_up(self) -> None:
        if self.index is None:
            self.action_cursor_down()
        else:
            super().action_cursor_up()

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
        start = 0 if self.index is None else self.index
        self.index = min(len(self) - 1, max(0, start + direction * step))


class OxApp(App):
    """The TUI on one loaded log."""

    TITLE = "ox"
    ENABLE_COMMAND_PALETTE = False
    CSS = f"""
    #sessions-box {{
        width: {LIST_WIDTH};
        border: round $secondary;
        border-title-color: $text;
    }}
    #sessions-box:focus-within {{
        border: round $accent;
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
    #main {{
        border: round $secondary;
        border-title-color: $text;
    }}
    #main:focus {{
        border: round $accent;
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
        Binding("e", "edit", "edit"),
        Binding("escape", "home", "home"),
        Binding("q", "quit_app", "quit"),
    ]

    poll_interval = 1.0
    """Seconds between checks of the log's files for changes."""

    def __init__(
        self,
        file: Path,
        log: TrainingLog,
        db: sqlite3.Connection,
        ctx: PluginContext,
    ):
        super().__init__()
        self.file = file
        self.ox_log, self.db, self.ctx = log, db, ctx
        self.root = file.resolve().parent
        self.home = home_renderable(ctx)
        self.selected: TrainingSession | None = None
        self.load_count = 0
        self.reload_error: str | None = None
        self.message: str | None = None
        self.loaded_at = datetime.now()
        self.mtimes = file_times(log.files)

    def compose(self) -> ComposeResult:
        with Horizontal():
            items = [SessionItem(s) for s in ordered_sessions(self.ox_log)]
            box = Vertical(id="sessions-box")
            box.border_title = "Sessions"
            with box:
                yield SessionList(*items, id="sessions", initial_index=None)
                empty = Static("No sessions.", id="empty")
                empty.display = not items
                yield empty
            main = VerticalScroll(Static(id="pane"), id="main")
            main.border_title = "Summary"
            yield main
        yield Static(id="status")
        yield Footer()

    def on_mount(self) -> None:
        self.show_home()
        self.update_status()
        self.query_one(SessionList).focus()
        self.set_interval(self.poll_interval, self.check_for_changes)

    async def check_for_changes(self) -> None:
        """Reload if a file the log was read from changed or went missing."""
        if file_times(self.mtimes) != self.mtimes:
            await self.reload()

    async def reload(self) -> None:
        """Load the log again, keeping the place in the list.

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
        self.home = home_renderable(ctx)

        sessions = self.query_one(SessionList)
        old, old_index = self.selected, sessions.index
        ordered = ordered_sessions(log)
        await sessions.clear()
        await sessions.extend(SessionItem(s) for s in ordered)
        self.query_one("#empty").display = not ordered
        if old is None or not ordered:
            self.show_home()
        else:
            key = (old.file, old.date, old.name)
            sessions.index = next(
                (i for i, s in enumerate(ordered) if (s.file, s.date, s.name) == key),
                min(old_index or 0, len(ordered) - 1),
            )
        self.update_status()

    async def on_event(self, event: events.Event) -> None:
        if isinstance(event, events.Key) and self.message is not None:
            self.message = None  # a message from `e` lasts until the next key
            self.update_status()
        await super().on_event(event)

    async def action_edit(self) -> None:
        """Open $VISUAL or $EDITOR at the highlighted session (home: the log
        at line 1), then reload."""
        if self.selected is not None and self.selected.file is not None:
            file, line = self.selected.file, self.selected.line or 1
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
                f"{n} parse error(s): run 'ox {self.file} lint'", style="yellow"
            )
        return Text("")

    def update_status(self) -> None:
        self.query_one("#status", Static).update(self.status_text())

    def show_home(self) -> None:
        """Show the summary panels in the main pane."""
        self.selected = None
        self.query_one("#pane", Static).update(self.home)
        main = self.query_one("#main", VerticalScroll)
        main.border_title = "Summary"
        main.scroll_home(animate=False)

    def show_session(self, s: TrainingSession) -> None:
        """Show one session's detail in the main pane."""
        self.selected = s
        pane = self.query_one("#pane", Static)
        pane.update(detail_renderable(self.ox_log, s, self.root))
        main = self.query_one("#main", VerticalScroll)
        main.border_title = f"{s.date.isoformat()} {s.name or '(no name)'}"
        main.scroll_home(animate=False)

    def on_list_view_highlighted(self, event: ListView.Highlighted) -> None:
        if isinstance(event.item, SessionItem):
            self.show_session(event.item.session)
        else:
            self.show_home()

    def action_home(self) -> None:
        sessions = self.query_one(SessionList)
        if sessions.index is None:
            self.show_home()
        else:
            sessions.index = None  # the Highlighted(None) message shows home

    def action_quit_app(self) -> None:
        self.exit(return_code=0)

    def on_unmount(self) -> None:
        self.db.close()


def editor_command(env, file: Path, line: int) -> list[str] | None:
    """The command that opens `file` at `line`: `$VISUAL`, else `$EDITOR`, split
    as a shell would, then `+<line> <file>`. None when neither is set.

    `+N` is the only line form passed; editors that don't take it (VS Code
    wants `-g file:line`) open the file but not the line.

    Raises:
        ValueError: The variable's quoting doesn't parse
    """
    value = env.get("VISUAL") or env.get("EDITOR")
    if not value or not (words := shlex.split(value)):
        return None
    return [*words, f"+{line}", str(file)]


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
