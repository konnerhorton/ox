"""The one-shot form `ox <file> <command> [args...]` and the dispatch it shares with the REPL."""

import pytest

from tests.repl_driver import drive

ENTER = "\r"

LOG = """\
2025-01-03 T squat: 185lb 5x5
2025-01-10 T squat: 195lb 5x5

@session
date: 2025-01-08
name: Upper Day
bench-press: 140lb 5x5
@end

2025-01-01 query "squats" "SELECT date FROM training WHERE movement_name = 'squat' ORDER BY date"

@plugin "boom.py"
@plugin "bad.py"
@plugin "warn.py"
@plugin "echo.py"
"""

PLUGIN = """\
from ox.plugins import TableResult, TextResult


def fn(ctx, session=None):
    {body}


def register():
    return {{
        "name": "{name}",
        "fn": fn,
        "description": "test plugin",
        "params": [{{"name": "session", "type": str, "required": False}}],
    }}
"""

PLUGIN_BODIES = {
    "boom": 'raise RuntimeError("boom")',
    "bad": 'raise ValueError("bad value")',
    "warn": 'return TableResult(["a"], [("tablecell",)], warnings=("careful",))',
    "echo": "return TextResult(session)",
}


@pytest.fixture
def log_path(tmp_path):
    for name, body in PLUGIN_BODIES.items():
        (tmp_path / f"{name}.py").write_text(PLUGIN.format(name=name, body=body))
    path = tmp_path / "log.ox"
    path.write_text(LOG)
    return path


# AC 6: a plugin that raises doesn't end the REPL
def test_repl_survives_a_plugin_error(log_path):
    out = drive(log_path, ["boom" + ENTER, "tables" + ENTER, "exit" + ENTER])
    assert "error: RuntimeError: boom" in out
    assert "training" in out.split("error: RuntimeError: boom")[1]  # `tables` ran
    assert "Goodbye!" in out


# AC 10, REPL half
def test_repl_plugin_help(log_path):
    out = drive(log_path, ["volume --help" + ENTER, "exit" + ENTER])
    assert "Usage: volume -m/--movement <movement>" in out
