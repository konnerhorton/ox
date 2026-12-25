"""Loading a log: a path goes in, and a complete `LoadedLog` comes out.

`load_log` parses the log and its includes, loads its plugins and builds its
database. `parse_file` stops after the parsing, for scripts that need no more.
"""

import sqlite3
from dataclasses import dataclass, field, replace
from pathlib import Path

from tree_sitter import Parser

from ox.data import (
    Issue,
    MovementDefinition,
    Note,
    PluginDirective,
    StoredQuery,
    TrainingLog,
    TrainingSession,
    WeighIn,
)
from ox.db import create_db
from ox.grammar import LANGUAGE
from ox.lint import collect_issues
from ox.parse import process_include_directive, process_node, process_plugin_directive
from ox.plugins import PluginContext, load_plugins


@dataclass(frozen=True, slots=True)
class LoadedLog:
    """Everything that came from loading one log. A reload makes a new one.

    Attributes:
        file: The main file, as it was given to `load_log`
        log: The parsed log
        db: The in-memory database built from it
        ctx: What a plugin command runs with: the log, the database and the plugins
        user_plugins: The names of the plugins the log's own files registered
        plugin_warnings: Problems found while loading the plugins, one line each
    """

    file: Path
    log: TrainingLog
    db: sqlite3.Connection
    ctx: PluginContext
    user_plugins: tuple[str, ...] = ()
    plugin_warnings: tuple[str, ...] = ()

    @property
    def issues(self) -> tuple[Issue, ...]:
        """Every issue in the log, in load order and by line within a file."""
        return self.log.issues


@dataclass(slots=True)
class _Parsed:
    """What the files read so far hold, in load order."""

    entries: list = field(default_factory=list)
    issues: list[Issue] = field(default_factory=list)
    plugin_directives: list[PluginDirective] = field(default_factory=list)
    files: list[Path] = field(default_factory=list)

    def of_type(self, kind: type) -> tuple:
        """The entries that are of `kind`, in load order."""
        return tuple(e for e in self.entries if isinstance(e, kind))


def _file_warning(message: str) -> Issue:
    return Issue(
        line=1, col=0, end_line=1, end_col=0, message=message, severity="warning"
    )


def _read(path: Path, parser: Parser, visited: set[Path], parsed: _Parsed) -> None:
    """Add a file's contents to `parsed`, then those of each of its includes."""
    file = path.resolve()
    if file in visited:
        parsed.issues.append(_file_warning(f"Circular include detected: {path}"))
        return
    visited.add(file)
    if not file.exists():
        parsed.issues.append(_file_warning(f"Included file not found: {path}"))
        return

    with open(file, "r") as f:
        tree = parser.parse(f.read().encode("utf-8"))
    parsed.files.append(file)
    includes = []
    for node in tree.root_node.children:
        if node.type == "include_directive":
            includes.append(process_include_directive(node))
        elif node.type == "plugin_directive":
            parsed.plugin_directives.append(process_plugin_directive(node, file))
        elif (entry := process_node(node, file)) is not None:
            parsed.entries.append(entry)
    parsed.issues.extend(collect_issues(tree))

    for include in includes:
        _read((file.parent / include).resolve(), parser, visited, parsed)


def parse_file(path: Path) -> TrainingLog:
    """Parse a log and its includes, without loading plugins or building a database.

    Args:
        path: Path to the log's main file
    """
    parsed = _Parsed()
    _read(path, Parser(LANGUAGE), set(), parsed)
    return TrainingLog(
        sessions=parsed.of_type(TrainingSession),
        notes=parsed.of_type(Note),
        issues=tuple(parsed.issues),
        queries=parsed.of_type(StoredQuery),
        weigh_ins=parsed.of_type(WeighIn),
        plugin_directives=tuple(parsed.plugin_directives),
        movement_definitions=parsed.of_type(MovementDefinition),
        files=tuple(parsed.files),
    )


def load_log(path: Path) -> LoadedLog:
    """Parse the log, load its plugins and build its database."""
    log = parse_file(path)
    loaded = load_plugins(log.plugin_directives)
    log = replace(log, plugin_configs=loaded.configs)
    db = create_db(log)
    return LoadedLog(
        file=path,
        log=log,
        db=db,
        ctx=PluginContext(db=db, log=log, plugins=loaded.plugins),
        user_plugins=tuple(sorted(loaded.user)),
        plugin_warnings=tuple(loaded.warnings),
    )
