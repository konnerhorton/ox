"""Tests for the progress builtin (docs/work/progress.md acceptance criteria)."""

from datetime import date
from pathlib import Path

import pytest

from ox.builtins.progress import pair_movements
from ox.cli import run_plugin
from ox.load import load_log, parse_file
from ox.plugins import PLUGINS, load_plugins
from ox.sql_utils import parse_plugin_args

TODAY = date(2026, 11, 22)
ROOT = Path(__file__).parent.parent
EXAMPLES = ROOT / "examples"
COLUMNS = ["date", "session", "movement", "change"]

FIXTURE = """\
# A
@session
date: 2026-11-01
name: upper
srpe: 6 PT45M
pullup: 60lb 3x5
dip: BW 3x8 "x"
plank: PT30S 3x1
@end

# B
@session
date: 2026-11-03
name: bjj
srpe: 7 PT60M
bjj-rolls: PT5M 1x5
bjj-skill: "armbar"
@end

# C
@session
date: 2026-11-05
name: upper
srpe: 6 PT45M
pullup: BW 3x10
dip: BW 3x8 "y"
plank: PT30S 3x1
row: 24kg 3x10
@end

# D
2026-11-06 T squat: 100kg 5x5

# E
@session
date: 2026-11-08
name: bjj
srpe: 7 PT75M
bjj-rolls: PT5M 1x5
bjj-skill: "triangle"
@end

# F
@session
date: 2026-11-10
name: upper
completed: false
srpe: 8 PT45M
pullup: BW 3x12
@end

# G
@session
date: 2026-11-12
name: upper
srpe: 7 PT45M
pullup: BW 3x10
dip: BW 10/8/6
row: 24kg 3x10
@end

# H
@session
date: 2026-11-13
name: bjj
srpe: 7 PT75M
bjj-rolls: PT5M 1x5
@end

# I
@session
date: 2026-11-14
name: lower
srpe: 5 PT30M
squat: 100kg 5x5
@end

# J
@session
date: 2026-11-15
name: bjj
bjj-rolls: PT5M 1x5
@end
"""

J = [("2026-11-15", "bjj", "(srpe)", "dropped: 7 PT1H15M")]
I = [("2026-11-14", "lower", "", "first session")]  # noqa: E741
H = [("2026-11-13", "bjj", "", "no changes")]
G = [
    ("2026-11-12", "upper", "dip", "BW 3x8 → BW 10/8/6"),
    ("", "", "plank", "dropped: PT30S 3x1"),
    ("", "", "(srpe)", "6 PT45M → 7 PT45M"),
]
E = [("2026-11-08", "bjj", "(srpe)", "7 PT1H → 7 PT1H15M")]
C = [
    ("2026-11-05", "upper", "pullup", "60lb 3x5 → BW 3x10"),
    ("", "", "row", "added: 24kg 3x10"),
]
B = [("2026-11-03", "bjj", "", "first session")]
A = [("2026-11-01", "upper", "", "first session")]


def make_ctx(tmp_path, body=FIXTURE):
    path = tmp_path / "log.ox"
    path.write_text(body)
    ctx = load_log(path).ctx
    return ctx


def run(ctx, args=""):
    load_plugins(ctx.log)
    entry = PLUGINS["progress"]
    return entry["fn"](ctx, **parse_plugin_args(entry["params"], args), today=TODAY)


@pytest.fixture
def ctx(tmp_path):
    return make_ctx(tmp_path)


# AC 1
def test_default(ctx):
    result = run(ctx)
    assert result.columns == COLUMNS
    assert result.rows == J + I + H + G + E
    assert result.warnings == ()


# AC 2
def test_session_history(ctx):
    assert run(ctx, "--session upper").rows == G + C + A


# AC 3
def test_session_since_compares_before_window(ctx):
    assert run(ctx, "--session upper --since 2026-11-05").rows == G + C


# AC 4
def test_since_lifts_default_limit(ctx):
    assert run(ctx, "--since 2w").rows == J + I + H + G


def test_until(ctx):
    assert run(ctx, "--until 2026-11-08").rows == E + C + B + A


# AC 5
def test_limit(ctx):
    assert run(ctx, "-n 2").rows == J + I


def test_bad_limit(ctx):
    with pytest.raises(ValueError, match="-n/--limit must be at least 1"):
        run(ctx, "-n 0")


# AC 6
@pytest.mark.parametrize("name", ["nope", "Upper"])
def test_unknown_name_warns(ctx, name):
    result = run(ctx, f"--session {name}")
    assert result.rows == []
    assert result.warnings == (f"no completed session named '{name}'",)


def test_name_outside_window_no_warning(ctx):
    result = run(ctx, "--session upper --until 2026-10-31")
    assert result.rows == []
    assert result.warnings == ()


# AC 7
def session(d, *lines, name="s"):
    return "\n".join(["@session", f"date: {d}", f"name: {name}", *lines, "@end", ""])


