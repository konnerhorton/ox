"""Drive the `ox` CLI through prompt_toolkit pipe input, as if typed at a terminal."""

import re
import threading
import time

from click.testing import CliRunner, Result
from prompt_toolkit.application import create_app_session
from prompt_toolkit.input import create_pipe_input
from prompt_toolkit.output import DummyOutput

from ox.cli import cli

PAUSE = 0.05


def run(path, keys: list[str], argv: list[str] | None = None) -> Result:
    """Run `ox` (by default `ox <path>`, the REPL), sending each item of `keys`
    as typed input, and return click's result.

    Items go in with a short pause between them, and a Tab is sent on its
    own: completion runs as a background task, so a Tab or Enter arriving
    before it settles acts on the uncompleted text.
    """
    chunks = [part for key in keys for part in re.split(r"(\t)", key) if part]

    def feed(pipe):
        for chunk in chunks:
            time.sleep(PAUSE)
            pipe.send_text(chunk)

    with create_pipe_input() as pipe:
        feeder = threading.Thread(target=feed, args=(pipe,), daemon=True)
        feeder.start()
        with create_app_session(input=pipe, output=DummyOutput()):
            result = CliRunner().invoke(cli, [str(path)] if argv is None else argv)
        feeder.join()
    assert result.exception is None or isinstance(result.exception, SystemExit), (
        result.output
    )
    return result


def drive(path, keys: list[str], argv: list[str] | None = None) -> str:
    """`run`, returning the output (stdout and stderr together)."""
    return run(path, keys, argv).output
