"""Running ox on the default log (docs/work/default-log.md acceptance criteria)."""

from pathlib import Path

import pytest
from click.testing import CliRunner

from ox.load import LoadError
from ox.cli import cli
from tests.repl_driver import run

ENTER = "\r"

LOG = """\
2025-01-03 T squat: 185lb 5x5
2025-01-10 T squat: 195lb 5x5
"""


@pytest.fixture
def config(tmp_path, monkeypatch) -> Path:
    """The config file's path, not yet written; the current folder is elsewhere."""
    path = tmp_path / "xdg" / "ox" / "config.toml"
    path.parent.mkdir(parents=True)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    cwd = tmp_path / "elsewhere"
    cwd.mkdir()
    monkeypatch.chdir(cwd)
    return path


@pytest.fixture
def log(tmp_path, config) -> Path:
    """The default log, named by the config file."""
    path = tmp_path / "logs" / "training.ox"
    path.parent.mkdir()
    path.write_text(LOG)
    config.write_text(f'log = "{path}"\n')
    return path


def ox(*argv):
    return CliRunner().invoke(cli, [str(a) for a in argv])


def count(result) -> str:
    """The number `query SELECT count(*) ...` printed."""
    return result.stdout.split()[2]


COUNT = ("query", "SELECT count(*) AS n FROM sessions")


# AC 1
@pytest.mark.parametrize(
    "argv",
    [
        ("volume", "-m", "squat"),
        ("lint",),
        ("plugins",),
        ("tables",),
        ("query", "SELECT 1 AS x"),
    ],
)
def test_same_output_as_naming_the_log(log, argv):
    result = ox(*argv)
    assert result.exit_code == 0, result.stderr
    assert result.stdout
    assert result.stdout == ox(log, *argv).stdout


# AC 2
def test_bare_ox_opens_the_repl(log):
    result = run(None, ["exit" + ENTER], argv=[])
    assert result.exit_code == 0
    assert "Goodbye!" in result.stdout
    assert str(log) in result.stderr.replace("\n", "")


# AC 3
def test_add_writes_the_default_log(log):
    # date, name, one movement, end of movements, srpe, note, confirm
    keys = [ENTER, ENTER, "row: 50kg 3x10" + ENTER, ENTER, ENTER, ENTER, "y" + ENTER]
    result = run(None, keys, argv=["add"])
    assert result.exit_code == 0, result.output
    assert log.read_text().startswith(LOG)
    assert "row: 50kg 3x10" in log.read_text()


def test_add_asks_with_the_full_path(log, monkeypatch):
    labels = []

    def fake_run_add(log_, path, ask, today, echo):
        labels.append(path)

    monkeypatch.setattr("ox.cli.run_add", fake_run_add)
    monkeypatch.setattr("ox.cli.has_terminal", lambda: True)
    ox("add")
    assert labels == [log]  # `add` prints this path in `Append to …?`


# AC 4
def test_tui_opens_the_default_log(log, monkeypatch):
    opened = []
    monkeypatch.setattr("ox.cli.has_screen", lambda: True)
    monkeypatch.setattr("ox.tui.run", lambda file: opened.append(file) or 0)
    assert ox("tui").exit_code == 0
    assert opened == [log]


def test_tui_usage(log):
    result = ox("tui", "extra")
    assert result.exit_code == 2
    assert "Usage: ox [FILE] tui" in result.stderr


# AC 5
@pytest.mark.parametrize("content", [None, "log = ~/x", 'editor = "vi"\n'])
def test_a_named_log_wins(log, config, content):
    Path("other.ox").write_text("2025-01-03 T row: 50kg 3x10\n")
    if content is not None:
        config.write_text(content)
    result = ox("other.ox", *COUNT)
    assert result.exit_code == 0
    assert count(result) == "1"
    assert result.stderr == ""


# AC 6
@pytest.mark.parametrize("name", ["other.ox", "./training.txt", "absolute"])
def test_first_word_is_a_log(log, tmp_path, name):
    if name == "absolute":
        name = str(tmp_path / "notes")
    Path(name).write_text("2025-01-03 T row: 50kg 3x10\n")
    assert count(ox(name, *COUNT)) == "1"
    assert count(ox(*COUNT)) == "2"


@pytest.mark.parametrize("make", [Path.touch, Path.mkdir])
def test_files_dont_change_what_a_command_does(log, make):
    expected = ox("volume", "-m", "squat")
    make(Path("volume"))
    result = ox("volume", "-m", "squat")
    assert result.exit_code == 0
    assert result.stdout == expected.stdout


def test_a_log_after_the_command_is_an_argument(log):
    Path("other.ox").touch()
    result = ox("volume", "other.ox")
    assert result.exit_code == 2
    assert "Usage: volume" in result.stderr


# AC 9
def test_include_and_plugin_from_another_folder(log):
    (log.parent / "more.ox").write_text("2025-01-17 T squat: 200lb 5x5\n")
    (log.parent / "hello.py").write_text(
        "from ox.plugins import TextResult\n"
        "def fn(ctx):\n    return TextResult('hello')\n"
        "def register():\n"
        "    return {'name': 'hello', 'fn': fn, 'description': 'd', 'params': []}\n"
    )
    log.write_text(LOG + '\n@include "more.ox"\n@plugin "hello.py"\n')
    assert count(ox(*COUNT)) == "3"
    assert ox("hello").stdout.strip() == "hello"


