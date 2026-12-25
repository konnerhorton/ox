"""Tests for the mix builtin (docs/work/mix.md acceptance criteria)."""

from datetime import date
from pathlib import Path

import pytest

from ox.builtins.mix import whole_shares
from ox.cli import run_plugin
from ox.load import load_log
from ox.plugins import PLUGINS, load_plugins
from ox.sql_utils import parse_plugin_args

TODAY = date(2026, 11, 22)
EXAMPLES = Path(__file__).parent.parent / "examples"
COLUMNS = ["category", "days", "sessions", "AU", "AU %"]
CONFIG = "{'categories': ['strength', 'skill', 'conditioning', 'bjj']}"

FIXTURE = """\
@movement squat
tag: strength
@end

@movement pullup
tags: strength, pull
@end

@movement handstand
tag: skill
@end

@movement l-sit
tag: skill
@end

@movement bike
tag: conditioning
@end

@movement jump-rope
tags: conditioning, skill
@end

@movement bjj-roll
tag: bjj
@end

# A
@session
date: 2026-11-20
name: upper
srpe: 7 PT60M
handstand: PT30S
l-sit: 3x PT10S
pullup: BW 3x5
squat: 60kg 3x5
@end

# B
@session
date: 2026-11-18
name: lower
srpe: 6 PT50M
squat: 80kg 3x5
bike: PT20M
jump-rope: PT5M
@end

# C
2026-11-18 T handstand: PT1M

# D
@session
date: 2026-11-15
name: bjj-nogi
srpe: 8 PT90M
bjj-roll: "rolls"
@end

# I
@session
date: 2026-11-12
name: walk
srpe: 3 PT30M
@end

# E
2026-11-10 T mystery: 1x5

# H
2026-09-28 T squat: 60kg 1x5

# G
@session
date: 2026-09-27
srpe: 5 PT40M
squat: 60kg 3x5
@end

# F
@session
date: 2026-11-22
completed: false
srpe: 9 PT60M
squat: 100kg 3x5
@end
"""


def make_ctx(tmp_path, config=CONFIG, body=FIXTURE):
    text = body if config is None else f'@plugin "mix" "{config}"\n\n' + body
    path = tmp_path / "log.ox"
    path.write_text(text)
    ctx = load_log(path).ctx
    return ctx


def run(ctx, args=""):
    load_plugins(ctx.log)
    entry = PLUGINS["mix"]
    return entry["fn"](ctx, **parse_plugin_args(entry["params"], args), today=TODAY)


JUMP_ROPE = "'jump-rope' is in 2 categories: skill, conditioning"


# AC 1
def test_default_window(tmp_path):
    result = run(make_ctx(tmp_path))
    assert result.columns == COLUMNS
    assert result.rows == [
        ("strength", 3, 3, 310, "20.3"),
        ("skill", 2, 3, 260, "17.0"),
        ("conditioning", 1, 1, 150, "9.8"),
        ("bjj", 1, 1, 720, "47.1"),
        ("(uncategorized)", 2, 2, 90, "5.9"),
        ("(total)", 6, 7, 1530, "100.0"),
    ]
    assert result.warnings == (JUMP_ROPE, "'mystery' is in no category")


# AC 2
def test_since_date(tmp_path):
    result = run(make_ctx(tmp_path), "--since 2026-11-16")
    assert result.rows == [
        ("strength", 2, 2, 310, "43.1"),
        ("skill", 2, 3, 260, "36.1"),
        ("conditioning", 1, 1, 150, "20.8"),
        ("bjj", 0, 0, 0, "0.0"),
        ("(total)", 2, 3, 720, "100.0"),
    ]
    assert result.warnings == (JUMP_ROPE,)


# AC 3
def test_until_with_no_load(tmp_path):
    result = run(make_ctx(tmp_path), "--until 2026-09-30")
    assert result.rows == [
        ("strength", 1, 1, 0, ""),
        ("skill", 0, 0, 0, ""),
        ("conditioning", 0, 0, 0, ""),
        ("bjj", 0, 0, 0, ""),
        ("(total)", 1, 1, 0, ""),
    ]
    assert result.warnings == ()


# AC 4
def test_dict_form(tmp_path):
    config = "{'categories': {'lifting': ['squat', 'pull*'], 'other': ['tag:skill', 'tag:nope']}}"
    result = run(make_ctx(tmp_path, config))
    assert result.rows == [
        ("lifting", 3, 3, 310, "20.3"),
        ("other", 2, 3, 310, "20.3"),
        ("(uncategorized)", 4, 4, 910, "59.5"),
        ("(total)", 6, 7, 1530, "100.0"),
    ]
    assert result.warnings == (
        "category 'other': 'tag:nope' matches no movement",
        "'bike' is in no category",
        "'bjj-roll' is in no category",
        "'mystery' is in no category",
    )


# AC 5
NO_CONFIG = "no categories configured for mix"


