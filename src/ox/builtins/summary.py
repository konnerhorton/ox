"""The log's summary: a few plugin commands' results, shown as panels side by side.

The REPL prints it when it starts. Configure it from the log:

    @plugin "summary" "{
      'enabled': True,
      'panels': ['srpe -o load', 'progress -n 3', 'movements -m squat,deadlift'],
    }"

Each panel is a plugin command as typed at the prompt. With no `panels`, the
defaults show, less any that has no data. `'enabled': False` keeps the summary
off at startup; the `summary` command still prints it.
"""

import inspect
from datetime import date

from ox.data import TrainingLog
from ox.plugins import PLUGINS, Panel, PanelsResult, PluginContext, has_data
from ox.sql_utils import parse_plugin_args, plugin_usage

DEFAULT_PANELS = (
    "srpe -o load",
    "progress -n 3",
    "movements -n 8",
    "mix",
    "weighin -o stats",
)

_KEYS = ("enabled", "panels")


def _read_config(config: object) -> tuple[bool, list[str], bool, list[str]]:
    """Read summary's config, warning about and skipping what's wrong.

    Args:
        config: The parsed config, or None if the log gives none

    Returns:
        (enabled, panels, whether the panels are the defaults, warnings)
    """
    warnings: list[str] = []
    if config is None:
        return True, list(DEFAULT_PANELS), True, warnings
    if not isinstance(config, dict):
        warnings.append(
            f"summary config: expected a dict, got {type(config).__name__}; ignored"
        )
        return True, list(DEFAULT_PANELS), True, warnings

    for key in config:
        if key not in _KEYS:
            warnings.append(f"summary config: unknown key {key!r}; ignored")

    enabled = config.get("enabled", True)
    if not isinstance(enabled, bool):
        warnings.append(
            f"summary config: 'enabled' must be True or False, got {enabled!r}; "
            "treated as True"
        )
        enabled = True

    if "panels" not in config:
        return enabled, list(DEFAULT_PANELS), True, warnings
    raw = config["panels"]
    if not isinstance(raw, list):
        warnings.append(
            f"summary config: 'panels' must be a list, got {type(raw).__name__}; "
            "using the defaults"
        )
        return enabled, list(DEFAULT_PANELS), True, warnings
    panels = []
    for i, item in enumerate(raw, start=1):
        if isinstance(item, str) and item.strip():
            panels.append(item.strip())
        else:
            warnings.append(
                f"summary config: panels item {i} ({item!r}) is not a command; skipped"
            )
    return enabled, panels, False, warnings


def _run_panel(ctx: PluginContext, command: str, today: date | None) -> Panel:
    """Run one panel's command; any failure becomes the panel's one-line error."""
    parts = command.split(maxsplit=1)
    name = parts[0].lower()
    args = parts[1] if len(parts) > 1 else ""
    if name == "summary":
        return Panel(command, error="summary can't be a panel")
    if name not in PLUGINS:
        return Panel(command, error=f"unknown plugin: {name}")

    entry = PLUGINS[name]
    if not args.strip() and any(p.get("required") for p in entry["params"]):
        return Panel(command, error=f"Usage: {plugin_usage(name, entry)}")
    try:
        kwargs = parse_plugin_args(entry["params"], args)
    except ValueError as e:
        return Panel(command, error=str(e))

    fn = entry["fn"]
    if today is not None and _takes_today(fn):
        kwargs["today"] = today
    try:
        result = fn(ctx, **kwargs)
    except ValueError as e:
        return Panel(command, error=str(e))
    except Exception as e:
        return Panel(command, error=f"error: {type(e).__name__}: {e}")
    if isinstance(result, PanelsResult):
        return Panel(command, error=f"{name} returns panels; it can't be a panel")
    return Panel(command, result=result)


def _takes_today(fn) -> bool:
    try:
        return "today" in inspect.signature(fn).parameters
    except (TypeError, ValueError):
        return False


def summary_report(ctx: PluginContext, today: date | None = None) -> PanelsResult:
    """Run each configured panel's command and collect the results as panels.

    Args:
        ctx: Plugin context
        today: Passed to each panel's plugin that takes `today` (for tests)

    Returns:
        The panels in config order; a default panel with no data is left out.
        Config problems are the result's warnings.
    """
    _enabled, commands, is_default, warnings = _read_config(
        ctx.log.plugin_config("summary")
    )
    panels = [_run_panel(ctx, c, today) for c in commands]
    if is_default:
        panels = [p for p in panels if p.error is not None or has_data(p.result)]
    return PanelsResult(tuple(panels), warnings=tuple(warnings))


def startup_enabled(log: TrainingLog) -> bool:
    """Whether the REPL prints the summary when it starts.

    False when the config sets `'enabled': False` or gives no panels.
    """
    enabled, panels, _is_default, _warnings = _read_config(log.plugin_config("summary"))
    return enabled and bool(panels)


def register():
    return {
        "name": "summary",
        "fn": summary_report,
        "description": "The log at a glance: a few plugin commands, side by side",
        "params": [],
    }