def test_repeated_movement_pairs_in_order(tmp_path):
    body = session("2026-11-01", "squat: 100kg 5x5") + session(
        "2026-11-02", "squat: 100kg 5x5", "squat: 100kg 5x5"
    )
    rows = run(make_ctx(tmp_path, body), "-n 1").rows
    assert rows == [("2026-11-02", "s", "squat", "added: 100kg 5x5")]


def test_spelling_only_is_no_change(tmp_path):
    body = session("2026-11-01", "squat: 100kg 5/5/5/5/5") + session(
        "2026-11-02", "squat: 100kg 5x5"
    )
    rows = run(make_ctx(tmp_path, body), "-n 1").rows
    assert rows == [("2026-11-02", "s", "", "no changes")]


def test_same_day_compares_later_with_earlier(tmp_path):
    body = (
        session("2026-11-01", "squat: 100kg 5x5")
        + session("2026-11-01", "squat: 110kg 5x5")
        + session("2026-11-01", "squat: 120kg 5x5")
    )
    rows = run(make_ctx(tmp_path, body)).rows
    assert rows == [
        ("2026-11-01", "s", "squat", "110kg 5x5 → 120kg 5x5"),
        ("2026-11-01", "s", "squat", "100kg 5x5 → 110kg 5x5"),
        ("2026-11-01", "s", "", "first session"),
    ]


def test_srpe_added(tmp_path):
    body = session("2026-11-01", "squat: 100kg 5x5") + session(
        "2026-11-02", "srpe: 7 PT60M", "squat: 100kg 5x5"
    )
    rows = run(make_ctx(tmp_path, body), "-n 1").rows
    assert rows == [("2026-11-02", "s", "(srpe)", "added: 7 PT1H")]


def test_srpe_note_not_compared(tmp_path):
    body = session("2026-11-01", 'srpe: 7 PT60M "easy"') + session(
        "2026-11-02", 'srpe: 7 PT60M "hard"'
    )
    rows = run(make_ctx(tmp_path, body), "-n 1").rows
    assert rows == [("2026-11-02", "s", "", "no changes")]


# AC 8 (plugin part)
def test_listed_by_plugins():
    load_plugins()
    assert "progress" in PLUGINS


def test_parses_full_flag_string():
    load_plugins()
    args = '--session "upper day" -n 3 -s 6m --until 2026-11-01'
    assert parse_plugin_args(PLUGINS["progress"]["params"], args) == {
        "session": "upper day",
        "limit": 3,
        "since": "6m",
        "until": "2026-11-01",
        "latest": None,
    }


def test_bad_window_through_run_plugin(ctx, capsys):
    load_plugins(ctx.log)
    run_plugin(ctx, "progress", "--since 8x")
    assert "--since: '8x'" in capsys.readouterr().err


# AC 9
@pytest.mark.parametrize("name", ["example.ox", "advanced.ox"])
def test_examples(name):
    ctx = load_log(EXAMPLES / name).ctx
    result = PLUGINS["progress"]["fn"](ctx)
    assert result.columns == COLUMNS


# AC 10
def test_documented():
    assert "### `progress`" in (ROOT / "docs" / "plugins.md").read_text()


def test_session_changes_direct():
    from ox.builtins.progress import session_changes
    from ox.data import Movement, TrainingSession, TrainingSet

    def mv(name, reps):
        return Movement(name, [TrainingSet(reps=reps)], None)

    def session(day, *movements):
        return TrainingSession(
            date=date(2026, 1, day), completed=True, movements=movements, name="a"
        )

    prev = session(1, mv("squat", 5), mv("dip", 8))
    cur = session(2, mv("squat", 3), mv("row", 10))
    assert session_changes(prev, cur) == [
        ("squat", "BW 1x5 → BW 1x3"),
        ("row", "added: BW 1x10"),
        ("dip", "dropped: BW 1x8"),
    ]
    assert session_changes(prev, prev) == [("", "no changes")]


# docs/work/tui-panels.md, plan step 2
def test_pair_movements(tmp_path):
    path = tmp_path / "log.ox"
    path.write_text(
        "@session\ndate: 2026-01-01\nname: a\n"
        'squat: 100kg 5x5\nrow: 20kg 3x5\nskill: "note"\nsquat: 80kg 3x5\n'
        "dip: BW 3x5\n@end\n\n"
        "@session\ndate: 2026-01-08\nname: a\n"
        'plank: PT30S 3x1\nsquat: 105kg 5x5\ndip: "sore"\nsquat: 85kg 3x5\n'
        "squat: 60kg 1x5\n@end\n"
    )
    prev, cur = parse_file(path).sessions
    squat1, row, _skill, squat2, dip = prev.movements
    plank, new1, no_sets, new2, new3 = cur.movements
    assert pair_movements(prev, cur) == [
        (None, plank),
        (squat1, new1),
        (None, no_sets),
        (squat2, new2),
        (None, new3),
        (row, None),
        (dip, None),
    ]