@pytest.mark.parametrize(
    ("config", "warnings"),
    [
        (None, (NO_CONFIG,)),
        ("{}", (NO_CONFIG,)),
        ("['strength']", ("mix config must be a dict; ignored", NO_CONFIG)),
        (
            "{'categories': 'strength'}",
            (
                "mix config: 'categories' must be a list of tags or a dict of lists "
                "of entries",
                NO_CONFIG,
            ),
        ),
        (
            "{'categories': [1, 2]}",
            (
                "mix config: 'categories' must be a list of tags or a dict of lists "
                "of entries",
                NO_CONFIG,
            ),
        ),
    ],
)
def test_config_with_no_rows(tmp_path, config, warnings):
    result = run(make_ctx(tmp_path, config))
    assert result.columns == COLUMNS
    assert result.rows == []
    assert result.warnings == warnings


def test_bad_category_value(tmp_path):
    result = run(make_ctx(tmp_path, "{'categories': {'a': ['squat'], 'b': 'x'}}"))
    assert [r[0] for r in result.rows] == ["a", "(uncategorized)", "(total)"]
    assert result.rows[0] == ("a", 3, 3, 205, "13.4")
    assert (
        result.warnings[0]
        == "mix config: category 'b' must be a list of strings; ignored"
    )


def test_unknown_key(tmp_path):
    config = CONFIG[:-1] + ", 'colour': 'red'}"
    result = run(make_ctx(tmp_path, config))
    assert result.rows == run(make_ctx(tmp_path)).rows
    assert result.warnings == (
        "mix config: unknown key 'colour'",
        JUMP_ROPE,
        "'mystery' is in no category",
    )


def test_list_entry_matching_nothing(tmp_path):
    result = run(make_ctx(tmp_path, "{'categories': ['strength', 'nope']}"))
    assert result.rows[1] == ("nope", 0, 0, 0, "0.0")
    assert result.warnings[0] == "category 'nope': 'tag:nope' matches no movement"


def test_outside_window_movement_does_not_warn(tmp_path):
    body = FIXTURE.replace(
        "2026-09-27\nsrpe: 5 PT40M\nsquat", "2026-09-27\nsrpe: 5 PT40M\nghost"
    )
    result = run(make_ctx(tmp_path, body=body))
    assert not any("ghost" in w for w in result.warnings)


# AC 6
def test_rounding(tmp_path):
    body = """\
@movement a
tag: x
@end
@movement b
tag: y
@end
@movement c
tag: z
@end
@session
date: 2026-11-20
srpe: 5 PT20M
a: 1x5
b: 1x5
c: 1x5
@end
"""
    result = run(make_ctx(tmp_path, "{'categories': ['x', 'y', 'z']}", body))
    assert result.rows == [
        ("x", 1, 1, 33, "33.3"),
        ("y", 1, 1, 33, "33.3"),
        ("z", 1, 1, 33, "33.3"),
        ("(total)", 1, 1, 100, "100.0"),
    ]


# AC 7
def test_listed_by_plugins():
    load_plugins()
    assert "mix" in PLUGINS


def test_parses_flags():
    load_plugins()
    params = PLUGINS["mix"]["params"]
    assert parse_plugin_args(params, "-s 4w --until 2026-11-01") == {
        "since": "4w",
        "until": "2026-11-01",
        "latest": None,
        "output": "table",
    }
    assert parse_plugin_args(params, "") == {
        "since": None,
        "until": None,
        "latest": None,
        "output": "table",
    }


def test_bad_window_through_run_plugin(tmp_path, capsys):
    ctx = make_ctx(tmp_path)
    load_plugins(ctx.log)
    run_plugin(ctx, "mix", "--since 8x")
    assert "--since: '8x'" in capsys.readouterr().err


# AC 9
@pytest.mark.parametrize("name", ["example.ox", "advanced.ox"])
def test_examples(name):
    ctx = load_log(EXAMPLES / name).ctx
    result = PLUGINS["mix"]["fn"](ctx)
    assert result.rows == []
    assert result.warnings == (NO_CONFIG,)


# AC 10
ROOT = Path(__file__).parent.parent
PUBLISHED = [
    *sorted((ROOT / "docs").glob("*.md")),
    ROOT / "README.md",
    ROOT / "CHANGELOG.md",
]


@pytest.mark.parametrize("path", PUBLISHED, ids=lambda p: p.name)
def test_published_docs_name_only_shipped_plugins(path):
    text = path.read_text()
    for hypothetical in ("sessions -n", "plugins/mix.py"):
        assert hypothetical not in text


# --- brief and waffle (docs/work/tui-panels.md AC 6, 7, 25) ---


@pytest.mark.parametrize(
    "values, shares",
    [
        # Floors of 50, 30 and 18 leave 2, for the remainders .7 and .7 (not .6)
        ([50.6, 30.7, 18.7], [50, 31, 19]),
        ([1, 1, 1], [34, 33, 33]),
        ([0.1 + 0.2, 0.3, 0.3], [34, 33, 33]),  # a tie despite float noise
        ([29, 71], [29, 71]),  # 29 / 100 * 100 is 28.999…
        ([5, 0], [100, 0]),
        ([0, 0], [0, 0]),
    ],
)
def test_whole_shares(values, shares):
    assert whole_shares(values) == shares


