"""Plugin results as `rich` renderables, shared by the REPL and the TUI."""

from rich import box
from rich.console import Console, ConsoleOptions, Group, RenderableType
from rich.measure import Measurement
from rich.panel import Panel as RichPanel
from rich.table import Table
from rich.text import Text

from ox.plugins import (
    Panel,
    PanelsResult,
    PlotResult,
    TableResult,
    TextResult,
    has_data,
)

DEFAULT_TABLE_BOX = box.SIMPLE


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
