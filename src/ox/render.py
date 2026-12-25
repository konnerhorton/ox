"""How a plugin's result looks: in the REPL and one-shot commands, and in the TUI.
And how a log's issues read, in `lint` and in the line that counts them.

`render_result` prints one for the command line. In the TUI, `brief_renderable`
is what a small panel shows and `full_renderable` what the main pane shows.
"""

import textwrap
from collections.abc import Sequence

from rich import box
from rich.cells import cell_len, set_cell_size
from rich.console import Console, ConsoleOptions, Group, RenderableType
from rich.errors import MarkupError
from rich.measure import Measurement
from rich.panel import Panel as RichPanel
from rich.table import Table
from rich.text import Text

from ox.data import Issue
from ox.plugins import (
    Panel,
    PanelsResult,
    PlotResult,
    TableResult,
    TextResult,
    has_data,
)

DEFAULT_TABLE_BOX = box.SIMPLE


def issue_line(issue: Issue) -> str:
    """An issue as `lint` prints it: where it is, what's wrong, what's left out."""
    where = f"{issue.file}:{issue.line}:{issue.col + 1}"  # columns from 1, as editors
    kind = "warning: " if issue.severity == "warning" else ""
    text = f"{where}: {kind}{issue.message}"
    if issue.left_out is None:
        return text
    first, last = issue.left_out
    lines = f"line {first}" if first == last else f"lines {first}–{last}"
    return f"{text} ({lines} left out)"


def issue_counts(issues: Sequence[Issue]) -> str:
    """How many issues there are, as a sentence, or "" with none."""
    errors = sum(i.severity == "error" for i in issues)
    counts = [(errors, "error"), (len(issues) - errors, "warning")]
    text = ", ".join(f"{n} {word}{'s' * (n != 1)}" for n, word in counts if n)
    if errors:
        return f"{text}: parts of the log are left out."
    return f"{text}." if text else ""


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


def render_result(result, out: Console, err: Console) -> None:
    """Print a plugin result on `out`; warnings and `No results.` go to `err`."""
    if isinstance(result, (TableResult, PanelsResult)):
        for warning in result.warnings:
            err.print(warning, style="yellow", markup=False)
    if isinstance(result, PanelsResult):
        if not result.panels:
            err.print("No panels.", markup=False)
            return
        out.print(panels_renderable(result))
        out.print()
    elif isinstance(result, TableResult):
        if not result.rows:
            err.print("[yellow]No results.[/yellow]\n")
            return
        out.print(result_renderable(result))
        out.print()
    elif isinstance(result, TextResult):
        out.print(result_renderable(result))
    elif isinstance(result, PlotResult):
        out.print(result_renderable(result))
        out.print()


BRIEF_LINES = 2
_ITEM_SEPARATOR = ", "


def _cut(text: str, width: int) -> str:
    """`text`, ending in `…` if it had to be cut to `width`."""
    if cell_len(text) <= width:
        return text
    return set_cell_size(text, max(0, width - 1)).rstrip() + "…"


def _fit_items(line: str, width: int) -> str:
    """`line` with whole items dropped from its end until it fits, then ` …`."""
    if cell_len(line) <= width:
        return line
    items = line.split(_ITEM_SEPARATOR)
    while len(items) > 1:
        items.pop()
        shorter = _ITEM_SEPARATOR.join(items) + " …"
        if cell_len(shorter) <= width:
            return shorter
    # A lone item that fits only without the ` …` is cut too, to show there's more
    return _cut(items[0] + " …" if items[0] != line else line, width)


def _markup(text: str) -> Text:
    """Text a plugin wrote for `Console.print`, where `[bold]` is markup."""
    try:
        return Text.from_markup(text)
    except MarkupError:
        return Text(text)


def _first_lines(result) -> list[str]:
    """The start of a result with no brief: two table rows, or two non-blank lines."""
    if isinstance(result, TableResult):
        return [
            "  ".join(str(v) for v in row if v is not None and v != "")
            for row in result.rows[:BRIEF_LINES]
        ]
    if isinstance(result, TextResult):
        lines = _markup(result.text).plain.splitlines()
    elif isinstance(result, PlotResult):
        lines = [str(line) for line in result.lines]
    else:
        lines = []
    return [line.rstrip() for line in lines if line.strip()][:BRIEF_LINES]


def brief_lines(result, width: int) -> list[str]:
    """What a panel `width` columns wide shows of a result, in at most two lines.

    Each string of the result's brief is a line. One too long breaks after a
    comma into the second line, if that's free; items that still don't fit are
    dropped whole and the line ends in ` …`. A result with no brief shows its
    first lines, cut to fit.
    """
    brief = getattr(result, "brief", ())
    if not brief:
        return [_cut(line, width) for line in _first_lines(result)]
    if isinstance(brief, str):  # a plugin that forgot the tuple
        brief = (brief,)
    lines = [" ".join(str(line).split()) for line in brief[:BRIEF_LINES]]
    if len(lines) == 1 and cell_len(lines[0]) > width:
        items = lines[0].split(_ITEM_SEPARATOR)
        n = 1
        while cell_len(_ITEM_SEPARATOR.join(items[: n + 1])) <= width:
            n += 1
        lines = [_ITEM_SEPARATOR.join(part) for part in (items[:n], items[n:]) if part]
    return [_fit_items(line, width) for line in lines]


def brief_renderable(panel: Panel, width: int) -> Text:
    """What a small panel shows: its error in red, `no data`, or the brief."""
    if panel.error is not None:
        lines = textwrap.wrap(
            panel.error, max(width, 2), max_lines=BRIEF_LINES, placeholder=" …"
        )
        return Text("\n".join(lines), style="red", no_wrap=True)
    if not has_data(panel.result):
        return Text("no data", style="dim")
    return Text("\n".join(brief_lines(panel.result, width)), no_wrap=True)


class _FittedTable:
    """A table without as many of its `spare` columns as it takes to fit."""

    def __init__(self, result: TableResult):
        self.result = result

    def __rich_console__(self, console: Console, options: ConsoleOptions):
        columns, rows = self.result.columns, self.result.rows
        spare = [c for c in self.result.spare if c in columns]
        while True:
            table = result_renderable(TableResult(columns, rows), footer=False)
            unlimited = options.update(width=10_000)
            needed = Measurement.get(console, unlimited, table).maximum
            if not spare or needed <= options.max_width:
                yield table
                return
            i = columns.index(spare.pop())
            columns = [*columns[:i], *columns[i + 1 :]]
            rows = [(*row[:i], *row[i + 1 :]) for row in rows]


def full_renderable(panel: Panel) -> RenderableType:
    """What the main pane shows: the whole result, then its warnings in full."""
    if panel.error is not None:
        return Text(panel.error, style="red")
    result = panel.result
    if not has_data(result):
        body = Text("no data", style="dim")
    elif isinstance(result, TextResult):
        body = _markup(result.text)
    elif isinstance(result, PlotResult):
        body = Text("\n", no_wrap=True, overflow="crop").join(
            line if isinstance(line, Text) else Text(line) for line in result.lines
        )
    else:
        body = _FittedTable(result)
    warnings = getattr(result, "warnings", ())
    return Group(body, *(Text(w, style="yellow") for w in warnings))
