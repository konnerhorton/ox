"""The config file that names the default log (docs/work/default-log.md acceptance criteria)."""

from pathlib import Path

import pytest

from ox.config import ConfigError, config_path, default_log, log_argument


@pytest.fixture
def home(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    return home


@pytest.fixture
def config(tmp_path):
    """The config file's path in its own XDG folder, not yet written."""
    path = tmp_path / "xdg" / "ox" / "config.toml"
    path.parent.mkdir(parents=True)
    return path


def env(config: Path) -> dict[str, str]:
    return {"XDG_CONFIG_HOME": str(config.parent.parent)}


def error(config: Path) -> str:
    with pytest.raises(ConfigError) as e:
        default_log(env(config))
    return str(e.value)


# AC 7
@pytest.mark.parametrize(
    "environ", [{}, {"XDG_CONFIG_HOME": ""}, {"XDG_CONFIG_HOME": "relative/dir"}]
)
def test_config_path_falls_back_to_home(home, environ):
    assert config_path(environ) == home / ".config" / "ox" / "config.toml"


def test_config_path_from_xdg(home, tmp_path):
    environ = {"XDG_CONFIG_HOME": str(tmp_path)}
    assert config_path(environ) == tmp_path / "ox" / "config.toml"


# AC 8
def test_log_expands_home(home, config):
    (home / "x.ox").touch()
    config.write_text('log = "~/x.ox"')
    assert default_log(env(config)) == (home / "x.ox", [])


@pytest.mark.parametrize("value", ["x.ox", "../x.ox"])
def test_relative_log_starts_at_the_config_file(config, tmp_path, monkeypatch, value):
    target = config.parent / value
    target.touch()
    config.write_text(f'log = "{value}"')
    monkeypatch.chdir(tmp_path)
    log, _ = default_log(env(config))
    assert log.is_absolute()
    assert log.samefile(target)


def test_relative_log_with_a_symlinked_config(config, tmp_path):
    dotfiles = tmp_path / "dotfiles"
    dotfiles.mkdir()
    (dotfiles / "config.toml").write_text('log = "x.ox"')
    (dotfiles / "x.ox").touch()
    config.symlink_to(dotfiles / "config.toml")
    assert "doesn't exist" in error(config)
    (config.parent / "x.ox").touch()
    assert default_log(env(config))[0] == config.parent / "x.ox"


# AC 10
def test_no_config_file(config):
    assert error(config) == (
        f"No log named, and no config file at {config}.\n"
        "Name a log: ox training.ox mix\n"
        'Or create the config file with this line: log = "~/logs/training.ox"'
    )


def test_unreadable_config(config):
    config.mkdir()  # reading a folder fails for root too
    assert error(config).startswith(f"{config}: can't read it: ")


@pytest.mark.parametrize("content", [b"log = ~/x.ox", b'log = "\xff.ox"'])
def test_invalid_toml(config, content):
    config.write_bytes(content)
    assert error(config).startswith(f"{config}: not valid TOML: ")


@pytest.mark.parametrize(
    "content, message",
    [
        ("", 'no log set. Add a line like: log = "~/logs/training.ox"'),
        ("log = 3", "log must be a path in quotes"),
        ('log = ""', "log must be a path in quotes"),
        ('log = "/nosuch/x.ox"', "log is /nosuch/x.ox, which doesn't exist"),
        ('log = "~nosuch/x.ox"', "log is ~nosuch/x.ox, which doesn't exist"),
        ('log = "/"', "log is /, which is a folder"),
    ],
)
def test_no_usable_log(config, content, message):
    config.write_text(content)
    assert error(config) == f"{config}: {message}"


# AC 11
def test_unknown_keys_warn(config):
    log = config.parent / "x.ox"
    log.touch()
    config.write_text('editor = "vi"\nlog = "x.ox"\n[colours]\n')
    assert default_log(env(config)) == (
        log,
        [f"{config}: unknown key: editor", f"{config}: unknown key: colours"],
    )


# AC 16
@pytest.mark.parametrize(
    "path, typed",
    [
        ("./training.txt", "./training.txt"),
        ("training.ox", "training.ox"),
        ("logs/training.txt", "logs/training.txt"),
        ("/logs/training", "/logs/training"),
    ],
)
def test_log_argument(path, typed):
    assert log_argument(Path(path)) == typed
