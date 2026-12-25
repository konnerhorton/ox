"""Tests for the movements builtin (docs/work/movements.md acceptance criteria)."""

from datetime import date
from pathlib import Path

import pytest

from ox.builtins.movements import _fmt_gap, _usual_gap
from ox.cli import run_plugin
from ox.load import load_log
from ox.plugins import PLUGINS, load_plugins
from ox.sql_utils import parse_plugin_args

TODAY = date(2026, 11, 21)
EXAMPLES = Path(__file__).parent.parent / "examples"

FIXTURE = """\
@movement pullup-ring
tags: skill, pull
@end

@movement oh-press-kb
tag: strength
@end

@movement bjj-skill
tag: skill
@end

@movement squat-zercher
tag: strength
@end

2026-04-01 T oh-press-kb: 16kg 3x5
2026-04-04 T oh-press-kb: 16kg 3x5
2026-04-07 T oh-press-kb: 16kg 3x5
2026-04-10 T oh-press-kb: 16kg 3x5

2026-10-01 T deadlift: 100kg 3x5
2026-10-08 T deadlift: 100kg 3x5
2026-10-15 T deadlift: 100kg 3x5
2026-10-26 T deadlift: 100kg 3x5

@session
date: 2026-11-10
bjj-skill: "guard retention"
@end

@session
date: 2026-11-14
pullup-ring: BW 3x5
@end

2026-11-16 T pullup-ring: BW 1x5

@session
date: 2026-11-17
bjj-skill: "passing"
@end

@session
date: 2026-11-18
name: morning
pullup-ring: BW 3x5
@end

@session
date: 2026-11-18
name: evening
pullup-ring: BW 3x3
@end

@session
date: 2026-11-20
pullup-ring: BW 3x5
@end

@session
date: 2026-11-21
completed: false
deadlift: 100kg 3x5
@end

@session
date: 2026-12-05
deadlift: 100kg 3x5
@end
"""


def make_ctx(tmp_path, config=None):
    text = (
        FIXTURE if config is None else f'@plugin "movements" "{config}"\n\n' + FIXTURE
    )
    path = tmp_path / "log.ox"
    path.write_text(text)
    ctx = load_log(path).ctx
    return ctx


def run(ctx, args="", **kw):
    load_plugins(ctx.log)
    entry = PLUGINS["movements"]
    return entry["fn"](
        ctx, **parse_plugin_args(entry["params"], args), today=TODAY, **kw
    )


def names(result):
    return [r[0] for r in result.rows]


@pytest.fixture
def ctx(tmp_path):
    return make_ctx(tmp_path)


# AC 1
def test_default_table(ctx):
    result = run(ctx)
    assert result.columns == [
        "movement",
        "days 4w",
        "days 6m",
        "last",
        "since",
        "usual gap",
    ]
    assert result.rows == [
        ("oh-press-kb", 0, 0, "2026-04-10", 225, "3"),
        ("deadlift", 1, 4, "2026-10-26", 26, "7"),
        ("pullup-ring", 4, 4, "2026-11-20", 1, "2"),
        ("bjj-skill", 2, 2, "2026-11-17", 4, ""),
        ("squat-zercher", 0, 0, "", "", ""),
    ]
    assert result.warnings == ()


# AC 2
def test_short_window(ctx):
    result = run(ctx, "--short 2w")
    assert result.columns[1] == "days 2w"
    assert {r[0]: r[1] for r in result.rows} == {
        "oh-press-kb": 0,
        "deadlift": 0,
        "pullup-ring": 4,
        "bjj-skill": 2,
        "squat-zercher": 0,
    }


def test_window_heading_uses_value_as_given(ctx):
    assert run(ctx, "--long 2026-01-01").columns[2] == "days 2026-01-01"


@pytest.mark.parametrize("flag", ["--short", "--long"])
def test_bad_window_names_its_flag(ctx, flag):
    with pytest.raises(ValueError, match=f"^{flag}: '8x'"):
        run(ctx, f"{flag} 8x")


# AC 3
def test_usual_gap_median():
    d = date(2026, 1, 1)
    assert _usual_gap([d, date(2026, 1, 5), date(2026, 1, 10)]) == 4.5
    assert _usual_gap([d, date(2026, 1, 5)]) is None
    assert _usual_gap([]) is None


def test_fmt_gap():
    assert _fmt_gap(7) == "7"
    assert _fmt_gap(7.0) == "7"
    assert _fmt_gap(4.5) == "4.5"
    assert _fmt_gap(None) == ""


