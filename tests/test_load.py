"""Loading a log with `ox.load`. "AC n" is one of docs/work/log-loading.md."""

import subprocess
import sys

import pytest


# AC 18
@pytest.mark.parametrize(
    "module, absent",
    [
        ("ox.load", ("ox.cli", "prompt_toolkit", "textual")),
        ("ox.tui", ("ox.cli", "prompt_toolkit")),
    ],
)
def test_importing_stays_light(module, absent):
    code = f"import sys, {module}; print(*(m for m in {absent} if m in sys.modules))"
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    assert result.stdout.strip() == ""
