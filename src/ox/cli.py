"""Command-line interface for ox."""

import shlex
import sqlite3
import sys
from dataclasses import dataclass, replace
from datetime import date
from importlib.metadata import version as _pkg_version

import click
from pathlib import Path
from tree_sitter import Parser
from rich.console import Console, ConsoleOptions, Group, RenderableType
from rich.measure import Measurement
from rich import box
from rich.panel import Panel as RichPanel
from rich.table import Table
from rich.text import Text
from prompt_toolkit import PromptSession
from prompt_toolkit.application import get_app_session
from prompt_toolkit.key_binding import KeyBindings

from ox.add import run_add
from ox.builtins.summary import startup_enabled, summary_report
from ox.parse import process_include_directive, process_plugin_directive, process_node
from ox.data import (
    Diagnostic,
    MovementDefinition,
    Note,
    PluginDirective,
    StoredQuery,
    TrainingLog,
    TrainingSession,
    WeighIn,
)
from ox.completion import ReplCompleter, _session_name_index
from ox.db import create_db
from ox.grammar import LANGUAGE
from ox.lint import collect_diagnostics
from ox.plugins import (
    LOAD_WARNINGS,
    PLUGINS,
    USER_PLUGINS,
    Panel,
    PanelsResult,
    PlotResult,
    PluginContext,
    TableResult,
    TextResult,
    has_data,
    load_plugins,
)
from ox.sql_utils import parse_plugin_args, plugin_usage

console = Console()
err_console = Console(stderr=True)

DEFAULT_TABLE_BOX = box.SIMPLE

OK, FAILED, USAGE = 0, 1, 2
"""Exit codes: the command ran; it ran and failed; the command line was wrong."""

REPL_ONLY = ("help", "reload", "exit", "quit")

REPL_COMMANDS = [
    "add",
    "plugins",
    "query",
    "tables",
    "reload",
    "lint",
    "help",
    "exit",
    "quit",
]


def build_completer(log: TrainingLog) -> ReplCompleter:
    """Tab completer for the REPL, built from the commands, plugins and log."""
    return ReplCompleter(
        REPL_COMMANDS + list(PLUGINS),
        PLUGINS,
        log.movement_index(),
        [q.name for q in log.queries],
        session_names=[
            (n, note) for n, note in _session_name_index(log) if note != "planned"
        ],
    )


def _parse_single_file(
    file_path: Path, parser: Parser
) -> tuple[list, list, list, list, list, list[str], list[PluginDirective], list]:
    """Parse a single .ox file without resolving includes.

    Returns:
        Tuple of (sessions, notes, queries, weigh_ins, diagnostics, include_paths, plugin_directives, movement_definitions)
    """
    with open(file_path, "r") as f:
        data = bytes(f.read(), encoding="utf-8")

    tree = parser.parse(data)
    root_node = tree.root_node

    entries = []
    log_notes = []
    log_queries = []
    log_weigh_ins = []
    include_paths = []
    plugin_directives = []
    movement_definitions = []
    for child in root_node.children:
        if child.type == "include_directive":
            include_paths.append(process_include_directive(child))
            continue
        if child.type == "plugin_directive":
            plugin_directives.append(process_plugin_directive(child, file_path))
            continue
        result = process_node(child)
        if isinstance(result, TrainingSession):
            entries.append(result)
        elif isinstance(result, Note):
            log_notes.append(result)
        elif isinstance(result, StoredQuery):
            log_queries.append(result)
        elif isinstance(result, WeighIn):
            log_weigh_ins.append(result)
        elif isinstance(result, MovementDefinition):
            movement_definitions.append(result)

    diagnostics = list(collect_diagnostics(tree))
    return (
        entries,
        log_notes,
        log_queries,
        log_weigh_ins,
        diagnostics,
        include_paths,
        plugin_directives,
        movement_definitions,
    )


