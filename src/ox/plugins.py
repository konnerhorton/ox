"""Plugin discovery and loading for ox.

Plugins are Python modules that export a register() function returning
one plugin descriptor (a dict), or a one-item list of it: a file registers
one plugin. Each plugin receives a PluginContext
and returns a TableResult, TextResult, PlotResult, or PanelsResult (titled
results of the first three, which the CLI lays out side by side).

Discovery sources (loaded in order):
1. Built-in plugins (volume, e1rm, weighin, wendler531, srpe, formats, movements,
   mix, progress, summary)
2. @plugin directives in .ox files

A log configures a plugin with `@plugin "<name>" "<config>"`, or on the line
that loads its file, `@plugin "<file>.py" "<config>"`. The config is a Python
literal; load_plugins parses it and the plugin reads it with
`ctx.log.plugin_config(name)`.
"""

import ast
import importlib.machinery
import importlib.util
import inspect
import shlex
import sqlite3
import traceback
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Literal

from rich.text import Text

from ox.data import Issue, PluginDirective, TrainingLog
from ox.sql_utils import parse_plugin_args, plugin_usage


@dataclass(frozen=True, slots=True)
class PluginContext:
    """What a plugin gets: the log's database, the parsed log, and the plugins
    loaded with it, by name, which `run_command` looks commands up in."""

    db: sqlite3.Connection
    log: TrainingLog
    plugins: dict[str, dict] = field(default_factory=dict)


@dataclass(slots=True)
class LoadedPlugins:
    """What `load_plugins` found for one log.

    Attributes:
        plugins: Each plugin's descriptor, by name, the builtins included
        user: The names that came from the log's own plugin files
        configs: Each configured plugin's parsed config, by plugin name
        files: The path of every plugin file, those that didn't load included
        issues: What couldn't be loaded, each at its directive's line
    """

    plugins: dict[str, dict]
    user: set[str] = field(default_factory=set)
    configs: dict[str, object] = field(default_factory=dict)
    files: list[Path] = field(default_factory=list)
    issues: list[Issue] = field(default_factory=list)

    def error(self, directive: PluginDirective, message: str) -> None:
        """Add an error at a directive's line."""
        issue = Issue.at_directive(directive.file, directive.line, message)
        self.issues.append(issue)


@dataclass(frozen=True, slots=True)
class TableResult:
    """A table, and any warnings to print above it (one line each).

    `brief` is what the TUI's small panels show: at most two plain lines, laid
    out by `ox.render.brief_lines`. Without one they show the first rows.

    `spare` names the columns the TUI may leave out, the last one first, when the
    table is too wide for its main pane.
    """

    columns: list[str]
    rows: list[tuple]
    warnings: tuple[str, ...] = ()
    brief: tuple[str, ...] = ()
    spare: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class TextResult:
    """Text, and an optional brief (see `TableResult`)."""

    text: str
    brief: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class PlotResult:
    """Lines printed as they are, and an optional brief (see `TableResult`).

    A line may be a `rich.text.Text`, for colour.
    """

    lines: list[str | Text]
    brief: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Panel:
    """One titled result in a PanelsResult: a result or an error, never both.

    A panel with neither has no data.
    """

    title: str
    result: TableResult | TextResult | PlotResult | None = None
    error: str | None = None  # one line, shown instead of a result


@dataclass(frozen=True, slots=True)
class PanelsResult:
    """Titled results the CLI lays out side by side, and warnings to print above."""

    panels: tuple[Panel, ...]
    warnings: tuple[str, ...] = ()


def has_data(result: TableResult | TextResult | PlotResult | None) -> bool:
    """Whether a result has anything to show: table rows, non-blank text or plot lines."""
    if isinstance(result, TableResult):
        return bool(result.rows)
    if isinstance(result, TextResult):
        return bool(result.text.strip())
    if isinstance(result, PlotResult):
        return bool(result.lines)
    return False


@dataclass(frozen=True, slots=True)
class CommandOutcome:
    """What running a plugin command gave: a result, or what stopped it.

    Attributes:
        result: What the plugin returned, or None if something stopped it
        stopped: None when the plugin ran; `"help"` when `--help` was asked
            for; `"usage"` when the command line was wrong; `"failed"` when the
            plugin raised
        message: One line saying what was wrong, or None when the usage line
            says it all
        usage: The plugin's usage, without a `Usage: ` prefix; None for an
            unknown plugin
    """

    result: TableResult | TextResult | PlotResult | PanelsResult | None = None
    stopped: Literal["help", "usage", "failed"] | None = None
    message: str | None = None
    usage: str | None = None


