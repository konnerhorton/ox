"""The log's summary: a few plugin commands' results, shown as panels side by side.

The REPL prints it when it starts. Configure it from the log:

    @plugin "summary" "{
      'enabled': True,
      'panels': ['srpe -o load', 'progress -n 3', 'movements -m squat,deadlift'],
    }"

Each panel is a plugin command as typed at the prompt. With no `panels`, the
defaults show, less any that has no data. An item may also be a pair of
commands, `['srpe -o load', 'srpe -o plot']`: the TUI shows the second below the
first, and `summary` only the first. `'enabled': False` keeps the summary
off at startup; the `summary` command still prints it.
"""

from datetime import date

from ox.data import TrainingLog
from ox.plugins import Panel, PanelsResult, PluginContext, has_data, run_command

DEFAULT_PANELS = (
    "srpe -o load",
    "progress -n 3",
    "movements -n 8",
    "mix",
    "weighin -o stats",
)

_KEYS = ("enabled", "panels")

Commands = tuple[str, str | None]
"""A panel's command, and the one the TUI shows below it, if any."""

_DEFAULTS: list[Commands] = [(command, None) for command in DEFAULT_PANELS]


def _read_item(item: object) -> Commands | None:
    """A `panels` item as commands: one, or a pair of them; None if it's neither."""
    commands = item if isinstance(item, (list, tuple)) else [item]
    if not all(isinstance(c, str) and c.strip() for c in commands):
        return None
    if isinstance(item, str):
        return item.strip(), None
    return (item[0].strip(), item[1].strip()) if len(item) == 2 else None


def _read_config(config: object) -> tuple[bool, list[Commands], bool, list[str]]:
    """Read summary's config, warning about and skipping what's wrong.

    Args:
        config: The parsed config, or None if the log gives none

    Returns:
        (enabled, panels, whether the panels are the defaults, warnings)
    """
    warnings: list[str] = []
    if config is None:
        return True, list(_DEFAULTS), True, warnings
    if not isinstance(config, dict):
        warnings.append(
            f"summary config: expected a dict, got {type(config).__name__}; ignored"
        )
        return True, list(_DEFAULTS), True, warnings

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
        return enabled, list(_DEFAULTS), True, warnings
    raw = config["panels"]
    if not isinstance(raw, list):
        warnings.append(
            f"summary config: 'panels' must be a list, got {type(raw).__name__}; "
            "using the defaults"
        )
        return enabled, list(_DEFAULTS), True, warnings
    panels = []
    for i, item in enumerate(raw, start=1):
        if (commands := _read_item(item)) is not None:
            panels.append(commands)
        else:
            warnings.append(
                f"summary config: panels item {i} ({item!r}) is not a command; skipped"
            )
    return enabled, panels, False, warnings


def _run_panel(ctx: PluginContext, command: str, today: date | None) -> Panel:
    """Run one panel's command; any failure becomes the panel's one-line error."""
    name = command.split(maxsplit=1)[0].lower()
    if name == "summary":
        return Panel(command, error="summary can't be a panel")
    outcome = run_command(ctx, command, today)
    if outcome.stopped is not None:
        return Panel(command, error=outcome.message or f"Usage: {outcome.usage}")
    if isinstance(outcome.result, PanelsResult):
        return Panel(command, error=f"{name} returns panels; it can't be a panel")
    return Panel(command, result=outcome.result)


def summary_report(ctx: PluginContext, today: date | None = None) -> PanelsResult:
    """Run each configured panel's command and collect the results as panels.

    Of a pair of commands, only the first runs.

    Args:
        ctx: Plugin context
        today: Passed to each panel's plugin that takes `today` (for tests)

    Returns:
        The panels in config order; a default panel with no data is left out.
        Config problems are the result's warnings.
    """
    _enabled, configured, is_default, warnings = _read_config(
        ctx.log.plugin_config("summary")
    )
    panels = [_run_panel(ctx, c, today) for c, _second in configured]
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