# AC 4
def test_sort_last(ctx):
    assert names(run(ctx, "--sort last")) == [
        "oh-press-kb",
        "deadlift",
        "bjj-skill",
        "pullup-ring",
        "squat-zercher",
    ]


def test_sort_name(ctx):
    assert names(run(ctx, "--sort name")) == sorted(names(run(ctx)))


def test_sort_short(ctx):
    assert names(run(ctx, "--sort short")) == [
        "pullup-ring",
        "bjj-skill",
        "deadlift",
        "oh-press-kb",
        "squat-zercher",
    ]


def test_sort_long(ctx):
    assert names(run(ctx, "--sort long")) == [
        "deadlift",
        "pullup-ring",
        "bjj-skill",
        "oh-press-kb",
        "squat-zercher",
    ]


def test_bad_sort(ctx):
    with pytest.raises(ValueError, match="ratio, last, name, short, long"):
        run(ctx, "--sort x")


# AC 5 (-m)
def test_m_entries(ctx):
    result = run(ctx, "-m 'oh-press*,squat-zercher'")
    assert names(result) == ["oh-press-kb", "squat-zercher"]
    assert result.warnings == ()


def test_m_entry_matching_nothing_warns(ctx):
    result = run(ctx, "-m 'deadlift,nope*'")
    assert names(result) == ["deadlift"]
    assert result.warnings == ("'nope*' matches no movement",)


def test_m_tag(ctx):
    assert names(run(ctx, "-m tag:skill")) == ["pullup-ring", "bjj-skill"]


# AC 8 (tag:nope)
def test_unknown_tag_warns(ctx):
    result = run(ctx, "-m tag:nope")
    assert result.rows == []
    assert result.warnings == ("'tag:nope' matches no movement",)


def test_untagged_movement_matches_by_name_not_tag(ctx):
    assert names(run(ctx, "-m 'dead*'")) == ["deadlift"]


# AC 9
def test_limit(ctx):
    assert names(run(ctx, "-n 2")) == ["oh-press-kb", "deadlift"]


@pytest.mark.parametrize("args", ["-n 0", "-n x"])
def test_bad_limit(ctx, args):
    with pytest.raises(ValueError):
        run(ctx, args)


def test_bad_by(ctx):
    with pytest.raises(ValueError, match="movement, group"):
        run(ctx, "--by x")


# AC 11
def test_listed_by_plugins():
    load_plugins()
    assert "movements" in PLUGINS


def test_parses_full_flag_string():
    load_plugins()
    args = "-m a,b --short 2w --long 1y --by group --sort last -n 5"
    assert parse_plugin_args(PLUGINS["movements"]["params"], args) == {
        "movements": "a,b",
        "short": "2w",
        "long": "1y",
        "by": "group",
        "sort": "last",
        "limit": 5,
        "output": "table",
    }


def test_m_completes_after_comma(ctx):
    from prompt_toolkit.completion import CompleteEvent
    from prompt_toolkit.document import Document

    from ox.cli import build_completer

    load_plugins(ctx.log)
    completer = build_completer(ctx.log)
    found = [
        c.text
        for c in completer.get_completions(
            Document("movements -m squat-zercher,pu"), CompleteEvent()
        )
    ]
    assert found == ["pullup-ring"]


def test_bad_window_through_run_plugin(ctx, capsys):
    load_plugins(ctx.log)
    run_plugin(ctx, "movements", "--short 8x")
    assert "--short: '8x'" in capsys.readouterr().err


# AC 12
@pytest.mark.parametrize("name", ["example.ox", "advanced.ox"])
def test_examples(name):
    loaded = load_log(EXAMPLES / name)
    db, ctx = loaded.db, loaded.ctx
    expected = {
        r[0]
        for r in db.execute(
            "SELECT m.name FROM movements m JOIN sessions s ON s.id = m.session_id "
            "WHERE s.completed = 1 AND s.date <= date('now') "
            "UNION SELECT name FROM movement_definitions"
        )
    }
    result = PLUGINS["movements"]["fn"](ctx)
    assert sorted(names(result)) == sorted(expected)
    assert len(names(result)) == len(set(names(result)))


# AC 5 (watch)
WATCH = "{'watch': ['tag:skill', 'deadlift']}"


def test_watch(tmp_path):
    ctx = make_ctx(tmp_path, WATCH)
    result = run(ctx)
    assert names(result) == ["deadlift", "pullup-ring", "bjj-skill"]
    assert result.warnings == ()


def test_m_replaces_watch(tmp_path):
    ctx = make_ctx(tmp_path, WATCH)
    assert names(run(ctx, "-m 'oh-press*,squat-zercher'")) == [
        "oh-press-kb",
        "squat-zercher",
    ]


