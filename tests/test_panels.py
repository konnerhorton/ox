"""Laying out a PanelsResult (repl-summary)."""

import io

from rich.console import Console

from ox.cli import render_result
from ox.render import panels_renderable
from ox.plugins import Panel, PanelsResult, TableResult, TextResult, has_data


def _render(result: PanelsResult, width: int) -> str:
    out = io.StringIO()
    Console(file=out, width=width, color_system=None).print(panels_renderable(result))
    return out.getvalue()


def _two_tables() -> PanelsResult:
    return PanelsResult(
        (
            Panel(
                "movements -n 2", TableResult(["movement"], [("squat",), ("bench",)])
            ),
            Panel("progress -n 1", TableResult(["session"], [("lower-a",)])),
        )
    )


def _title_line(text: str, title: str) -> int:
    return next(i for i, line in enumerate(text.splitlines()) if title in line)


# AC 10
def test_wide_terminal_puts_panels_side_by_side():
    text = _render(_two_tables(), 200)
    assert _title_line(text, "movements -n 2") == _title_line(text, "progress -n 1")
    assert "row(s)" not in text


# AC 10
def test_narrow_terminal_stacks_panels():
    wide = "x" * 25  # two such panels can't share 40 columns
    result = PanelsResult(
        (
            Panel("movements -n 2", TableResult(["movement"], [(wide,)])),
            Panel("progress -n 1", TableResult(["session"], [(wide,)])),
        )
    )
    text = _render(result, 40)
    assert _title_line(text, "movements -n 2") < _title_line(text, "progress -n 1")
    assert "row(s)" not in text


# AC 8
def test_panel_with_no_data_says_so():
    text = _render(
        PanelsResult((Panel("weighin -o stats", TableResult(["a"], [])),)), 80
    )
    assert "no data" in text


def test_panel_error_shows_in_place():
    text = _render(PanelsResult((Panel("x", error="error: RuntimeError: boom"),)), 80)
    assert "error: RuntimeError: boom" in text
    assert "no data" not in text


# AC 9
def test_table_warnings_are_counted_under_the_table():
    one = TableResult(["a"], [("x",)], warnings=("w1",))
    two = TableResult(["a"], [("x",)], warnings=("w1", "w2"))
    text = _render(PanelsResult((Panel("mix", one),)), 120)
    assert "1 warning: run 'mix' to see it" in text
    assert "w1" not in text
    text = _render(PanelsResult((Panel("mix", two),)), 120)
    assert "2 warnings: run 'mix' to see them" in text


def test_title_brackets_are_not_markup():
    text = _render(PanelsResult((Panel("[bold]x", TextResult("hi")),)), 80)
    assert "[bold]x" in text


# AC 5
def test_no_panels_prints_on_stderr(capsys):
    render_result(PanelsResult(()))
    captured = capsys.readouterr()
    assert "No panels." in captured.err
    assert captured.out == ""


def test_panels_on_stdout_warnings_on_stderr(capsys):
    render_result(PanelsResult(_two_tables().panels, warnings=("summary config: x",)))
    captured = capsys.readouterr()
    assert "movements -n 2" in captured.out
    assert "summary config: x" in captured.err
    assert "summary config" not in captured.out


def test_has_data():
    assert not has_data(None)
    assert not has_data(TableResult(["a"], []))
    assert not has_data(TextResult("  \n"))
    assert has_data(TextResult("x"))


def test_rows_pack_panels_at_their_own_widths():
    """Narrow, wide, wide, narrow at width 100: a grid would align the columns
    at 60 + 60 and stack all four; rows fit two panels each."""
    result = PanelsResult(
        tuple(
            Panel(f"p{i}", TextResult("x" * n)) for i, n in enumerate((14, 54, 54, 14))
        )
    )
    text = _render(result, 100)
    assert _title_line(text, "p0") == _title_line(text, "p1")
    assert _title_line(text, "p2") == _title_line(text, "p3")
    assert _title_line(text, "p1") < _title_line(text, "p2")