def _load_recursive(
    file_path: Path,
    parser: Parser,
    visited: set[Path],
) -> tuple[list, list, list, list, list, list, list]:
    """Recursively load a file and its includes with cycle detection.

    Returns:
        Tuple of (sessions, notes, queries, weigh_ins, diagnostics, plugin_directives, movement_definitions)
    """
    abs_path = file_path.resolve()

    if abs_path in visited:
        diag = Diagnostic(
            line=1,
            col=0,
            end_line=1,
            end_col=0,
            message=f"Circular include detected: {file_path}",
            severity="warning",
        )
        return [], [], [], [], [diag], [], []

    visited.add(abs_path)

    if not abs_path.exists():
        diag = Diagnostic(
            line=1,
            col=0,
            end_line=1,
            end_col=0,
            message=f"Included file not found: {file_path}",
            severity="warning",
        )
        return [], [], [], [], [diag], [], []

    (
        entries,
        notes,
        queries,
        weigh_ins,
        diagnostics,
        include_paths,
        plugin_directives,
        movement_definitions,
    ) = _parse_single_file(abs_path, parser)

    for inc_path in include_paths:
        resolved = (abs_path.parent / inc_path).resolve()
        (
            inc_entries,
            inc_notes,
            inc_queries,
            inc_weigh_ins,
            inc_diagnostics,
            inc_plugins,
            inc_defs,
        ) = _load_recursive(Path(resolved), parser, visited)
        entries.extend(inc_entries)
        notes.extend(inc_notes)
        queries.extend(inc_queries)
        weigh_ins.extend(inc_weigh_ins)
        diagnostics.extend(inc_diagnostics)
        plugin_directives.extend(inc_plugins)
        movement_definitions.extend(inc_defs)

    return (
        entries,
        notes,
        queries,
        weigh_ins,
        diagnostics,
        plugin_directives,
        movement_definitions,
    )


def parse_file(file_path: Path) -> TrainingLog:
    """Parse a training log file and return TrainingLog object.

    Resolves @include directives recursively with cycle detection.

    Args:
        file_path: Path to the training log file

    Returns:
        TrainingLog object with parsed sessions
    """
    parser = Parser(LANGUAGE)

    (
        entries,
        notes,
        queries,
        weigh_ins,
        diagnostics,
        plugin_directives,
        movement_definitions,
    ) = _load_recursive(file_path, parser, visited=set())

    return TrainingLog(
        tuple(entries),
        tuple(notes),
        tuple(diagnostics),
        tuple(queries),
        tuple(weigh_ins),
        tuple(plugin_directives),
        tuple(movement_definitions),
    )


def load_log(file: Path) -> tuple[TrainingLog, sqlite3.Connection, PluginContext]:
    """Parse the log, build its database and load its plugins."""
    log = parse_file(file)
    log = replace(log, plugin_configs=load_plugins(log))
    db = create_db(log)
    return log, db, PluginContext(db=db, log=log)


def print_load_summary(log: TrainingLog) -> None:
    """Print the counts, user plugins and warnings after a load."""
    err_console.print(
        f"[green]✓[/green] Loaded {len(log.completed_sessions)} completed, "
        f"{len(log.planned_sessions)} planned sessions, "
        f"{len(log.weigh_ins)} weigh-in(s)"
    )
    if USER_PLUGINS:
        err_console.print(
            f"[green]✓[/green] Loaded user plugins: {', '.join(sorted(USER_PLUGINS))}"
        )
    print_load_warnings(log, blank_line=True)


def print_load_warnings(
    log: TrainingLog, parse_errors: bool = True, blank_line: bool = False
) -> None:
    """Print user plugins that failed to load and, with `parse_errors`, the
    parse-error count, on stderr."""
    for warning in LOAD_WARNINGS:
        err_console.print(warning, style="yellow", markup=False)
    if blank_line:
        err_console.print()
    if parse_errors and log.diagnostics:
        err_console.print(
            f"[yellow]Warning: {len(log.diagnostics)} parse error(s). "
            "Run 'lint' for details.[/yellow]\n"
        )


def make_add_ask(session: PromptSession):
    """The `ask` function `run_add` prompts through, on its own PromptSession."""

    def ask(label: str, default: str = "", completer=None) -> str:
        session.completer = completer
        return session.prompt(label, default=default)

    return ask