def test_watch_entry_matching_nothing_warns(tmp_path):
    ctx = make_ctx(tmp_path, "{'watch': ['deadlift', 'nope']}")
    result = run(ctx)
    assert names(result) == ["deadlift"]
    assert result.warnings == ("'nope' matches no movement",)


# AC 6
GROUPS = (
    "{'groups': {'pull': ['tag:pull'], 'lifts': ['deadlift', 'oh-press*'], "
    "'empty': ['nothing*']}}"
)


def test_groups(tmp_path):
    result = run(make_ctx(tmp_path, GROUPS), "--by group")
    assert result.columns[0] == "group"
    assert result.rows == [
        ("lifts", 1, 4, "2026-10-26", 26, "7"),
        ("pull", 4, 4, "2026-11-20", 1, "2"),
        ("empty", 0, 0, "", "", ""),
    ]
    assert result.warnings == ("group 'empty': 'nothing*' matches no movement",)


def test_groups_ignore_watch(tmp_path):
    config = GROUPS[:-1] + ", 'watch': ['deadlift']}"
    assert names(run(make_ctx(tmp_path, config), "--by group --sort name")) == [
        "empty",
        "lifts",
        "pull",
    ]


def test_movement_in_two_groups(tmp_path):
    config = "{'groups': {'a': ['deadlift'], 'b': ['dead*', 'tag:pull']}}"
    rows = {r[0]: r for r in run(make_ctx(tmp_path, config), "--by group").rows}
    assert rows["a"][2] == 4
    assert rows["b"][2] == 8


# AC 7
def test_by_group_without_groups(ctx):
    result = run(ctx, "--by group")
    assert result.rows == []
    assert result.warnings == ("no groups configured for movements",)


def test_m_with_by_group(tmp_path):
    with pytest.raises(ValueError, match="^-m applies to --by movement$"):
        run(make_ctx(tmp_path, GROUPS), "-m deadlift --by group")


# AC 8
ALL = ["oh-press-kb", "deadlift", "pullup-ring", "bjj-skill", "squat-zercher"]


@pytest.mark.parametrize(
    ("config", "warning"),
    [
        ("['deadlift']", "movements config must be a dict; ignored"),
        (
            "{'watch': 'deadlift'}",
            "movements config: 'watch' must be a list of strings",
        ),
        ("{'watch': [1]}", "movements config: 'watch' must be a list of strings"),
        ("{'x': 1}", "movements config: unknown key 'x'"),
    ],
)
def test_config_warnings_leave_every_movement(tmp_path, config, warning):
    result = run(make_ctx(tmp_path, config))
    assert names(result) == ALL
    assert result.warnings == (warning,)


def test_unknown_key_changes_nothing_else(tmp_path):
    result = run(make_ctx(tmp_path, "{'x': 1, 'watch': ['deadlift']}"))
    assert names(result) == ["deadlift"]
    assert result.warnings == ("movements config: unknown key 'x'",)


def test_watch_unknown_tag(tmp_path):
    result = run(make_ctx(tmp_path, "{'watch': ['tag:nope']}"))
    assert result.rows == []
    assert result.warnings == ("'tag:nope' matches no movement",)


def test_groups_not_a_dict(tmp_path):
    result = run(make_ctx(tmp_path, "{'groups': ['a']}"), "--by group")
    assert result.rows == []
    assert result.warnings == (
        "movements config: 'groups' must be a dict of lists of strings",
        "no groups configured for movements",
    )


def test_one_bad_group_among_good(tmp_path):
    config = "{'groups': {'bad': 'deadlift', 'lifts': ['deadlift']}}"
    result = run(make_ctx(tmp_path, config), "--by group")
    assert names(result) == ["lifts"]
    assert result.warnings == (
        "movements config: group 'bad' must be a list of strings; ignored",
    )


def test_repeated_warning_appears_once(tmp_path):
    result = run(make_ctx(tmp_path, "{'watch': ['nope', 'deadlift', 'nope']}"))
    assert result.warnings == ("'nope' matches no movement",)


# --- overdue (docs/work/tui-panels.md AC 4, 5) ---

OCT31 = date(2026, 10, 31)  # a Saturday
DAYS = {
    "run": ("2026-10-08", "2026-10-11"),
    "swing": ("2026-10-07", "2026-10-14"),
    "press": ("2026-10-10", "2026-10-17"),
    "squat": ("2026-10-11", "2026-10-18"),
    "row": ("2026-10-01", "2026-10-15"),
    "dip": ("2026-07-29", "2026-08-05"),
    "pull-up": ("2026-10-07", "2026-10-14"),
    "pull-up-ring": ("2026-10-28",),
}
PULL = "'groups': {'pull': ['pull-up', 'pull-up-ring']}"
PLANNED = """\
@session
date: 2026-10-30
completed: false
run: 5km
swing: 24kg 5x10
@end
"""