def _takes_today(fn) -> bool:
    try:
        return "today" in inspect.signature(fn).parameters
    except (TypeError, ValueError):
        return False


def _asks_for_help(args: str) -> bool:
    try:
        return "--help" in shlex.split(args)
    except ValueError:
        return False  # parse_plugin_args reports the bad quoting


def run_command(
    ctx: PluginContext, command: str, today: date | None = None
) -> CommandOutcome:
    """Run a plugin command as typed at the prompt, e.g. `volume -m squat`.

    Never raises for a bad command or a failing plugin: the outcome says what
    stopped it, and the caller decides how to show that.

    Args:
        ctx: Holds the plugins, and is passed to the one that runs
        command: The plugin's name, then its arguments
        today: Passed to a plugin that takes `today`, when given (for tests)
    """
    words = command.split(maxsplit=1)
    name = words[0].lower() if words else ""
    args = words[1] if len(words) > 1 else ""
    if name not in ctx.plugins:
        return CommandOutcome(stopped="usage", message=f"unknown plugin: {name}")
    entry = {"params": [], **ctx.plugins[name]}
    usage = plugin_usage(name, entry)

    if _asks_for_help(args):
        return CommandOutcome(stopped="help", usage=usage)
    if not args.strip() and any(p.get("required") for p in entry["params"]):
        return CommandOutcome(stopped="usage", usage=usage)
    try:
        kwargs = parse_plugin_args(entry["params"], args)
    except ValueError as e:
        return CommandOutcome(stopped="usage", message=str(e), usage=usage)
    except Exception as e:
        message = f"error: {type(e).__name__}: {e}"
        return CommandOutcome(stopped="usage", message=message, usage=usage)

    if today is not None and _takes_today(entry["fn"]):
        kwargs["today"] = today
    try:
        result = entry["fn"](ctx, **kwargs)
    except ValueError as e:
        return CommandOutcome(stopped="failed", message=str(e), usage=usage)
    except Exception as e:
        message = f"error: {type(e).__name__}: {e}"
        return CommandOutcome(stopped="failed", message=message, usage=usage)
    return CommandOutcome(result=result, usage=usage)


class PluginError(Exception):
    """A plugin file can't be loaded. The message is a one-line reason."""


def _one_descriptor(registered: object) -> dict:
    """The one plugin that a file's register() returned.

    Args:
        registered: What it returned: a descriptor dict, or a list of one

    Raises:
        PluginError: It isn't exactly one valid plugin
    """
    descriptors = registered if isinstance(registered, list) else [registered]
    if len(descriptors) != 1:
        raise PluginError(
            f"it registers {len(descriptors)} plugins; a file must register one"
        )
    desc = descriptors[0]
    if not isinstance(desc, dict):
        raise PluginError(f"register() returned {type(desc).__name__}, not a dict")
    if not isinstance(desc.get("name"), str) or not desc["name"]:
        raise PluginError("the plugin it registers has no name")
    if not callable(desc.get("fn")):
        raise PluginError("the plugin it registers has no function `fn`")
    return desc


def _why(error: BaseException, path: Path) -> str:
    """What a plugin file raised, on one line, with the line in the file."""
    text = " ".join(str(error).split())
    reason = f"{type(error).__name__}: {text}" if text else type(error).__name__
    if isinstance(error, SyntaxError):
        return reason  # it names the line itself
    frames = traceback.extract_tb(error.__traceback__)
    rows = [frame.lineno for frame in frames if frame.filename == str(path)]
    return f"{reason} (line {rows[-1]})" if rows else reason


class _UncachedLoader(importlib.machinery.SourceFileLoader):
    """Compiles the file on every load. Python's cache misses an edit that keeps
    the file's size within the same second, which a reload can come after."""

    def get_code(self, fullname):
        path = self.get_filename(fullname)
        return self.source_to_code(self.get_data(path), path)


def _load_plugin_file(path: Path) -> dict:
    """Load a user plugin file and return the plugin it registers.

    Raises:
        PluginError: It's missing, it raises, or it doesn't register one plugin
    """
    if not path.exists():
        raise PluginError("no such file")
    if path.is_dir():
        raise PluginError("it's a folder")
    try:
        loader = _UncachedLoader(path.stem, str(path))
        spec = importlib.util.spec_from_loader(path.stem, loader)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        register = getattr(module, "register", None)
        registered = register() if callable(register) else None
    except (Exception, SystemExit) as e:
        raise PluginError(_why(e, path)) from e
    if not callable(register):
        raise PluginError("it has no register() function")
    return _one_descriptor(registered)


