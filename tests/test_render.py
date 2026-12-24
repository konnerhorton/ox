"""How results look in the TUI's panels (docs/work/tui-panels.md AC 3, decision 2)."""

import pytest
from rich.console import Console
from rich.text import Text

from ox.plugins import Panel, PlotResult, TableResult, TextResult
from ox.render import brief_lines, brief_renderable, full_renderable

MIX = "strength 60%, conditioning 30%, skill 10%"


def _brief(*lines: str) -> TextResult:
    return TextResult("text", brief=lines)


def _plain(renderable, width: int = 60) -> str:
    console = Console(width=width, color_system=None)
    with console.capture() as capture:
        console.print(renderable)
    return capture.get()


# AC 3
@pytest.mark.parametrize(
    "width, lines",
    [
        (41, [MIX]),
        (32, ["strength 60%, conditioning 30%", "skill 10%"]),
        (24, ["strength 60%", "conditioning 30% …"]),
    ],
)
def test_a_long_line_breaks_after_a_comma(width, lines):
    assert brief_lines(_brief(MIX), width) == lines


@pytest.mark.parametrize(
    "brief, width, lines",
    [
        # A third line is ignored, and a second line leaves no room to break into
        (("a", "b", "c"), 10, ["a", "b"]),
        (("run 20, swing 17, dip 15", "b"), 18, ["run 20, swing 17 …", "b"]),
        # A single item too long is cut
        (("0123456789",), 6, ["01234…"]),
        (("0123456789, ab",), 6, ["01234…", "ab"]),
        # ` …` itself doesn't fit after the last item left
        (("x", "abcdef, gh"), 6, ["x", "abcde…"]),
        (("x", "abcdef, gh"), 7, ["x", "abcdef…"]),
        # Wide characters take two cells
        (("日本語",), 5, ["日本…"]),
    ],
)
def test_brief_layout(brief, width, lines):
    assert brief_lines(_brief(*brief), width) == lines


@pytest.mark.parametrize(
    "result, lines",
    [
        (
            TableResult(["a", "b"], [("run", 3), ("swing", ""), ("dip", 1)]),
            ["run  3", "swing"],
        ),
        (TextResult("\n[bold]one[/bold], a\n\n  two\nthree"), ["one, a", "  two"]),
        (PlotResult(["", Text("top", style="red"), "  ", "axis"]), ["top", "axis"]),
        (TextResult("a line that's too long"), ["a line that…"]),
    ],
)
def test_without_a_brief_the_first_lines_show(result, lines):
    assert brief_lines(result, 12) == lines


def test_brief_renderable():
    error = Panel("x", error="unknown plugin: something with a long name")
    text = brief_renderable(error, 16)
    assert text.style == "red"
    assert text.plain == "unknown plugin:\nsomething with …"
    assert brief_renderable(Panel("x"), 16).plain == "no data"
    assert brief_renderable(Panel("x", TableResult(["a"], [])), 16).plain == "no data"
    assert brief_renderable(Panel("x", _brief("a", "b")), 16).plain == "a\nb"


def test_full_renderable_puts_warnings_below():
    table = TableResult(["a"], [("[x]",)], warnings=("first [y]", "second"))
    out = _plain(full_renderable(Panel("t", table)))
    assert "row(s)" not in out
    lines = [line.strip() for line in out.splitlines() if line.strip()]
    assert lines[0] == "a"
    assert lines[-3:] == ["[x]", "first [y]", "second"]


def test_full_renderable_other_cases():
    assert _plain(full_renderable(Panel("t", error="[x] bad"))) == "[x] bad\n"
    empty = TableResult(["a"], [], warnings=("careful",))
    assert _plain(full_renderable(Panel("t", empty))) == "no data\ncareful\n"
    assert _plain(full_renderable(Panel("t", TextResult("[/oops]")))) == "[/oops]\n"
    plot = PlotResult(["0123456789", Text("[ab]", style="red")])
    assert _plain(full_renderable(Panel("t", plot)), 6) == "012345\n[ab]\n"


def test_spare_columns_go_only_when_the_table_is_too_wide():
    table = TableResult(
        ["name", "a", "b", "c"], [("x" * 10, 1, 2, 3)], spare=("a", "c", "gone")
    )

    def headings(width: int) -> list[str]:
        return _plain(full_renderable(Panel("t", table)), width).split()[:4]

    widths = {w: [h for h in headings(w) if h in "abc"] for w in range(18, 32)}
    assert widths[31] == ["a", "b", "c"]
    assert widths[18] == ["b"]
    assert ["a", "b"] in widths.values()  # the last spare column goes first
