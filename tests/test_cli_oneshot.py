"""The one-shot form `ox <file> <command> [args...]` and the dispatch it shares with the REPL."""

from importlib.metadata import version as _pkg_version

import pytest
from click.testing import CliRunner

from ox.cli import cli
from ox.load import load_log
from tests.repl_driver import drive, run

ENTER, CLEAR, CTRL_D = "\r", "\x15", "\x04"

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


# docs/work/log-loading.md AC 12
def test_failed_reload_keeps_the_logs_own_plugin(log_path):
    from ox.cli import Session, dispatch, reload_session

    state = Session(load_log(log_path))
    log_path.write_bytes(b"\xff")  # not UTF-8, and no @plugin line
    assert reload_session(state) is False
    assert dispatch(state, "echo", "--session x") == 0
    state.loaded.db.close()


# AC 10, REPL half
def test_repl_plugin_help(log_path):
    out = drive(log_path, ["volume --help" + ENTER, "exit" + ENTER])
    assert "Usage: volume -m/--movement <movement>" in out


def oneshot(*argv):
    return CliRunner().invoke(cli, [str(a) for a in argv])


# AC 1
def test_plugin_oneshot_matches_repl(log_path):
    result = oneshot(log_path, "volume", "-m", "squat")
    assert result.exit_code == 0, result.stderr
    assert "195" in result.stdout
    assert result.stdout in drive(log_path, ["volume -m squat" + ENTER, "exit" + ENTER])
    assert "Load" not in result.stdout + result.stderr


# AC 2
def test_query_quoted_or_not(log_path):
    quoted = oneshot(log_path, "query", "SELECT 1 AS x")
    unquoted = oneshot(log_path, "query", "SELECT", "1", "AS", "x")
    assert quoted.exit_code == unquoted.exit_code == 0
    assert quoted.stdout == unquoted.stdout
    assert ["x", "1", "1", "row(s)"] == [
        w for w in quoted.stdout.split() if not w.startswith("─")
    ]


def test_plugin_arg_with_a_space(log_path):
    result = oneshot(log_path, "echo", "--session", "upper day")
    assert result.exit_code == 0
    assert result.stdout.strip() == "upper day"


# AC 3
def test_stored_query(log_path):
    result = oneshot(log_path, "query", "squats")
    assert result.exit_code == 0
    assert "2025-01-03" in result.stdout and "2025-01-10" in result.stdout


# AC 4
@pytest.mark.parametrize(
    "argv, message",
    [
        (["bogus"], "Unknown command: bogus"),
        (["volume", "--bogus"], "Unknown flag: --bogus"),
        (["volume"], "Usage: volume -m/--movement"),
        (["volume", "-m"], "-m requires a value"),
        (["query"], "Usage: query"),
        (["query", "nosuch"], "Unknown query 'nosuch'"),
        (["reload"], "reload works only in the REPL"),
        (["help"], "help works only in the REPL"),
        (["exit"], "exit works only in the REPL"),
        (["quit"], "quit works only in the REPL"),
        (["add", "now"], "Usage: add"),
        (["tui", "extra"], "Usage: ox [FILE] tui"),
    ],
)
def test_usage_errors(log_path, argv, message):
    result = oneshot(log_path, *argv)
    assert result.exit_code == 2
    assert message in result.stderr
    assert result.stdout == ""


def test_missing_file(tmp_path):
    result = oneshot(tmp_path / "missing.ox", "volume", "-m", "squat")
    assert result.exit_code == 2
    assert "does not exist" in result.stderr
    assert result.stdout == ""


# AC 5
@pytest.mark.parametrize(
    "argv, message",
    [
        (["query", "SELECT", "nope"], "SQL error: no such column: nope"),
        (["bad"], "bad value"),
        (["boom"], "error: RuntimeError: boom"),
    ],
)
def test_failures(log_path, argv, message):
    result = oneshot(log_path, *argv)
    assert result.exit_code == 1
    assert message in result.stderr
    assert result.stdout == ""