def make_add_session() -> PromptSession:
    """A prompt session for `add`: its own history, and Ctrl+D always cancels,
    even on a prefilled line (where it would otherwise delete a character)."""
    keys = KeyBindings()

    @keys.add("c-d")
    def _(event):
        event.app.exit(exception=EOFError, style="class:exiting")

    return PromptSession(key_bindings=keys, complete_while_typing=False)


def _echo(text: str) -> None:
    console.print(text, markup=False, highlight=False)


def show_help():
    """Display help message with available commands."""
    console.print("\n[bold cyan]Available Commands:[/bold cyan]")
    console.print(
        "  [green]add[/green]                - Add a session to the end of the log file"
    )
    console.print("  [green]plugins[/green]            - List available plugins")
    console.print(
        "  [green]summary[/green]            - Show the summary printed at startup"
    )
    console.print(
        "  [green]<plugin>[/green] [ARGS]    - Run a plugin by name (e.g. [green]volume -m squat[/green])"
    )
    console.print(
        "  [green]query[/green] SQL          - Run a SQL query or a stored query by name"
    )
    console.print(
        "  [green]tables[/green]             - Show available tables and views"
    )
    console.print("  [green]reload[/green]             - Reload the log file from disk")
    console.print(
        "  [green]lint[/green]               - Show parse errors in the log file"
    )
    console.print("  [green]help[/green]               - Show this help message")
    console.print("  [green]exit[/green] or [green]quit[/green]     - Exit the program")
    console.print()


def show_plugin_list():
    """Show available plugins with descriptions and usage."""
    if not PLUGINS:
        console.print("[yellow]No plugins installed.[/yellow]\n")
        return
    console.print("\n[bold cyan]Available Plugins:[/bold cyan]")
    for name, entry in PLUGINS.items():
        usage = plugin_usage(name, entry)
        console.print(f"  [green]{name}[/green] - {entry['description']}")
        console.print(f"    Usage: {usage}")
    console.print()


def result_renderable(result, footer: bool = True) -> RenderableType | None:
    """The `rich` renderable for a plugin result, or None for an empty table.

    Args:
        result: A TableResult, TextResult or PlotResult
        footer: Whether a table ends with its `N row(s)` line
    """
    if isinstance(result, TableResult):
        if not result.rows:
            return None
        table = Table(box=DEFAULT_TABLE_BOX)
        for col in result.columns:
            table.add_column(col, style="cyan")
        for row in result.rows:
            table.add_row(*(Text(str(v)) for v in row))
        if not footer:
            return table
        return Group(table, Text(""), Text(f"{len(result.rows)} row(s)", style="dim"))
    if isinstance(result, TextResult):
        return result.text
    if isinstance(result, PlotResult):
        return Group(*result.lines)
    return None


def panel_body(panel: Panel) -> RenderableType:
    """What a panel shows: its error, `no data`, or its result without a footer."""
    if panel.error is not None:
        return Text(panel.error, style="red")
    if not has_data(panel.result):
        return Text("no data", style="dim")
    body = result_renderable(panel.result, footer=False)
    warnings = getattr(panel.result, "warnings", ())
    if not warnings:
        return body
    n = len(warnings)
    noun, it = ("warning", "it") if n == 1 else ("warnings", "them")
    line = f"{n} {noun}: run '{panel.title}' to see {it}"
    return Group(body, Text(line, style="dim yellow"))


class _PanelRows:
    """Panels left to right, starting a new row when the next one doesn't fit.

    Unlike `rich.columns.Columns`, which aligns its items in a grid (so the
    widest panel sets every column's width), each row holds as many panels as
    fit at their own widths.
    """

    GAP = 1

    def __init__(self, panels: list[RenderableType]):
        self.panels = panels

    def __rich_console__(self, console: Console, options: ConsoleOptions):
        width = options.max_width
        rows: list[list[RenderableType]] = []
        used = 0
        for panel in self.panels:
            w = Measurement.get(console, options, panel).maximum
            if rows and used + self.GAP + w <= width:
                rows[-1].append(panel)
                used += self.GAP + w
            else:
                rows.append([panel])
                used = w
        for row in rows:
            grid = Table.grid(padding=(0, self.GAP, 0, 0))
            for _ in row:
                grid.add_column(vertical="top")
            grid.add_row(*row)
            yield grid