def _loads(tmp_path, *loads: tuple[str, int], config: str = "['a', 'b', 'c']"):
    """A log with one session per (movement, minutes at rating 1) on 2026-11-20."""
    body = "".join(f"@movement {t}\ntag: {t}\n@end\n\n" for t in "abc")
    for name, minutes in loads:
        body += (
            f"@session\ndate: 2026-11-20\nsrpe: 1 PT{minutes}M\n{name}: 1x5\n@end\n\n"
        )
    return make_ctx(tmp_path, f"{{'categories': {config}}}", body)


def _colors(result) -> list[str]:
    """The squares' colours, row by row, without the legend's."""
    return [
        str(span.style)
        for line in result.lines
        for span in line.spans
        if span.start < 20
    ]


# AC 6
def test_waffle(tmp_path):
    ctx = _loads(tmp_path, ("b", 506), ("a", 187), ("c", 307))
    result = run(ctx, "-o waffle")
    assert _colors(result) == ["blue"] * 50 + ["yellow"] * 31 + ["green"] * 19
    text = [line.plain for line in result.lines]
    assert len(text) == 10
    full = " ".join("■" * 10)
    assert text[:4] == [
        f"{full}   ■ b 50%",
        f"{full}   ■ c 31%",
        f"{full}   ■ a 19%",
        full,
    ]
    assert result.brief == ("b 50%, c 31%, a 19%",)


def test_waffle_equal_shares_follow_the_config(tmp_path):
    ctx = _loads(tmp_path, ("c", 50), ("b", 50), ("a", 50))
    assert run(ctx, "-o waffle").brief == ("a 34%, b 33%, c 33%",)


def test_waffle_zero_share_and_uncategorized(tmp_path):
    # 600, 1 and 399 of 1000: 60%, 0.1% and 39.9%, and other is in no category
    ctx = _loads(tmp_path, ("a", 399), ("b", 1), ("other", 600))
    result = run(ctx, "-o waffle")
    assert _colors(result) == ["blue"] * 40 + ["bright_black"] * 60
    legend = [line.plain[22:] for line in result.lines[:4]]
    assert legend == ["■ a 40%", "■ b 0%", "■ c 0%", "■ (uncategorized) 60%"]
    assert result.brief == ("a 40%, (uncategorized) 60%",)


def test_waffle_legend_longer_than_the_squares(tmp_path):
    names = [f"m{i}" for i in range(12)]
    config = "{" + ", ".join(f"'{n}': ['{n}']" for n in names) + "}"
    ctx = _loads(tmp_path, *((n, 10) for n in names), config=config)
    result = run(ctx, "-o waffle")
    colors = _colors(result)
    assert len(colors) == 100
    # Twelve categories make twelve blocks, so no two neighbours look alike
    assert 1 + sum(a != b for a, b in zip(colors, colors[1:])) == 12
    assert [line.plain for line in result.lines[10:]] == [
        " " * 22 + "■ m10 8%",
        " " * 22 + "■ m11 8%",
    ]


def test_waffle_prints_without_escape_codes(tmp_path, capsys):
    ctx = _loads(tmp_path, ("a", 50))
    assert run_plugin(ctx, "mix", "-o waffle --since 2026-01-01") == 0
    out = capsys.readouterr().out
    assert "\x1b" not in out
    assert "■ a 100%" in out


def test_waffle_with_nothing_to_draw(tmp_path):
    ctx = _loads(tmp_path, ("a", 50))
    old = run(ctx, "-o waffle --until 2026-10-01")
    assert old.lines == ["No sRPE load in this window."]
    unconfigured = run(make_ctx(tmp_path, config=None), "-o waffle")
    assert unconfigured.lines == ["No categories configured for mix."]
    with pytest.raises(ValueError, match="output must be one of: table, waffle"):
        run(ctx, "-o pie")


# AC 7: 720, 310, 260, 150 and 90 of 1530 AU are 47.06, 20.26, 16.99, 9.80 and
# 5.88%; the floors sum to 97, and 16.99, 5.88 and 9.80 get the 3 points left
def test_brief(tmp_path):
    ctx = make_ctx(tmp_path)
    shares = "bjj 47%, strength 20%, skill 17%, conditioning 10%, (uncategorized) 6%"
    assert run(ctx).brief == (shares,)
    assert run(ctx, "-o waffle").brief == (shares,)


def test_no_brief_without_load(tmp_path):
    assert run(make_ctx(tmp_path), "--until 2026-09-01 -s 2026-08-01").brief == ()
    assert run(make_ctx(tmp_path, config=None)).brief == ()


# AC 25
def test_brief_of_old_data(tmp_path):
    ctx = _loads(tmp_path, ("a", 60), ("b", 40))
    kwargs = {"latest": "8w", "today": date(2027, 6, 1)}
    for output in ("table", "waffle"):
        result = PLUGINS["mix"]["fn"](ctx, output=output, **kwargs)
        assert result.brief == ("a 60%, b 40%", "none in last 8 weeks")
