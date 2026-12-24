"""Opening a file in the user's editor, shared by the CLI and the TUI."""

import shlex
import subprocess
from pathlib import Path


def editor_command(env, file: Path, line: int) -> list[str] | None:
    """The command that opens `file` at `line`: `$VISUAL`, else `$EDITOR`, split
    as a shell would, then `+<line> <file>`. None when neither is set.

    `+N` is the only line form passed; editors that don't take it (VS Code
    wants `-g file:line`) open the file but not the line.

    Raises:
        ValueError: The variable's quoting doesn't parse
    """
    value = env.get("VISUAL") or env.get("EDITOR")
    if not value or not (words := shlex.split(value)):
        return None
    return [*words, f"+{line}", str(file)]


def last_line(file: Path) -> int:
    """The number of the file's last line, 1 if it's empty. Counts bytes, so a
    file that isn't UTF-8 has one too."""
    data = file.read_bytes()
    return max(1, data.count(b"\n") + (not data.endswith(b"\n")))


def run_editor(argv: list[str]) -> int:
    """Run the editor until it exits; return its exit code. Tests replace this."""
    return subprocess.run(argv).returncode