def panels_renderable(result: PanelsResult) -> RenderableType:
    """The panels left to right, wrapping to a new row when the terminal is narrow."""
    return _PanelRows(
        [
            RichPanel(panel_body(p), title=Text(p.title), expand=False)
            for p in result.panels
        ]
    )


def render_result(result):
    """Render a plugin result to the console."""
    if isinstance(result, PanelsResult):
        for warning in result.warnings:
            err_console.print(warning, style="yellow", markup=False)
        if not result.panels:
            err_console.print("No panels.", markup=False)
            return
        console.print(panels_renderable(result))
        console.print()
    elif isinstance(result, TableResult):
        for warning in result.warnings:
            err_console.print(warning, style="yellow", markup=False)
        if not result.rows:
            err_console.print("[yellow]No results.[/yellow]\n")
            return
        console.print(result_renderable(result))
        console.print()
    elif isinstance(result, TextResult):
        console.print(result_renderable(result))
    elif isinstance(result, PlotResult):
        console.print(result_renderable(result))
        console.print()


def run_plugin(ctx: PluginContext, plugin_name: str, arg_string: str) -> int:
    """Run a plugin with its argument string; return its exit code.

    Bad arguments are a usage error. A `ValueError` from the plugin itself (a
    value it rejected after parsing) or any other exception fails the command.
    """
    entry = PLUGINS[plugin_name]
    usage = plugin_usage(plugin_name, entry)

    try:
        tokens = shlex.split(arg_string)
    except ValueError:
        tokens = []  # parse_plugin_args reports the bad quoting
    if "--help" in tokens:
        console.print(f"Usage: {usage}", markup=False, highlight=False)
        return OK

    if not arg_string.strip() and any(p.get("required") for p in entry["params"]):
        err_console.print(f"Usage: {usage}\n", style="yellow", markup=False)
        return USAGE
    try:
        kwargs = parse_plugin_args(entry["params"], arg_string)
    except ValueError as e:
        err_console.print(str(e), style="red", markup=False)
        err_console.print(f"Usage: {usage}\n", style="yellow", markup=False)
        return USAGE

    try:
        result = entry["fn"](ctx, **kwargs)
    except ValueError as e:
        err_console.print(f"{e}\n", style="red", markup=False)
        return FAILED
    except Exception as e:
        err_console.print(
            f"error: {type(e).__name__}: {e}\n", style="red", markup=False
        )
        return FAILED
    render_result(result)
    return OK


def show_query(conn: sqlite3.Connection, sql: str) -> int:
    """Execute a SQL query and display results as a rich table; return its exit code."""
    try:
        cursor = conn.execute(sql)
        rows = cursor.fetchall()
        if not rows:
            err_console.print("[yellow]No results.[/yellow]\n")
            return OK

        columns = [desc[0] for desc in cursor.description]

        table = Table(box=DEFAULT_TABLE_BOX)
        for col in columns:
            table.add_column(col, style="cyan")

        for row in rows:
            table.add_row(*(Text(str(v)) for v in row))

        console.print(table)
        console.print(f"\n[dim]{len(rows)} row(s)[/dim]\n")
        return OK
    except Exception as e:
        err_console.print(f"SQL error: {e}\n", style="red", markup=False)
        return FAILED


def show_tables(conn: sqlite3.Connection, headers: bool = False):
    """Show available tables and views."""
    rows = conn.execute(
        "SELECT type, name FROM sqlite_master WHERE type IN ('table', 'view') ORDER BY type, name"
    ).fetchall()
    for type_, name in rows:
        console.print(f"  [green]{name}[/green] ({type_})")
        if headers:
            cols = conn.execute(f"PRAGMA table_info({name})").fetchall()
            for col in cols:
                # col: (cid, name, type, notnull, dflt_value, pk)
                console.print(f"    [dim]{col[1]}[/dim]  {col[2]}")
    console.print()