# Nodes that may appear in a literal (ast.literal_eval's rules; `1+2j` is a BinOp)
_LITERAL_NODES = (
    ast.Constant,
    ast.Tuple,
    ast.List,
    ast.Set,
    ast.Dict,
    ast.Load,
    ast.UnaryOp,
    ast.UAdd,
    ast.USub,
    ast.BinOp,
    ast.Add,
    ast.Sub,
)


def read_plugin_config(text: str) -> object:
    """Parse a plugin config, a Python literal, into its value.

    Args:
        text: The config, without its surrounding double quotes

    Returns:
        The value of the literal (a dict, list, str, number, ...)

    Raises:
        ValueError: The text isn't a Python literal; the message is a
            one-line reason
    """
    if not text.strip():
        raise ValueError("the config is empty")
    try:
        tree = ast.parse(text.strip(), mode="eval")
    except SyntaxError as e:
        raise ValueError(f"{e.msg} (line {e.lineno})") from None
    try:
        return ast.literal_eval(tree)
    except (ValueError, TypeError, MemoryError, RecursionError):
        pass
    for node in ast.walk(tree.body):
        if not isinstance(node, _LITERAL_NODES):
            source = ast.get_source_segment(text.strip(), node)
            raise ValueError(
                f"{source!r} is not a literal (line {node.lineno})"
            ) from None
    raise ValueError("not a Python literal")


NO_CONFIG = '@plugin "{}" does nothing: add a config, or a .py path to load a file'


def _load_files(directives: tuple[PluginDirective, ...], loaded: LoadedPlugins) -> dict:
    """Load each plugin file into `loaded`; the first to register a name wins.

    Returns:
        For the index of each file directive that loaded, its plugin's name
    """
    names: dict[int, str] = {}
    first: dict[str, PluginDirective] = {}
    for i, d in enumerate(directives):
        if not d.loads_file:
            continue
        path = (d.file.parent / d.target).resolve()
        loaded.files.append(path)
        try:
            desc = _load_plugin_file(path)
        except PluginError as e:
            loaded.error(d, f"can't load plugin {path}: {e}")
            continue
        name = desc["name"]
        if name in first:
            where = f"{first[name].file}:{first[name].line}"
            loaded.error(d, f"plugin '{name}' is already defined at {where}")
            continue
        first[name] = d
        names[i] = name
        loaded.plugins[name] = desc  # a builtin may be replaced
        loaded.user.add(name)
    return names


def _read_configs(
    directives: tuple[PluginDirective, ...],
    names: dict[int, str],
    loaded: LoadedPlugins,
) -> None:
    """Read each directive's config into `loaded`; the first for a name wins.

    Args:
        directives: The log's plugin directives, in load order
        names: For the index of each file directive that loaded, its plugin's name
        loaded: The plugins, which gets the configs and any issues
    """
    first: dict[str, PluginDirective] = {}
    for i, d in enumerate(directives):
        name = names.get(i) if d.loads_file else d.target
        if name is None:
            continue  # the file didn't load, and that has its own issue
        if d.config is None:
            if not d.loads_file:
                loaded.error(d, NO_CONFIG.format(name))
            continue
        if name not in loaded.plugins:
            loaded.error(d, f"config for unknown plugin '{name}'")
            continue
        if name in first:
            where = f"{first[name].file}:{first[name].line}"
            message = f"'{name}' is already configured at {where}"
            loaded.error(d, f"{message}; this config is ignored")
            continue
        first[name] = d
        try:
            loaded.configs[name] = read_plugin_config(d.config)
        except ValueError as e:
            loaded.error(d, f"config for '{name}' doesn't parse: {e}")


def builtin_plugins() -> dict[str, dict]:
    """The plugins that ship with ox: each one's descriptor, by name."""
    from ox.builtins import (
        e1rm,
        formats,
        mix,
        movements,
        progress,
        srpe,
        summary,
        volume,
        weighin,
        wendler531,
    )

    modules = (
        volume,
        e1rm,
        weighin,
        wendler531,
        srpe,
        formats,
        movements,
        mix,
        progress,
        summary,
    )
    plugins = {}
    for module in modules:
        desc = _one_descriptor(module.register())
        plugins[desc["name"]] = desc
    return plugins


def load_plugins(directives: tuple[PluginDirective, ...] = ()) -> LoadedPlugins:
    """Load the builtins and a log's plugin files, and read its plugin configs.

    Args:
        directives: The log's `@plugin` directives, in load order. A file is
            resolved against the `.ox` file that holds its directive
    """
    loaded = LoadedPlugins(plugins=builtin_plugins())
    names = _load_files(directives, loaded)
    _read_configs(directives, names, loaded)
    return loaded