def _overdue(tmp_path, config: str | None, args: str = "-o overdue", today=OCT31):
    lines = [f"{d} T {name}: BW 1x5" for name, days in DAYS.items() for d in days]
    head = f'@plugin "movements" "{{{config}}}"\n' if config else ""
    path = tmp_path / "log.ox"
    path.write_text(head + "\n".join(sorted(lines)) + "\n\n" + PLANNED)
    ctx = load_log(path).ctx
    entry = PLUGINS["movements"]
    return entry["fn"](ctx, **parse_plugin_args(entry["params"], args), today=today)


def test_overdue(tmp_path):
    result = _overdue(tmp_path, PULL)
    assert result.columns == ["movement", "overdue", "since", "last", "days 3m"]
    assert result.rows == [
        ("run", "yes", 20, "2026-10-11", 2),
        ("swing", "yes", 17, "2026-10-14", 2),
        ("press", "yes", 14, "2026-10-17", 2),
        ("pull", "", 3, "2026-10-28", 3),
        ("squat", "", 13, "2026-10-18", 2),
        ("row", "", 16, "2026-10-15", 2),
        ("dip", "", 87, "2026-08-05", 1),
    ]
    assert result.brief == ("run 20 days", "swing 17 days, +1 more")
    assert result.warnings == ()


def test_overdue_without_the_group(tmp_path):
    result = _overdue(tmp_path, None)
    overdue = [r[0] for r in result.rows if r[1]]
    assert overdue == ["run", "pull-up", "swing", "press"]
    assert result.brief == ("run 20 days", "pull-up 17 days, +2 more")


def test_nothing_trained_in_3_months(tmp_path):
    result = _overdue(tmp_path, PULL, today=date(2027, 3, 31))
    assert result.brief == ("nothing trained in 3 months",)
    assert len(result.rows) == 7
    assert not any(r[1] for r in result.rows)


# AC 5
def test_overdue_picks_show_as_their_group(tmp_path):
    result = _overdue(tmp_path, PULL, "-o overdue -m pull-up")
    assert names(result) == ["pull"]
    assert result.brief == ("nothing overdue",)
    watch = _overdue(tmp_path, f"'watch': ['pull-up', 'run'], {PULL}")
    assert names(watch) == ["run", "pull"]
    assert watch.brief == ("run 20 days",)


@pytest.mark.parametrize(
    "args, message",
    [
        ("-o overdue --sort last", "--sort doesn't apply to -o overdue"),
        ("-o overdue --by group", "--by doesn't apply to -o overdue"),
        ("-o overdue --short 2w", "--short doesn't apply to -o overdue"),
        ("-o overdue --long 1y", "--long doesn't apply to -o overdue"),
        ("-o nope", "output must be one of: table, overdue"),
    ],
)
def test_overdue_bad_flags(tmp_path, args, message):
    with pytest.raises(ValueError, match=message):
        _overdue(tmp_path, PULL, args)


def test_overdue_movement_in_two_groups(tmp_path):
    groups = "'groups': {'a': ['run'], 'b': ['run', 'squat']}"
    result = _overdue(tmp_path, groups, "-o overdue -m run")
    assert [r[:3] for r in result.rows] == [("a", "yes", 20), ("b", "", 13)]


def test_limit_leaves_the_brief_alone(tmp_path):
    result = _overdue(tmp_path, PULL, "-o overdue -n 1")
    assert names(result) == ["run"]
    assert result.brief == ("run 20 days", "swing 17 days, +1 more")


def test_brief_is_the_same_on_every_output(tmp_path):
    brief = ("run 20 days", "swing 17 days, +1 more")
    for args in ("", "-n 1", "--by group"):
        assert _overdue(tmp_path, PULL, args).brief == brief


def test_group_warnings_only_where_groups_show(tmp_path):
    groups = "'groups': {'gone': ['nosuch']}"
    warning = ("group 'gone': 'nosuch' matches no movement",)
    assert _overdue(tmp_path, groups, "").warnings == ()
    assert _overdue(tmp_path, groups).warnings == warning
    assert _overdue(tmp_path, groups, "--by group").warnings == warning


def test_no_brief_without_training(tmp_path):
    result = _overdue(tmp_path, None, "-m nosuch")
    assert result.brief == ()