@dataclass(slots=True)
class Session:
    """The loaded log a command runs against; the REPL replaces it on reload."""

    file: Path
    log: TrainingLog
    db: sqlite3.Connection
    ctx: PluginContext
    add_session: PromptSession | None = None


def run_query(db: sqlite3.Connection, args: str) -> int:
    """`query <name>` runs a stored query, `query <SQL>` runs the SQL."""
    args = args.strip()
    if not args:
        err_console.print("[yellow]Usage: query <name> | query SELECT ...[/yellow]")
        return USAGE
    if " " in args:
        return show_query(db, args)
    rows = db.execute("SELECT sql FROM queries WHERE name = ?", (args,)).fetchall()
    if rows:
        return show_query(db, rows[0][0])
    available = [
        r[0] for r in db.execute("SELECT name FROM queries ORDER BY name").fetchall()
    ]
    if available:
        err_console.print(
            f"Unknown query '{args}'. Available: {', '.join(available)}",
            style="red",
            markup=False,
        )
    else:
        err_console.print("[red]No stored queries found in log file.[/red]")
    return USAGE


def run_lint(log: TrainingLog) -> int:
    """List the log's diagnostics; fail if any is an error (warnings pass)."""
    if not log.diagnostics:
        console.print("[green]No parse errors found.[/green]\n")
        return OK
    for d in log.diagnostics:
        prefix = "warning: " if d.severity == "warning" else ""
        console.print(
            f"Line {d.line}, col {d.col}: {prefix}{d.message}",
            markup=False,
            highlight=False,
        )
    console.print()
    return FAILED if any(d.severity == "error" for d in log.diagnostics) else OK


def run_add_command(state: Session, args: str) -> int:
    """Prompt for a session and append it to the file; doesn't reload."""
    if args:
        err_console.print("[yellow]Usage: add[/yellow]")
        return USAGE
    if state.add_session is None:
        state.add_session = make_add_session()
    written = run_add(
        state.log, state.file, make_add_ask(state.add_session), date.today(), _echo
    )
    if written is None:
        console.print()
        return FAILED
    name = written.name or "session"
    console.print(
        f"Added {written.date.isoformat()} {name} to {state.file}.\n", markup=False
    )
    return OK


def run_command(state: Session, command: str, args: str) -> int:
    """Run one command line against the loaded log; return its exit code.

    The REPL and the one-shot form both run commands through here, except the
    REPL-only `help`, `reload`, `exit` and `quit`.
    """
    if command == "plugins":
        show_plugin_list()
        return OK
    if command == "tables":
        show_tables(state.db, headers="-h" in args.split())
        return OK
    if command == "query":
        return run_query(state.db, args)
    if command == "lint":
        return run_lint(state.log)
    if command == "add":
        return run_add_command(state, args)
    if command in PLUGINS:
        return run_plugin(state.ctx, command, args)
    err_console.print(f"Unknown command: {command}", style="red", markup=False)
    return USAGE


def reload_session(state: Session) -> bool:
    """Load the file again into `state`; on an error, keep the old log."""
    try:
        log, db, ctx = load_log(state.file)
    except Exception as e:
        err_console.print(f"[red]✗[/red] Error reloading file: {e}\n")
        return False
    state.db.close()
    state.log, state.db, state.ctx = log, db, ctx
    print_load_summary(log)
    return True


def print_startup_summary(state: Session) -> None:
    """Print the summary as the REPL starts, unless its config turns it off.

    The builtin's result prints only when it has panels or warnings, so a log
    with nothing to show opens without a `No panels.` line. A user plugin
    named `summary` runs as typed.
    """
    entry = PLUGINS.get("summary")
    if entry is None or not startup_enabled(state.log):
        return
    if entry["fn"] is not summary_report:
        run_command(state, "summary", "")
        return
    result = summary_report(state.ctx)
    if result.panels or result.warnings:
        render_result(result)


