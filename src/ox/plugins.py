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
import importlib.util
import inspect
import logging
import shlex
import sqlite3
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from types import ModuleType
from typing import Literal

from rich.text import Text

from ox.data import PluginDirective, TrainingLog
from ox.sql_utils import parse_plugin_args, plugin_usage

logger = logging.getLogger(__name__)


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
        warnings: Problems found, one line each
    """

    plugins: dict[str, dict]
    user: set[str] = field(default_factory=set)
    configs: dict[str, object] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)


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


def _load_module_from_path(path: Path) -> ModuleType | None:
    """Import a .py file as a module. Returns None on failure."""
    spec = importlib.util.spec_from_file_location(path.stem, path)
    if spec is None or spec.loader is None:
        logger.warning("Could not load plugin: %s", path)
        return None
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    except Exception:
        logger.warning("Error loading plugin %s", path, exc_info=True)
        return None
    return module


def _one_descriptor(
    descriptors: dict | list[dict], source: str, warnings: list[str]
) -> dict | None:
    """The one plugin a file's register() returned, or None if it isn't valid.

    Args:
        descriptors: A descriptor dict, or a list holding at most one
        source: Where it came from, for warnings
        warnings: Gets a line if there is more than one
    """
    if isinstance(descriptors, dict):
        descriptors = [descriptors]
    if len(descriptors) > 1:
        warnings.append(
            f"{source} registers {len(descriptors)} plugins; a file may register "
            "one. Not loaded."
        )
        return None
    if not descriptors:
        return None
    desc = descriptors[0]
    if not desc.get("name") or "fn" not in desc:
        logger.warning("Skipping malformed plugin descriptor from %s: %s", source, desc)
        return None
    return desc


def _load_plugin_file(path: Path, warnings: list[str]) -> dict | None:
    """Load a user plugin file and return the plugin it registers, if any."""
    module = _load_module_from_path(path)
    if module is None or not hasattr(module, "register"):
        return None
    try:
        descriptors = module.register()
    except Exception:
        logger.warning("Error calling register() in %s", path, exc_info=True)
        return None
    return _one_descriptor(descriptors, str(path), warnings)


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


def _where(directive: PluginDirective) -> str:
    """`<file>:<line>` for a directive, the file relative to the working directory."""
    try:
        file = directive.file.relative_to(Path.cwd())
    except ValueError:
        file = directive.file
    return f"{file}:{directive.line}"


def _resolve_configs(
    directives: tuple[PluginDirective, ...],
    file_names: dict[int, str | None],
    loaded: LoadedPlugins,
) -> None:
    """Read each directive's config into `loaded`; the first for a name wins.

    Args:
        directives: The log's plugin directives, in load order
        file_names: For each file directive's index, the plugin its file
            registered (None if it registered none)
        loaded: The plugins, which gets the configs and any warnings
    """
    first: dict[str, PluginDirective] = {}
    for i, d in enumerate(directives):
        if d.config is None:
            continue
        name = file_names[i] if d.loads_file else d.target
        if name is None:
            continue  # the file failed to load; its failure already says so
        if name in first:
            loaded.warnings.append(
                f"{_where(d)}: '{name}' is already configured at "
                f"{_where(first[name])}; this config is ignored"
            )
            continue
        first[name] = d
        try:
            loaded.configs[name] = read_plugin_config(d.config)
        except ValueError as e:
            loaded.warnings.append(
                f"{_where(d)}: config for '{name}' doesn't parse: {e}"
            )
    for name, d in first.items():
        if name not in loaded.plugins:
            loaded.warnings.append(f"{_where(d)}: config for unknown plugin '{name}'")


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
        desc = _one_descriptor(module.register(), module.__name__, [])
        plugins[desc["name"]] = desc
    return plugins


def load_plugins(directives: tuple[PluginDirective, ...] = ()) -> LoadedPlugins:
    """Load the builtins and a log's plugin files, and read its plugin configs.

    Args:
        directives: The log's `@plugin` directives, in load order. A file is
            resolved against the `.ox` file that holds its directive
    """
    loaded = LoadedPlugins(plugins=builtin_plugins())
    file_names: dict[int, str | None] = {}
    for i, d in enumerate(directives):
        if not d.loads_file:
            continue
        path = (d.file.parent / d.target).resolve()
        desc = _load_plugin_file(path, loaded.warnings)
        file_names[i] = desc and desc["name"]
        if desc is None:
            continue
        if desc["name"] in loaded.plugins:
            logger.warning("Plugin '%s' redefined by %s", desc["name"], path)
        loaded.plugins[desc["name"]] = desc
        loaded.user.add(desc["name"])
    _resolve_configs(directives, file_names, loaded)
    return loaded
