"""Loading a log: a path goes in, and a complete `LoadedLog` comes out.

`load_log` parses the log and its includes, loads its plugins and builds its
database. `parse_file` stops after the parsing, for scripts that need no more.
"""

import os
import re
import sqlite3
from collections.abc import Iterable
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
from ox.lint import BLOCK_END, BLOCK_START, DATE, collect_issues
from ox.parse import process_include_directive, process_node, process_plugin_directive
from ox.plugins import PluginContext, load_plugins


class LoadError(Exception):
    """The log's main file can't be read. The message names it and says why."""


@dataclass(frozen=True, slots=True)
class LoadedLog:
    """Everything that came from loading one log. A reload makes a new one.

    Attributes:
        file: The main file, as it was given to `load_log`
        log: The parsed log
        db: The in-memory database built from it
        ctx: What a plugin command runs with: the log, the database and the plugins
        user_plugins: The names of the plugins the log's own files registered
        watched: Every file read or tried, whose change could change the log:
            the main file, its includes and its plugin files
    """

    file: Path
    log: TrainingLog
    db: sqlite3.Connection
    ctx: PluginContext
    user_plugins: tuple[str, ...] = ()
    watched: tuple[Path, ...] = ()

    @property
    def issues(self) -> tuple[Issue, ...]:
        """Every issue in the log, in load order and by line within a file."""
        return self.log.issues


Entry = TrainingSession | Note | StoredQuery | WeighIn | MovementDefinition

Lines = tuple[int, int]
"""The first and last line of something, both 1-based."""


@dataclass(frozen=True, slots=True)
class Placed:
    """An entry and the lines it's on."""

    entry: Entry
    lines: Lines


@dataclass(frozen=True, slots=True)
class Include:
    """An `@include` directive: the path as written, and its line."""

    path: str
    line: int


@dataclass(frozen=True, slots=True)
class ParsedText:
    """What one file's text holds, each kind in the order of the text."""

    entries: tuple[Placed, ...]
    includes: tuple[Include, ...]
    plugin_directives: tuple[PluginDirective, ...]
    issues: tuple[Issue, ...]


# One unit of a log is what's left out when there's an error in it: a block, a
# `@plugin` directive, any other line that starts an entry, or a run of lines
# that belong to nothing. The parser can't be asked where a damaged one ends (its
# recovery reads past blank lines and into the next block), so the text is cut
# into units by line, and with an error anywhere each unit is parsed by itself.

ENTRY_START = re.compile(
    rf"\s*(?:{DATE}|@(?:session|movement|template|include|plugin)\b)"
)
PLUGIN_START = re.compile(r"\s*@plugin\b")
OPEN_CONFIG = re.compile(r'\s*@plugin\s+"[^"]+"\s*"[^"]*$')


@dataclass(frozen=True, slots=True)
class _Unit:
    """The rows of one unit, 0-based, the last included. `problem` says why it
    can't be parsed at all."""

    first: int
    last: int
    problem: str | None = None

    @property
    def lines(self) -> Lines:
        return self.first + 1, self.last + 1


def _last_row(lines: list[str], first: int, end: int) -> int:
    """The last non-blank row before `end`."""
    return next(r for r in range(end - 1, first - 1, -1) if lines[r].strip())


def _next_entry(lines: list[str], row: int) -> int:
    """The first row after `row` that starts an entry, or the number of rows."""
    rows = range(row + 1, len(lines))
    return next((r for r in rows if ENTRY_START.match(lines[r])), len(lines))


def _block_unit(lines: list[str], first: int, kind: str) -> _Unit:
    """The block opened at `first`, up to its `@end`.

    One with a blank line or another entry before the `@end` is a problem, and
    goes on to the next entry.
    """
    limit = _next_entry(lines, first)
    rows = range(first + 1, limit)
    end = next((r for r in rows if BLOCK_END.match(lines[r])), None)
    if end is None:
        problem = f"`@{kind}` block is missing `@end`"
    elif all(lines[r].strip() for r in range(first, end)):
        return _Unit(first, end)
    else:
        problem = f"Blank line inside a `@{kind}` block"
    return _Unit(first, _last_row(lines, first, limit), problem)


def _plugin_unit(lines: list[str], first: int) -> _Unit:
    """The `@plugin` directive at `first`, whose config may span lines.

    A config that reaches another entry is missing its closing quote.
    """
    if not OPEN_CONFIG.match(lines[first]):
        return _Unit(first, first)
    limit = _next_entry(lines, first)
    end = next((r for r in range(first + 1, limit) if '"' in lines[r]), None)
    if end is not None:
        return _Unit(first, end)
    last = _last_row(lines, first, limit)
    return _Unit(first, last, 'Unclosed quote: add a closing `"`')


