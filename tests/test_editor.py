"""Opening a file in $VISUAL or $EDITOR (ox.editor)."""

import subprocess
import sys
from pathlib import Path

import pytest

from ox.editor import editor_command, last_line


def test_editor_command():
    f = Path("/x/log.ox")
    assert editor_command({}, f, 3) is None
    assert editor_command({"EDITOR": ""}, f, 3) is None
    assert editor_command({"EDITOR": "vi"}, f, 3) == ["vi", "+3", "/x/log.ox"]
    assert editor_command({"EDITOR": "code -w"}, f, 3) == [
        "code",
        "-w",
        "+3",
        "/x/log.ox",
    ]
    assert editor_command({"EDITOR": "vi", "VISUAL": "nvim"}, f, 1)[0] == "nvim"
    with pytest.raises(ValueError):
        editor_command({"EDITOR": "vi 'x"}, f, 1)


# default-log AC 19
@pytest.mark.parametrize("module", ["ox.config", "ox.editor"])
def test_does_not_import_textual(module):
    code = f"import sys, {module}; sys.exit('textual' in sys.modules)"
    assert subprocess.run([sys.executable, "-c", code]).returncode == 0


# default-log AC 13
@pytest.mark.parametrize(
    "content, line", [(b"a\nb\n", 2), (b"a\nb", 2), (b"", 1), (b"\xff\n\n", 2)]
)
def test_last_line(tmp_path, content, line):
    path = tmp_path / "log.ox"
    path.write_bytes(content)
    assert last_line(path) == line