def has_terminal() -> bool:
    """Whether `add` can prompt: stdin is a terminal, or a prompt_toolkit input
    was supplied (tests pass a pipe). prompt_toolkit has no public check; its
    own `create_app_session` reads `_input` the same way."""
    return sys.stdin.isatty() or get_app_session()._input is not None


def run_once(file: Path, command: str, args: tuple[str, ...]) -> int:
    """Load the log quietly, run one command and return its exit code."""
    if command in REPL_ONLY:
        err_console.print(f"{command} works only in the REPL", style="red")
        return USAGE
    if command == "add" and not args and not has_terminal():
        err_console.print("add needs a terminal", style="red")
        return FAILED
    try:
        log, db, ctx = load_log(file)
    except Exception as e:
        err_console.print(f"[red]✗[/red] Error loading file: {e}", style="red")
        return FAILED
    print_load_warnings(log, parse_errors=command != "lint")
    arg_string = " ".join(args) if command == "query" else shlex.join(args)
    state = Session(file=file, log=log, db=db, ctx=ctx)
    try:
        return run_command(state, command, arg_string)
    finally:
        state.db.close()


class _OxCommand(click.Command):
    """Shows the usage as `FILE [COMMAND [ARGS]...]`: ARGS only follow a COMMAND."""

    def collect_usage_pieces(self, ctx: click.Context) -> list[str]:
        return [self.options_metavar, "FILE", "[COMMAND [ARGS]...]"]


@click.command(
    cls=_OxCommand,
    context_settings={"ignore_unknown_options": True, "allow_interspersed_args": False},
)
@click.argument("file", type=click.Path(exists=True, path_type=Path))
@click.argument("command", required=False)
@click.argument("args", nargs=-1, type=click.UNPROCESSED)
@click.version_option(version=_pkg_version("ox-train"))
@click.pass_context
def cli(ctx, file, command, args):
    """Plain text training log analyzer.

    \b
    ox FILE                    open the interactive REPL on FILE
    ox FILE COMMAND [ARGS]...  run one command against FILE and exit

    \b
    Commands:
      <plugin> [ARGS]   run a plugin by name (e.g. volume -m squat);
                        `ox FILE plugins` lists them, `<plugin> --help`
                        shows one's usage
      query SQL|NAME    run SQL, or a stored query by name
      lint              list parse errors (exit 1 on an error)
      tables [-h]       list tables and views (-h: with columns)
      plugins           list plugins
      add               add a session (prompts on the terminal)

    Results print on stdout, everything else on stderr. Exit codes: 0 the
    command ran, 1 it failed, 2 the command line was wrong.
    """
    if command is not None:
        ctx.exit(run_once(file, command.lower(), args))

    try:
        err_console.print(f"[cyan]Loading {file}...[/cyan]")
        log, db, plugin_ctx = load_log(file)
        print_load_summary(log)
    except Exception as e:
        err_console.print(f"[red]✗[/red] Error loading file: {e}", style="red")
        raise click.Abort()

    state = Session(file=file, log=log, db=db, ctx=plugin_ctx)
    session = PromptSession(completer=build_completer(log))
    print_startup_summary(state)

    console.print("Type 'help' for commands, 'exit' to quit\n")

    while True:
        try:
            user_input = session.prompt("ox> ").strip()
            if not user_input:
                continue

            parts = user_input.split(maxsplit=1)
            command = parts[0].lower()
            args = parts[1] if len(parts) > 1 else ""

            if command in ("exit", "quit"):
                console.print("[cyan]Goodbye![/cyan]")
                break
            elif command == "help":
                show_help()
            elif command == "reload":
                err_console.print(f"[cyan]Reloading {file}...[/cyan]")
                if reload_session(state):
                    session.completer = build_completer(state.log)
            else:
                code = run_command(state, command, args)
                if command == "add" and code == OK and reload_session(state):
                    session.completer = build_completer(state.log)
                elif command not in REPL_COMMANDS and command not in PLUGINS:
                    console.print("Type 'help' for available commands")

        except KeyboardInterrupt:
            continue  # Ctrl+C just cancels current line
        except EOFError:
            break  # Ctrl+D exits

    state.db.close()


if __name__ == "__main__":
    cli()
