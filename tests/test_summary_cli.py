"""The summary at REPL startup and as a command (docs/work/repl-summary.md)."""

from pathlib import Path

from click.testing import CliRunner

from ox.cli import cli
from tests.repl_driver import drive, run

ENTER = "\r"
EXAMPLES = Path(__file__).parent.parent / "examples"
DEFAULT_TITLES = ["srpe -o load", "progress -n 3", "movements -n 8", "weighin -o stats"]

SESSIONS = """\
@session
date: 2025-01-08
name: lower
squat: 80kg 3x5
@end

@session
date: 2025-01-01
name: lower
squat: 75kg 3x5
@end
"""

BOOM = """\
def fn(ctx):
    raise RuntimeError("boom")


def register():
    return {"name": "boom", "fn": fn, "description": "fails", "params": []}
"""


def _log(tmp_path, config: str | None = None, extra: str = "") -> Path:
    head = f'@plugin "summary" "{config}"\n' if config is not None else ""
    path = tmp_path / "log.ox"
    path.write_text(head + extra + SESSIONS)
    return path


# AC 1
def test_startup_prints_the_default_panels():
    result = run(EXAMPLES / "advanced.ox", ["exit" + ENTER])
    out = result.stdout
    positions = [out.index(title) for title in DEFAULT_TITLES]
    assert positions == sorted(positions)
    assert "─ mix ─" not in out
    assert positions[-1] < out.index("Type 'help'")
    assert "✓ Loaded" in result.stderr
    assert "warning" not in result.stderr.lower()
    for title in DEFAULT_TITLES:
        assert title not in result.stderr


# AC 4
def test_disabled_summary_is_quiet_at_startup_and_runs_as_a_command(tmp_path):
    path = _log(tmp_path, "{'enabled': False}")
    out = drive(path, ["summary" + ENTER, "exit" + ENTER])
    before, after = out.split("Type 'help'")
    assert "progress -n 3" not in before
    assert "progress -n 3" in after

    result = CliRunner().invoke(cli, [str(path), "summary"])
    assert result.exit_code == 0, result.stderr
    assert "progress -n 3" in result.stdout
    assert "movements -n 8" in result.stdout


# AC 5 (startup half)
def test_no_panels_print_nothing_at_startup(tmp_path):
    path = _log(tmp_path, "{'panels': []}")
    result = run(path, ["summary" + ENTER, "exit" + ENTER])
    before = result.output.split("Type 'help'")[0]
    assert "No panels." not in before
    assert "No panels." in result.stderr


def test_log_with_nothing_to_show_opens_quietly(tmp_path):
    path = tmp_path / "log.ox"
    path.write_text('2025-01-10 note "empty"\n')
    out = drive(path, ["exit" + ENTER])
    assert "No panels." not in out
    assert "╭" not in out


def test_bad_config_warns_at_startup(tmp_path):
    result = run(_log(tmp_path, "{'enabeld': False}"), ["exit" + ENTER])
    assert "enabeld" in result.stderr
    assert "progress -n 3" in result.stdout


# AC 7: a failing panel doesn't stop startup
def test_failing_panels_and_the_prompt(tmp_path):
    (tmp_path / "boom.py").write_text(BOOM)
    path = _log(
        tmp_path, "{'panels': ['boom', 'progress -n 1']}", '@plugin "boom.py"\n'
    )
    out = drive(path, ["tables" + ENTER, "exit" + ENTER])
    assert "error: RuntimeError: boom" in out
    assert "lower" in out.split("progress -n 1")[1]
    assert "training" in out.split("Type 'help'")[1]  # `tables` ran


def test_summary_command_exit_zero_with_a_failing_panel(tmp_path):
    (tmp_path / "boom.py").write_text(BOOM)
    path = _log(tmp_path, "{'panels': ['boom']}", '@plugin "boom.py"\n')
    result = CliRunner().invoke(cli, [str(path), "summary"])
    assert result.exit_code == 0
    assert "error: RuntimeError: boom" in result.stdout


def test_user_summary_replaces_the_builtin_at_startup(tmp_path):
    (tmp_path / "mine.py").write_text(
        "from ox.plugins import TextResult\n\n"
        "def register():\n"
        "    return {'name': 'summary', 'fn': lambda ctx: TextResult('my summary'),"
        " 'description': 'x', 'params': []}\n"
    )
    out = drive(_log(tmp_path, extra='@plugin "mine.py"\n'), ["exit" + ENTER])
    assert "my summary" in out.split("Type 'help'")[0]
    assert "progress -n 3" not in out


# AC 12
def test_reload_does_not_reprint(tmp_path):
    out = drive(_log(tmp_path), ["reload" + ENTER, "exit" + ENTER])
    after = out.split("Type 'help'")[1]
    assert "Loaded" in after
    assert "progress -n 3" not in after


# AC 12
def test_add_does_not_reprint(tmp_path):
    path = _log(tmp_path)
    out = drive(
        path,
        [
            "add" + ENTER,
            ENTER,  # date: today
            ENTER,  # name
            "squat: 85kg 3x5" + ENTER,
            ENTER,  # end movements
            ENTER,  # srpe
            ENTER,  # note
            "y" + ENTER,
            "exit" + ENTER,
        ],
    )
    after = out.split("Added ")[1]
    assert "Loaded" in after
    assert "progress -n 3" not in after
    assert "movements -n 8" not in after


def test_help_lists_summary(tmp_path):
    out = drive(_log(tmp_path), ["help" + ENTER, "exit" + ENTER])
    assert "summary" in out.split("Available Commands")[1]