def _is_stray(line: str) -> bool:
    """Whether a line outside every block and directive is part of nothing."""
    if not line.strip() or line.lstrip().startswith("#"):
        return False
    return not ENTRY_START.match(line)


def _units(lines: list[str]) -> list[_Unit]:
    """Cut the text into units. Blank lines and comments are in none, unless
    they're inside one."""
    units = []
    row = 0
    while row < len(lines):
        line = lines[row]
        if not line.strip() or line.lstrip().startswith("#"):
            row += 1
            continue
        if block := BLOCK_START.match(line):
            unit = _block_unit(lines, row, block[1])
        elif PLUGIN_START.match(line):
            unit = _plugin_unit(lines, row)
        elif ENTRY_START.match(line):
            unit = _Unit(row, row)
        else:
            last = row
            while last + 1 < len(lines) and _is_stray(lines[last + 1]):
                last += 1
            unit = _Unit(row, last, "Syntax error")
        units.append(unit)
        row = unit.last + 1
    return units


def _error(message: str, lines: Lines, line: str = "") -> Issue:
    """An error about a whole entry, at its first line."""
    return Issue(
        line=lines[0],
        col=len(line) - len(line.lstrip()),
        end_line=lines[0],
        end_col=len(line.rstrip()),
        message=message,
        severity="error",
        left_out=lines,
    )


def _unit_errors(unit: _Unit, lines: list[str], parser: Parser) -> list[Issue]:
    """The errors in one unit, parsed by itself, at their lines in the file."""
    if unit.problem is not None:
        return [_error(unit.problem, unit.lines, lines[unit.first])]
    text = "\n".join(lines[unit.first : unit.last + 1]) + "\n"
    tree = parser.parse(text.encode("utf-8"))
    if not tree.root_node.has_error:
        return []
    return [
        replace(
            issue,
            line=issue.line + unit.first,
            end_line=issue.end_line + unit.first,
            left_out=unit.lines,
        )
        for issue in collect_issues(tree)
        if issue.severity == "error"
    ]


def parse_text(text: str, file: Path | None = None) -> ParsedText:
    """Read the entries in a log's text, leaving out those with an error.

    Opens no files: `@include` and `@plugin` directives are only listed.

    Args:
        text: The log's text
        file: The file it came from, recorded on the entries and issues
    """
    parser = Parser(LANGUAGE)
    lines = text.split("\n")
    issues: list[Issue] = []

    def leave_out(units: list[_Unit]) -> None:
        # Blank the lines out, so that the others keep their numbers
        for unit in units:
            issues.extend(_unit_errors(unit, lines, parser))
        for unit in units:
            for row in range(unit.first, unit.last + 1):
                lines[row] = ""

    units = _units(lines)
    leave_out([u for u in units if u.problem is not None])
    tree = parser.parse("\n".join(lines).encode("utf-8"))
    if tree.root_node.has_error:
        sound = [u for u in units if u.problem is None]
        leave_out([u for u in sound if _unit_errors(u, lines, parser)])
        tree = parser.parse("\n".join(lines).encode("utf-8"))

    entries, includes, directives = [], [], []
    unreadable: set[int] = set()
    for node in tree.root_node.children:
        first = node.start_point[0]
        # A node that takes in its newline ends at the start of the next row
        last = node.end_point[0] - (
            node.end_point[1] == 0 and node.end_point[0] > first
        )
        if node.type == "include_directive":
            includes.append(Include(process_include_directive(node), first + 1))
            continue
        if node.type == "plugin_directive":
            directives.append(process_plugin_directive(node, file))
            continue
        try:
            entry = process_node(node, file)
        except ValueError as e:
            message = f"Can't read this entry: {e}"
            issues.append(_error(message, (first + 1, last + 1), lines[first]))
            unreadable.update(range(first + 1, last + 2))
            continue
        if entry is not None:
            entries.append(Placed(entry, (first + 1, last + 1)))

    issues.extend(i for i in collect_issues(tree) if i.line not in unreadable)
    issues.sort(key=lambda i: (i.line, i.col))
    return ParsedText(
        entries=tuple(entries),
        includes=tuple(includes),
        plugin_directives=tuple(directives),
        issues=tuple(replace(i, file=file) for i in issues),
    )


