"""`ox <file> tui`: a full-screen interface for browsing sessions and the summary.

The sessions list is on the left, newest first. The main pane shows the
`summary` plugin's panels (home) until a session is highlighted, then that
session. The app reads the log and never writes it.
"""

import sqlite3
from pathlib import Path

from rich.console import Group, RenderableType
from rich.text import Text
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Footer, Label, ListItem, ListView, Static

from ox.cli import err_console, load_log
from ox.data import TrainingLog, TrainingSession
from ox.plugins import PLUGINS, PanelsResult, PluginContext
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
    """The sessions list."""


class OxApp(App):
    """The TUI on one loaded log."""

    TITLE = "ox"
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
        Binding("q", "quit_app", "quit"),
    ]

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
        self.query_one(SessionList).focus()

    def show_home(self) -> None:
        """Show the summary panels in the main pane."""
        self.query_one("#pane", Static).update(home_renderable(self.ctx))
        self.query_one("#main").border_title = "Summary"

    def action_quit_app(self) -> None:
        self.exit(return_code=0)

    def on_unmount(self) -> None:
        self.db.close()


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