def test_load_error(tmp_path):
    path = tmp_path / "log.ox"
    path.write_bytes(b'2025-01-03 note "caf\xe9"\n')  # not UTF-8
    result = oneshot(path, "plugins")
    assert result.exit_code == 1
    assert result.stderr == f"✗ can't read {path}: it isn't UTF-8 text\n"
    assert result.stdout == ""


# AC 7, and docs/work/log-loading.md AC 13 and 14
CLEAN = "2025-01-03 T squat: 185lb 5x5\n"
A_WARNING = '2025-01-04 T rün: 100m/200m 3x1 "é"\n'
AN_ERROR = '2025-01-05 note "é" x\n'
LISTS = "warning: distance lists 2 values for 3 sets; the last repeats"


def write_log(tmp_path, text: str, include: str = ""):
    """A log in a folder whose path is longer than any terminal line in the tests."""
    folder = tmp_path / ("long" * 30)
    folder.mkdir()
    (folder / "inc.ox").write_text(include)
    path = folder / "log.ox"
    path.write_text(text)
    return path


def test_lint_without_issues(tmp_path):
    result = oneshot(write_log(tmp_path, CLEAN), "lint")
    assert (result.exit_code, result.stdout, result.stderr) == (
        0,
        "No issues found.\n",
        "",
    )


def test_lint_warning(tmp_path):
    path = write_log(tmp_path, CLEAN + A_WARNING)
    result = oneshot(path, "lint")
    assert (result.exit_code, result.stderr) == (0, "")
    assert result.stdout == f"{path}:2:19: {LISTS}\n"


def test_lint_errors_and_an_include(tmp_path):
    block = "@session\ndate: 2025-01-06\ndip: BW 5x5\n"
    text = CLEAN + AN_ERROR + '@include "inc.ox"\n' + block
    path = write_log(tmp_path, text, "\n" * 99 + AN_ERROR + A_WARNING)
    result = oneshot(path, "lint")
    assert (result.exit_code, result.stderr) == (1, "")
    include = path.parent / "inc.ox"
    assert result.stdout.splitlines() == [
        f"{path}:2:21: Syntax error (line 2 left out)",
        f"{path}:4:1: `@session` block is missing `@end` (lines 4–6 left out)",
        f"{include}:100:21: Syntax error (line 100 left out)",
        f"{include}:101:19: {LISTS}",
    ]


@pytest.mark.parametrize(
    "text, counts",
    [
        (AN_ERROR * 2, "2 errors: parts of the log are left out."),
        (AN_ERROR, "1 error: parts of the log are left out."),
        (A_WARNING, "1 warning."),
        (
            A_WARNING + AN_ERROR * 2,
            "2 errors, 1 warning: parts of the log are left out.",
        ),
    ],
)
@pytest.mark.parametrize("command, code", [("volume -m squat", 0), ("bogus", 2)])
def test_other_commands_count_the_issues(tmp_path, text, counts, command, code):
    path = write_log(tmp_path, CLEAN + text)
    result = oneshot(path, *command.split())
    assert result.stderr.splitlines()[0] == f"{counts} Run 'ox {path} lint'."
    assert "left out" not in result.stdout
    assert result.exit_code == code
    path.write_text(CLEAN)
    clean = oneshot(path, *command.split())
    assert (clean.stdout, clean.exit_code) == (result.stdout, code)
    assert "Run 'ox" not in clean.stderr


def test_the_repl_counts_the_issues(tmp_path):
    path = write_log(tmp_path, CLEAN + AN_ERROR)
    result = run(path, ["reload" + ENTER, "exit" + ENTER])
    line = "1 error: parts of the log are left out. Run 'lint'."
    assert result.stderr.splitlines().count(line) == 2


# AC 8
def test_table_warnings_on_stderr(log_path):
    result = oneshot(log_path, "warn")
    assert result.exit_code == 0
    assert "careful" in result.stderr and "careful" not in result.stdout
    assert "tablecell" in result.stdout


