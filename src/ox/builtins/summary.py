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

from dataclasses import dataclass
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

# The TUI's own defaults: title, command, and the one shown below it. `progress`
# isn't among them, because the TUI's session view shows the same thing.
TUI_PANELS = (
    ("Load", "srpe -o load", "srpe -o plot --latest 6m"),
    ("Movements", "movements -o overdue", None),
    ("Mix", "mix --latest 8w", "mix -o waffle --latest 8w"),
    ("Weight", "weighin -o stats --latest 3m", "weighin -o plot --latest 6m"),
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


@dataclass(frozen=True, slots=True)
class PanelPair:
    """One panel of the TUI: what its command gave, and the lower pane's if any."""

    title: str
    first: Panel
    second: Panel | None = None

    @property
    def command(self) -> str:
        """The panel's (first) command, which `Panel` keeps as its title."""
        return self.first.title


def tui_panels(
    ctx: PluginContext, today: date | None = None
) -> tuple[list[PanelPair], list[str]]:
    """Run the TUI's panels: the config's, or the TUI's own defaults.

    A default whose first command has no data is left out. The defaults have
    names; a configured panel is titled with its first command.

    Args:
        ctx: Plugin context
        today: Passed to each command's plugin that takes `today` (for tests)

    Returns:
        The panels in order, and the config's warnings
    """
    _enabled, configured, is_default, warnings = _read_config(
        ctx.log.plugin_config("summary")
    )
    items = TUI_PANELS if is_default else [(a, a, b) for a, b in configured]
    panels = []
    for title, command, below in items:
        first = _run_panel(ctx, command, today)
        if is_default and first.error is None and not has_data(first.result):
            continue
        second = _run_panel(ctx, below, today) if below is not None else None
        panels.append(PanelPair(title, first, second))
    return panels, warnings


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
