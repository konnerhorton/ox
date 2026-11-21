"""Tests for ox.cli output rendering."""

import sqlite3

from ox.cli import render_result, show_query
from ox.plugins import TableResult


def test_table_cells_are_plain_text(capsys):
    """Square brackets in a cell are data, not rich markup."""
    render_result(TableResult(columns=["format"], rows=[("emom [interval]",)]))
    assert "emom [interval]" in capsys.readouterr().out


def test_query_cells_are_plain_text(capsys):
    show_query(sqlite3.connect(":memory:"), "SELECT '[pr] felt strong' AS note")
    assert "[pr] felt strong" in capsys.readouterr().out


# movements AC 10, 13
def test_table_warnings_print_above_the_table(capsys):
    render_result(TableResult(["a"], [("x",)], warnings=("first", "second")))
    out = capsys.readouterr().out
    assert out.index("first") < out.index("second") < out.index("x")


def test_table_warnings_print_with_no_rows(capsys):
    render_result(TableResult(["a"], [], warnings=("careful",)))
    out = capsys.readouterr().out
    assert out.index("careful") < out.index("No results.")


def test_table_warning_markup_prints_literally(capsys):
    render_result(TableResult(["a"], [], warnings=("[red]not markup",)))
    assert "[red]not markup" in capsys.readouterr().out


def test_table_without_warnings_is_unchanged(capsys):
    result = TableResult(["a"], [("x",)])
    assert result.warnings == ()
    render_result(result)
    out = capsys.readouterr().out
    assert next(line for line in out.splitlines() if line.strip()).strip() == "a"
    assert "1 row(s)" in out