def test_empty_result_leaves_stdout_empty(log_path):
    result = oneshot(log_path, "query", "SELECT 1 WHERE 0")
    assert result.exit_code == 0
    assert "No results." in result.stderr
    assert result.stdout == ""


def test_lint_shows_plugin_problems(tmp_path):
    path = tmp_path / "log.ox"
    path.write_text(CLEAN + '@plugin "nope" "{}"\n')
    result = oneshot(path, "lint")
    assert result.exit_code == 1
    assert "config for unknown plugin 'nope'" in result.stdout


# AC 9
@pytest.mark.parametrize("line", ["plugins", "tables", "tables -h"])
def test_other_commands_match_repl(log_path, line):
    result = oneshot(log_path, *line.split())
    assert result.exit_code == 0
    assert result.stdout.strip()
    assert result.stdout in drive(log_path, [line + ENTER, "exit" + ENTER])


# AC 10
def test_plugin_help(log_path):
    result = oneshot(log_path, "volume", "--help")
    assert result.exit_code == 0
    assert result.stdout.startswith("Usage: volume -m/--movement <movement>")


# AC 11
ADD_KEYS = [
    CLEAR + "2025-03-01" + ENTER,  # date
    ENTER,  # name
    "curl: 30lb 3x10" + ENTER,
    ENTER,  # end movements
    ENTER,  # srpe
    ENTER,  # note
    ENTER,  # confirm
]


def test_add_oneshot(log_path):
    result = run(log_path, ADD_KEYS, argv=[str(log_path), "add"])
    assert result.exit_code == 0, result.output
    assert "Added 2025-03-01 session to" in result.stdout
    assert log_path.read_text().endswith("2025-03-01 T curl: 30lb 3x10\n")
    assert "Load" not in result.output


def test_add_oneshot_cancelled(log_path):
    before = log_path.read_bytes()
    result = run(log_path, [CTRL_D], argv=[str(log_path), "add"])
    assert result.exit_code == 1
    assert "Cancelled." in result.output
    assert log_path.read_bytes() == before


def test_add_needs_a_terminal(log_path):
    before = log_path.read_bytes()
    result = oneshot(log_path, "add")
    assert result.exit_code == 1
    assert "add needs a terminal" in result.stderr
    assert log_path.read_bytes() == before


# tui AC 13
def test_tui_needs_a_terminal(log_path):
    result = oneshot(log_path, "tui")
    assert result.exit_code == 1
    assert "tui needs a terminal" in result.stderr


def test_tui_in_the_repl_dispatch(log_path):
    from ox.cli import Session, dispatch

    loaded = load_log(log_path)
    try:
        code = dispatch(Session(loaded), "tui", "")
    finally:
        loaded.db.close()
    assert code == 2


def test_tui_typed_at_the_repl(log_path):
    out = drive(log_path, ["tui" + ENTER, "exit" + ENTER])
    assert f"tui works only from the shell: ox {log_path} tui" in out
    assert "Type 'help' for available commands" not in out


# AC 12
def test_no_arguments():
    result = CliRunner().invoke(cli, [])
    assert result.exit_code == 2
    assert "No log named, and no config file at " in result.stderr


def test_command_without_file(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    result = CliRunner().invoke(cli, ["volume", "-m", "squat"])
    assert result.exit_code == 2
    assert "No log named, and no config file at " in result.stderr


def test_any_file_name_opens(tmp_path):
    path = tmp_path / "notes.txt"
    path.write_text(CLEAN)
    result = run(path, ["exit" + ENTER])
    assert result.exit_code == 0
    assert "Goodbye!" in result.stdout


# AC 13
def test_help_and_version():
    result = CliRunner().invoke(cli, ["--help"])
    assert result.exit_code == 0
    assert "[FILE] [COMMAND [ARGS]...]" in result.stdout
    for command in ("<plugin>", "query", "lint", "tables", "plugins", "add", "edit"):
        assert f"\n    {command} " in result.stdout
    version = CliRunner().invoke(cli, ["--version"])
    assert version.exit_code == 0
    assert _pkg_version("ox-train") in version.stdout