# AC 10 (the messages' text: test_config.py)
@pytest.mark.parametrize(
    "content, message",
    [
        (None, "No log named, and no config file at {config}.\nName a log: "),
        ("folder", "{config}: can't read it: "),
        ("log = ~/x.ox", "{config}: not valid TOML: "),
        ("", "{config}: no log set. "),
        ("log = 3", "{config}: log must be a path in quotes"),
        ('log = "nosuch.ox"', "{config}: log is {config.parent}/nosuch.ox, which "),
        ('log = "/"', "{config}: log is /, which is a folder"),
    ],
)
@pytest.mark.parametrize("argv", [(), ("volume", "-m", "squat"), ("tui",)])
def test_config_errors(config, content, message, argv):
    if content == "folder":
        config.mkdir()
    elif content is not None:
        config.write_text(content)
    result = ox(*argv)
    assert result.exit_code == 2
    assert result.stderr.startswith(message.format(config=config))
    assert result.stdout == ""


@pytest.mark.parametrize("name, message", [("missing.ox", "exist"), ("./", "is a dir")])
def test_named_log_errors(log, name, message):
    result = ox(name, "volume", "-m", "squat")
    assert result.exit_code == 2
    assert "Invalid value for 'FILE'" in result.stderr
    assert message in result.stderr
    assert result.stdout == ""


# AC 11
def test_unknown_key_warns(log, config):
    expected = ox("volume", "-m", "squat")
    config.write_text(config.read_text() + 'editor = "vi"\n')
    result = ox("volume", "-m", "squat")
    assert result.stderr == f"{config}: unknown key: editor\n"
    assert (result.stdout, result.exit_code) == (expected.stdout, 0)


# AC 17
@pytest.mark.parametrize("content", [None, "log = ~/x"])
def test_help_and_version_without_a_log(config, content):
    if content is not None:
        config.write_text(content)
    result = ox("--help")
    assert result.exit_code == 0
    assert "[FILE] [COMMAND [ARGS]...]" in result.stdout
    assert "~/.config/ox/config.toml" in result.stdout
    assert result.stderr == ""
    assert ox("--version").exit_code == 0


# AC 18
def test_config_file_is_never_written(log, config):
    before = config.read_bytes()
    ox("volume", "-m", "squat")
    ox("lint")
    run(None, ["exit" + ENTER], argv=[])
    assert config.read_bytes() == before
    config.unlink()
    ox("volume", "-m", "squat")
    ox(log, "lint")
    assert list(config.parent.iterdir()) == []


# AC 12
HINT = "To use the file Training.txt as the log, write ./Training.txt"


@pytest.mark.parametrize("has_config", [True, False])
def test_hint_for_a_log_without_the_extension(log, config, has_config):
    if not has_config:
        config.unlink()
    Path("Training.txt").write_text(LOG)
    result = ox("Training.txt", "mix")
    assert result.exit_code == 2
    assert result.stderr.splitlines()[-1] == HINT
    assert result.stdout == ""


def test_no_hint_without_such_a_file(log, config):
    result = ox("bogus")
    assert result.exit_code == 2
    assert result.stderr == "Unknown command: bogus\n"
    Path("volume").touch()  # a known command used wrongly isn't a log
    assert "To use the file" not in ox("volume").stderr
    Path("bogus").touch()  # nor is a word after a named log
    assert "To use the file" not in ox(log, "bogus").stderr


# AC 16
def test_repl_prints_a_command_that_works(config):
    Path("training.txt").write_text(LOG)
    result = run(None, ["tui" + ENTER, "exit" + ENTER], argv=["./training.txt"])
    assert "tui works only from the shell: ox ./training.txt tui\n" in result.stderr


@pytest.fixture
def editor(monkeypatch):
    """Records each editor command line instead of running it."""
    calls = []
    monkeypatch.setattr("ox.cli.run_editor", lambda argv: calls.append(argv) or 0)
    monkeypatch.delenv("VISUAL", raising=False)
    monkeypatch.setenv("EDITOR", "vi -u NONE")
    return calls


# AC 13
def test_edit_opens_the_end_of_the_log(log, editor, monkeypatch):
    result = ox("edit")
    assert (result.exit_code, result.output) == (0, "")
    assert editor == [["vi", "-u", "NONE", "+2", str(log.resolve())]]
    monkeypatch.setenv("VISUAL", "nano")
    Path("other.ox").write_text("")
    assert ox("other.ox", "edit").exit_code == 0
    assert editor[1] == ["nano", "+1", str(Path("other.ox").resolve())]


# AC 14
def test_edit_doesnt_load_the_log(log, editor, monkeypatch):
    def fail(file):
        raise LoadError("broken")

    monkeypatch.setattr("ox.cli.load_log", fail)
    assert ox("lint").exit_code == 1
    assert ox("edit").exit_code == 0
    assert len(editor) == 1


# AC 15
@pytest.mark.parametrize(
    "value, message",
    [
        ("", "set $EDITOR (or $VISUAL) to edit\n"),
        ("vi 'x", "couldn't read $VISUAL or $EDITOR: "),
        ("nosuch-editor", "couldn't run nosuch-editor: "),
        ("sh -c 'exit 3'", "sh exited with 3\n"),
    ],
)
def test_edit_failures(log, monkeypatch, value, message):
    monkeypatch.delenv("VISUAL", raising=False)
    monkeypatch.setenv("EDITOR", value)
    result = ox("edit")
    assert result.exit_code == 1
    assert result.stderr.startswith(message)
    assert result.stdout == ""


def test_edit_usage(log, editor):
    result = ox("edit", "now")
    assert (result.exit_code, result.stderr) == (2, "Usage: ox [FILE] edit\n")
    assert editor == []


def test_edit_typed_at_the_repl(log, editor):
    result = run(None, ["edit" + ENTER, "tables" + ENTER, "exit" + ENTER], argv=[])
    assert f"edit works only from the shell: ox {log} edit\n" in result.stderr
    assert "training" in result.stdout  # `tables` ran
    assert "Type 'help' for available commands" not in result.stdout
    assert editor == []
