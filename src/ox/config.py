"""The default log: the user's config file, which names it.

The config file is a pointer to the log and nothing else (SPEC "CLI"). ox reads
it only when the command line names no log, and never writes it.
"""

import os
import tomllib
from pathlib import Path

LOG_LINE = 'log = "~/logs/training.ox"'
"""The line to write in the config file, as the messages show it."""

KEYS = ("log",)


class ConfigError(ValueError):
    """The config file gives no usable log; the message names the file."""


def is_log_argument(word: str) -> bool:
    """Whether the first word of a command line names a log, not a command: it
    ends in `.ox` or contains a path separator. Which files exist doesn't matter."""
    return word.endswith(".ox") or any(
        sep in word for sep in (os.sep, os.altsep) if sep is not None
    )


def log_argument(path: Path) -> str:
    """`path` as typed on a command line, so that ox takes it as a log: `Path`
    drops the `./` that a name without `.ox` needs."""
    text = str(path)
    return text if is_log_argument(text) else os.path.join(".", text)


def config_path(env) -> Path:
    """`$XDG_CONFIG_HOME/ox/config.toml`, else `~/.config/ox/config.toml`.

    An empty or relative `XDG_CONFIG_HOME` counts as unset, as the XDG
    specification asks.
    """
    base = Path(env.get("XDG_CONFIG_HOME") or "")
    if not base.is_absolute():
        base = Path.home() / ".config"
    return base / "ox" / "config.toml"


def default_log(env) -> tuple[Path, list[str]]:
    """The log the config file names, and a warning for each unknown key.

    `~` expands. A relative path starts from the folder the config file was
    found in (a symlink's own folder, not its target's).

    Raises:
        ConfigError: There is no config file, or it names no existing log
    """
    config = config_path(env)
    try:
        data = tomllib.loads(config.read_bytes().decode("utf-8"))
    except FileNotFoundError:
        raise ConfigError(
            f"No log named, and no config file at {config}.\n"
            "Name a log: ox training.ox mix\n"
            f"Or create the config file with this line: {LOG_LINE}"
        ) from None
    except OSError as e:
        raise ConfigError(f"{config}: can't read it: {e.strerror or e}") from None
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as e:
        raise ConfigError(f"{config}: not valid TOML: {e}") from None

    if "log" not in data:
        raise ConfigError(f"{config}: no log set. Add a line like: {LOG_LINE}")
    value = data["log"]
    if not isinstance(value, str) or not value:
        raise ConfigError(f"{config}: log must be a path in quotes")
    try:
        log = config.parent / Path(value).expanduser()
    except RuntimeError:  # `~name` for a user who doesn't exist
        raise ConfigError(f"{config}: log is {value}, which doesn't exist") from None
    if log.is_dir():
        raise ConfigError(f"{config}: log is {log}, which is a folder")
    if not log.exists():
        raise ConfigError(f"{config}: log is {log}, which doesn't exist")
    return log, [f"{config}: unknown key: {key}" for key in data if key not in KEYS]
