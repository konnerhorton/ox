"""Command-line interface for ox."""

import sqlite3
from dataclasses import replace
from datetime import date
from importlib.metadata import version as _pkg_version

import click
from pathlib import Path
from tree_sitter import Parser
from rich.console import Console
from rich import box
from rich.table import Table
from rich.text import Text
from prompt_toolkit import PromptSession
from prompt_toolkit.key_binding import KeyBindings

from ox.add import run_add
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
    PlotResult,
    PluginContext,
    TableResult,
    TextResult,
    load_plugins,
)
from ox.sql_utils import parse_plugin_args, plugin_usage

console = Console()
err_console = Console(stderr=True)

DEFAULT_TABLE_BOX = box.SIMPLE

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
    """Print the counts, user plugins and parse-error warning after a load."""
    err_console.print(
        f"[green]✓[/green] Loaded {len(log.completed_sessions)} completed, "
        f"{len(log.planned_sessions)} planned sessions, "
        f"{len(log.weigh_ins)} weigh-in(s)"
    )
    if USER_PLUGINS:
        err_console.print(
            f"[green]✓[/green] Loaded user plugins: {', '.join(sorted(USER_PLUGINS))}"
        )
    for warning in LOAD_WARNINGS:
        err_console.print(warning, style="yellow", markup=False)
    err_console.print()
    if log.diagnostics:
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


def render_result(result):
    """Render a plugin result to the console."""
    if isinstance(result, TableResult):
        for warning in result.warnings:
            err_console.print(warning, style="yellow", markup=False)
        if not result.rows:
            err_console.print("[yellow]No results.[/yellow]\n")
            return
        table = Table(box=DEFAULT_TABLE_BOX)
        for col in result.columns:
            table.add_column(col, style="cyan")
        for row in result.rows:
            table.add_row(*(Text(str(v)) for v in row))
        console.print(table)
        console.print(f"\n[dim]{len(result.rows)} row(s)[/dim]\n")
    elif isinstance(result, TextResult):
        console.print(result.text)
    elif isinstance(result, PlotResult):
        for line in result.lines:
            console.print(line)
        console.print()


def run_plugin(ctx: PluginContext, plugin_name: str, arg_string: str):
    """Look up and execute a plugin by name."""
    if plugin_name not in PLUGINS:
        err_console.print(f"[red]Unknown plugin: {plugin_name}[/red]")
        show_plugin_list()
        return

    entry = PLUGINS[plugin_name]

    if not arg_string.strip() and any(p.get("required") for p in entry["params"]):
        usage = plugin_usage(plugin_name, entry)
        err_console.print(f"[yellow]Usage: {usage}[/yellow]\n")
        return

    try:
        kwargs = parse_plugin_args(entry["params"], arg_string)
        result = entry["fn"](ctx, **kwargs)
        render_result(result)
    except ValueError as e:
        err_console.print(f"[red]{e}[/red]\n")


def show_query(conn: sqlite3.Connection, sql: str):
    """Execute a SQL query and display results as a rich table."""
    try:
        cursor = conn.execute(sql)
        rows = cursor.fetchall()
        if not rows:
            err_console.print("[yellow]No results.[/yellow]\n")
            return

        columns = [desc[0] for desc in cursor.description]

        table = Table(box=DEFAULT_TABLE_BOX)
        for col in columns:
            table.add_column(col, style="cyan")

        for row in rows:
            table.add_row(*(Text(str(v)) for v in row))

        console.print(table)
        console.print(f"\n[dim]{len(rows)} row(s)[/dim]\n")
    except Exception as e:
        err_console.print(f"[red]SQL error: {e}[/red]\n")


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


@click.command()
@click.argument("file", type=click.Path(exists=True, path_type=Path))
@click.version_option(version=_pkg_version("ox-train"))
def cli(file):
    """Interactive training log analyzer.

    FILE: Path to training log file
    """
    # Parse the file once
    try:
        err_console.print(f"[cyan]Loading {file}...[/cyan]")
        log, db, ctx = load_log(file)
        print_load_summary(log)
    except Exception as e:
        err_console.print(f"[red]✗[/red] Error loading file: {e}", style="red")
        raise click.Abort()

    session = PromptSession(completer=build_completer(log))
    add_session = make_add_session()

    console.print("Type 'help' for commands, 'exit' to quit\n")

    # Main REPL loop
    while True:
        try:
            user_input = session.prompt("ox> ").strip()

            if not user_input:
                continue  # Empty input, show prompt again

            # Parse the command
            parts = user_input.split(maxsplit=1)
            command = parts[0].lower()
            args = parts[1] if len(parts) > 1 else ""

            # Handle commands
            if command == "exit" or command == "quit":
                console.print("[cyan]Goodbye![/cyan]")
                break

            elif command == "help":
                show_help()

            elif command == "plugins":
                show_plugin_list()

            elif command == "query":
                if not args:
                    err_console.print(
                        "[yellow]Usage: query <name> | query SELECT ...[/yellow]"
                    )
                elif " " not in args.strip():
                    rows = db.execute(
                        "SELECT sql FROM queries WHERE name = ?", (args.strip(),)
                    ).fetchall()
                    if rows:
                        show_query(db, rows[0][0])
                    else:
                        available = [
                            r[0]
                            for r in db.execute(
                                "SELECT name FROM queries ORDER BY name"
                            ).fetchall()
                        ]
                        if available:
                            err_console.print(
                                f"[red]Unknown query '{args.strip()}'. Available: {', '.join(available)}[/red]"
                            )
                        else:
                            err_console.print(
                                "[red]No stored queries found in log file.[/red]"
                            )
                else:
                    show_query(db, args)

            elif command == "add":
                if args:
                    err_console.print("[yellow]Usage: add[/yellow]")
                    continue
                written = run_add(
                    log, file, make_add_ask(add_session), date.today(), _echo
                )
                if written is None:
                    console.print()
                    continue
                try:
                    new_log, new_db, new_ctx = load_log(file)
                    db.close()
                    log, db, ctx = new_log, new_db, new_ctx
                    print_load_summary(log)
                    session.completer = build_completer(log)
                except Exception as e:
                    err_console.print(f"[red]✗[/red] Error reloading file: {e}\n")
                name = written.name or "session"
                console.print(
                    f"Added {written.date.isoformat()} {name} to {file}.\n",
                    markup=False,
                )

            elif command == "tables":
                show_tables(db, headers="-h" in args.split())

            elif command == "reload":
                try:
                    err_console.print(f"[cyan]Reloading {file}...[/cyan]")
                    new_log, new_db, new_ctx = load_log(file)
                    db.close()
                    log, db, ctx = new_log, new_db, new_ctx
                    print_load_summary(log)
                    session.completer = build_completer(log)
                except Exception as e:
                    err_console.print(f"[red]✗[/red] Error reloading file: {e}\n")

            elif command == "lint":
                if not log.diagnostics:
                    console.print("[green]No parse errors found.[/green]\n")
                else:
                    for d in log.diagnostics:
                        prefix = "warning: " if d.severity == "warning" else ""
                        console.print(
                            f"Line {d.line}, col {d.col}: {prefix}{d.message}"
                        )
                    console.print()

            elif command in PLUGINS:
                run_plugin(ctx, command, args)

            else:
                err_console.print(f"[red]Unknown command: {command}[/red]")
                console.print("Type 'help' for available commands")

        except KeyboardInterrupt:
            continue  # Ctrl+C just cancels current line
        except EOFError:
            break  # Ctrl+D exits

    db.close()


if __name__ == "__main__":
    cli()