@dataclass(slots=True)
class _Loading:
    """What the files read so far hold, in load order."""

    entries: list[Entry] = field(default_factory=list)
    issues: list[Issue] = field(default_factory=list)
    plugin_directives: list[PluginDirective] = field(default_factory=list)
    files: list[Path] = field(default_factory=list)
    unread: list[Path] = field(default_factory=list)
    defined: dict[tuple[str, str], str] = field(default_factory=dict)
    """Where each query and movement was defined, `<path>:<line>`, by kind and name."""

    def add(self, placed: Placed, file: Path) -> None:
        """Add an entry, or an issue if it repeats the name of an earlier one."""
        entry = placed.entry
        kinds = {StoredQuery: "query", MovementDefinition: "movement"}
        if kind := kinds.get(type(entry)):
            key = kind, entry.name
            if key in self.defined:
                message = (
                    f"{kind} '{entry.name}' is already defined at {self.defined[key]}"
                )
                self.issues.append(replace(_error(message, placed.lines), file=file))
                return
            self.defined[key] = f"{file}:{placed.lines[0]}"
        self.entries.append(entry)

    def of_type(self, kind: type) -> tuple:
        """The entries that are of `kind`, in load order."""
        return tuple(e for e in self.entries if isinstance(e, kind))


def _in_order(issues: Iterable[Issue], files: Iterable[Path]) -> tuple[Issue, ...]:
    """The issues in the order the files were loaded, and by line within a file."""
    order = {file: i for i, file in enumerate(files)}
    return tuple(sorted(issues, key=lambda i: (order[i.file], i.line, i.col)))


def _read_file(path: Path) -> str:
    """The file's text.

    Raises:
        LoadError: It can't be read
    """
    try:
        return path.read_text(encoding="utf-8")
    except FileNotFoundError:
        reason = "no such file"
    except IsADirectoryError:
        reason = "it's a folder"
    except UnicodeDecodeError:
        reason = "it isn't UTF-8 text"
    except OSError as e:
        reason = e.strerror or type(e).__name__
    raise LoadError(f"can't read {path}: {reason}")


def _load_file(file: Path, loading: _Loading) -> None:
    """Add a file's contents to `loading`, then those of each of its includes.

    Args:
        file: The file's absolute path
        loading: What the files read before it hold

    Raises:
        LoadError: The file can't be read. For an include that's an issue instead
    """
    parsed = parse_text(_read_file(file), file)
    loading.files.append(file)
    loading.issues.extend(parsed.issues)
    loading.plugin_directives.extend(parsed.plugin_directives)
    for placed in parsed.entries:
        loading.add(placed, file)
    for include in parsed.includes:
        path = _absolute(file.parent / include.path)
        if path in loading.files:
            message = f"{path} is already loaded; this include is ignored"
            loading.issues.append(
                Issue.at_directive(file, include.line, message, "warning")
            )
            continue
        try:
            _load_file(path, loading)
        except LoadError as e:
            loading.unread.append(path)
            loading.issues.append(Issue.at_directive(file, include.line, str(e)))


def _absolute(path: Path) -> Path:
    """The absolute path with links followed. `Path.resolve` raises on a link to
    itself; this leaves that to the reading."""
    return Path(os.path.realpath(path))


def _parse(path: Path) -> tuple[TrainingLog, list[Path]]:
    """The log and its includes, parsed, and the includes that couldn't be read."""
    loading = _Loading()
    _load_file(_absolute(path), loading)
    log = TrainingLog(
        sessions=loading.of_type(TrainingSession),
        notes=loading.of_type(Note),
        issues=_in_order(loading.issues, loading.files),
        queries=loading.of_type(StoredQuery),
        weigh_ins=loading.of_type(WeighIn),
        plugin_directives=tuple(loading.plugin_directives),
        movement_definitions=loading.of_type(MovementDefinition),
        files=tuple(loading.files),
    )
    return log, loading.unread


def parse_file(path: Path) -> TrainingLog:
    """Parse a log and its includes, without loading plugins or building a database.

    What can't be read is left out and listed in the log's `issues`.

    Args:
        path: Path to the log's main file

    Raises:
        LoadError: The main file can't be read
    """
    return _parse(path)[0]


def load_log(path: Path) -> LoadedLog:
    """Parse the log, load its plugins and build its database.

    Raises:
        LoadError: The main file can't be read. Anything else wrong is an issue
    """
    log, unread = _parse(path)
    loaded = load_plugins(log.plugin_directives)
    issues = _in_order([*log.issues, *loaded.issues], log.files)
    log = replace(log, issues=issues, plugin_configs=loaded.configs)
    db = create_db(log)
    return LoadedLog(
        file=path,
        log=log,
        db=db,
        ctx=PluginContext(db=db, log=log, plugins=loaded.plugins),
        user_plugins=tuple(sorted(loaded.user)),
        watched=(*log.files, *unread, *loaded.files),
    )
