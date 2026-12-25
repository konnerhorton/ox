"""End-to-end tests for `add` in the REPL, driven through prompt_toolkit pipe input."""

from datetime import date

import pytest

from ox.load import parse_file
from tests.repl_driver import drive

ROOT = """\
@session
date: 2025-01-08
name: Upper Day
bench-press: 140lb 5x5
@end

@include "jan.ox"
"""

JAN = "2025-01-03 T squat: 185lb 5x5\n"

TAB, ENTER, CTRL_C, CTRL_D, CLEAR = "\t", "\r", "\x03", "\x04", "\x15"


@pytest.fixture
def log_path(tmp_path):
    (tmp_path / "jan.ox").write_text(JAN)
    path = tmp_path / "log.ox"
    path.write_text(ROOT)
    return path


def line(text=""):
    return text + ENTER


# repl-add AC 2 end to end: Tab on `sq` writes the prefill line
def test_add_tab_prefill(log_path):
    out = drive(
        log_path,
        [
            "add" + ENTER,
            line(),  # date: keep today
            line(),  # name
            "sq" + TAB + ENTER,  # movement line
            line(),  # end movements
            line(),  # srpe
            line(),  # note
            line("y"),
            "exit" + ENTER,
        ],
    )
    today = date.today().isoformat()
    assert log_path.read_text() == ROOT + f"\n{today} T squat: 185lb 5x5\n"
    assert f"Added {today} session to" in out
    assert (log_path.parent / "jan.ox").read_text() == JAN


# docs/work/log-loading.md AC 15
def test_add_after_a_session_with_no_end(log_path):
    unclosed = "2025-01-01 T row: 50kg 5x5\n\n@session\ndate: 2025-01-08\ndip: BW 5x5\n"
    log_path.write_text(unclosed)
    answers = [line(), line(), line("squat: 185lb 5x5"), line(), line(), line()]
    drive(log_path, ["add" + ENTER, *answers, line("y"), "exit" + ENTER])
    today = date.today().isoformat()
    assert log_path.read_text() == unclosed + f"\n{today} T squat: 185lb 5x5\n"
    log = parse_file(log_path)
    assert [m.name for _, m in log.movements()] == ["row", "squat"]
    assert [(i.line, i.left_out) for i in log.issues] == [(3, (3, 5))]


# repl-add AC 11: cancel inside add, then the REPL keeps going
@pytest.mark.parametrize("key", [CTRL_C, CTRL_D])
@pytest.mark.parametrize("prompts_before", [0, 2, 4, 6])
def test_add_cancel(log_path, key, prompts_before):
    answers = [line(), line(), line("squat: 1lb 1x1"), line(), line("5 PT1H"), line()]
    before = log_path.read_bytes()
    out = drive(
        log_path,
        [
            "add" + ENTER,
            *answers[:prompts_before],
            key,
            "tables" + ENTER,
            "exit" + ENTER,
        ],
    )
    assert "Cancelled." in out
    assert "training" in out  # `tables` ran after the cancel
    assert "Goodbye!" in out
    assert log_path.read_bytes() == before


# repl-add AC 12: after add, queries and completion see the new session
def test_add_reloads(log_path):
    out = drive(
        log_path,
        [
            "add" + ENTER,
            CLEAR + line("2025-03-01"),
            line(),
            line("curl: 30lb 3x10"),
            line(),
            line(),
            line(),
            line(),
            "query SELECT date, movement_name FROM training WHERE date = '2025-03-01'"
            + ENTER,
            "volume -m cu" + TAB,
            ENTER,
            "exit" + ENTER,
        ],
    )
    assert "Added 2025-03-01 session" in out
    query_out, volume_out = out.split("Added 2025-03-01 session")[1].split("row(s)")[:2]
    assert query_out.count("curl") == 3  # one row per set
    # `cu<Tab>` completed to `curl` (a first-time movement): the plugin found
    # its 900 lb of volume, where an uncompleted `cu` would give "No results."
    assert "900" in volume_out
    assert "No results" not in volume_out


# repl-add AC 14
def test_add_usage(log_path):
    before = log_path.read_bytes()
    out = drive(log_path, ["add foo" + ENTER, "exit" + ENTER])
    assert "Usage: add" in out
    assert "date:" not in out
    assert log_path.read_bytes() == before
