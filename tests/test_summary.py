"""The summary builtin (docs/work/repl-summary.md acceptance criteria)."""

from datetime import date
from pathlib import Path

import pytest

from ox.builtins.summary import DEFAULT_PANELS, startup_enabled, summary_report
from ox.cli import show_plugin_list
from ox.load import load_log
from ox.plugins import Panel, TableResult, builtin_plugins
from ox.sql_utils import parse_plugin_args

EXAMPLES = Path(__file__).parent.parent / "examples"
TODAY = date(2026, 11, 22)

# Sessions, but no sRPE, weigh-ins or mix config
SESSIONS = """\
@session
date: 2026-11-20
name: lower
squat: 80kg 3x5
@end

@session
date: 2026-11-13
name: lower
squat: 75kg 3x5
@end

2026-11-18 T bike: PT20M
"""

BOOM = """\
def fn(ctx):
    raise RuntimeError("boom")


def register():
    return {"name": "boom", "fn": fn, "description": "fails", "params": []}
"""


def _summary(tmp_path, config: str | None = None, extra: str = ""):
    """Load a log of SESSIONS (with summary's config, if any) and run summary."""
    head = f'@plugin "summary" "{config}"\n' if config is not None else ""
    path = tmp_path / "log.ox"
    path.write_text(head + extra + SESSIONS)
    loaded = load_log(path)
    db, ctx = loaded.db, loaded.ctx
    try:
        return summary_report(ctx, today=TODAY)
    finally:
        db.close()


def _titles(result) -> list[str]:
    return [p.title for p in result.panels]


# AC 2
def test_defaults_without_data_show_only_panels_with_data(tmp_path):
    result = _summary(tmp_path)
    assert _titles(result) == ["progress -n 3", "movements -n 8"]
    assert result.warnings == ()


# AC 3
def test_configured_panels_in_order(tmp_path):
    result = _summary(tmp_path, "{'panels': ['movements -n 2', 'progress -n 1']}")
    assert _titles(result) == ["movements -n 2", "progress -n 1"]
    assert all(p.error is None for p in result.panels)
    assert len(result.panels[0].result.rows) == 2


# AC 6
@pytest.mark.parametrize(
    "config, warning, titles",
    [
        ("{'enabeld': False}", "'enabeld'", ["progress -n 3", "movements -n 8"]),
        ("{'enabled': 'no'}", "'enabled'", ["progress -n 3", "movements -n 8"]),
        ("['srpe']", "expected a dict", ["progress -n 3", "movements -n 8"]),
        (
            "{'panels': 'mix'}",
            "'panels' must be a list",
            ["progress -n 3", "movements -n 8"],
        ),
        ("{'panels': ['mix', 3]}", "panels item 2", ["mix"]),
        ("{'panels': ['mix', '  ']}", "panels item 2", ["mix"]),
    ],
)
def test_bad_config_warns_and_falls_back(tmp_path, config, warning, titles):
    result = _summary(tmp_path, config)
    assert len(result.warnings) == 1
    assert result.warnings[0].startswith("summary config:")
    assert warning in result.warnings[0]
    assert _titles(result) == titles


def test_bad_config_still_enabled(tmp_path):
    for config in ("{'enabeld': False}", "{'enabled': 'no'}", "['srpe']"):
        path = tmp_path / "log.ox"
        path.write_text(f'@plugin "summary" "{config}"\n' + SESSIONS)
        loaded = load_log(path)
        log, db = loaded.log, loaded.db
        db.close()
        assert startup_enabled(log), config


@pytest.mark.parametrize(
    "config, enabled",
    [
        (None, True),
        ("{'enabled': True}", True),
        ("{'enabled': False}", False),
        ("{'panels': []}", False),
        ("{'panels': ['mix']}", True),
    ],
)
def test_startup_enabled(tmp_path, config, enabled):
    head = f'@plugin "summary" "{config}"\n' if config else ""
    path = tmp_path / "log.ox"
    path.write_text(head + SESSIONS)
    loaded = load_log(path)
    log, db = loaded.log, loaded.db
    db.close()
    assert startup_enabled(log) is enabled


# AC 4: disabled at startup, but the command still runs the defaults
def test_disabled_summary_still_runs(tmp_path):
    result = _summary(tmp_path, "{'enabled': False}")
    assert _titles(result) == ["progress -n 3", "movements -n 8"]


# AC 5
def test_no_panels(tmp_path):
    result = _summary(tmp_path, "{'panels': []}")
    assert result.panels == ()
    assert result.warnings == ()


# AC 7
def test_failing_panels_show_their_errors(tmp_path):
    (tmp_path / "boom.py").write_text(BOOM)
    panels = [
        "bogus",
        "query SELECT 1",
        "summary",
        "movements --nope",
        "movements --sort bogus",
        "boom",
        "progress -n 1",
    ]
    config = "{'panels': [" + ", ".join(f"'{p}'" for p in panels) + "]}"
    result = _summary(tmp_path, config, extra='@plugin "boom.py"\n')
    assert _titles(result) == panels
    errors = [p.error for p in result.panels]
    with pytest.raises(ValueError) as sort_error:
        builtin_plugins()["movements"]["fn"](
            None,
            **parse_plugin_args(
                builtin_plugins()["movements"]["params"], "--sort bogus"
            ),
        )
    assert errors[:6] == [
        "unknown plugin: bogus",
        "unknown plugin: query",
        "summary can't be a panel",
        "Unknown flag: --nope",
        str(sort_error.value),
        "error: RuntimeError: boom",
    ]
    assert errors[6] is None
    assert isinstance(result.panels[6].result, TableResult)
    assert result.panels[6].result.rows


def test_failing_default_panel_shows(tmp_path, monkeypatch):
    def broken(ctx, **kwargs):
        raise RuntimeError("down")

    path = tmp_path / "log.ox"
    path.write_text(SESSIONS)
    loaded = load_log(path)
    db, ctx = loaded.db, loaded.ctx
    monkeypatch.setitem(
        ctx.plugins, "weighin", {**ctx.plugins["weighin"], "fn": broken}
    )
    result = summary_report(ctx, today=TODAY)
    db.close()
    assert result.panels[-1] == Panel(
        "weighin -o stats", error="error: RuntimeError: down"
    )


def test_missing_required_arg_is_a_usage_error(tmp_path):
    result = _summary(tmp_path, "{'panels': ['e1rm']}")
    assert result.panels[0].error.startswith("Usage: e1rm")


def test_help_panel_shows_its_usage(tmp_path):
    result = _summary(tmp_path, "{'panels': ['volume --help']}")
    assert result.panels[0].error.startswith("Usage: volume -m/--movement <movement>")


def test_plugin_returning_panels_cant_be_a_panel(tmp_path):
    (tmp_path / "nest.py").write_text(
        "from ox.plugins import PanelsResult\n\n"
        "def register():\n"
        "    return {'name': 'nest', 'fn': lambda ctx: PanelsResult(()),"
        " 'description': 'x', 'params': []}\n"
    )
    result = _summary(tmp_path, "{'panels': ['nest']}", extra='@plugin "nest.py"\n')
    assert result.panels[0].error == "nest returns panels; it can't be a panel"


# AC 8 (data half)
def test_empty_configured_panel_has_no_data(tmp_path):
    result = _summary(tmp_path, "{'panels': ['weighin -o stats']}")
    (panel,) = result.panels
    assert panel.error is None
    assert isinstance(panel.result, TableResult)
    assert panel.result.rows == []


# AC 9 (data half)
def test_mix_panel_keeps_its_warnings(tmp_path):
    extra = (
        "@plugin \"mix\" \"{'categories': ['strength']}\"\n"
        "@movement squat\ntag: strength\n@end\n"
        "2026-11-19 T rope: PT5M\n"
    )
    result = _summary(tmp_path, "{'panels': ['mix']}", extra=extra)
    (panel,) = result.panels
    assert panel.result.rows
    assert len(panel.result.warnings) == 2  # bike and rope are in no category


# AC 11
def test_today_reaches_each_panel():
    today = date(2025, 3, 1)
    loaded = load_log(EXAMPLES / "advanced.ox")
    db, ctx = loaded.db, loaded.ctx
    try:
        result = summary_report(ctx, today=today)
        by_title = {p.title: p for p in result.panels}
        for command in DEFAULT_PANELS:
            if command not in by_title:
                continue
            name, _, args = command.partition(" ")
            entry = builtin_plugins()[name]
            kwargs = parse_plugin_args(entry["params"], args)
            if name != "weighin":
                kwargs["today"] = today
            assert by_title[command].result == entry["fn"](ctx, **kwargs), command
        assert "srpe -o load" in by_title and "weighin -o stats" in by_title
    finally:
        db.close()


def test_summary_is_listed_by_plugins(capsys):
    show_plugin_list(builtin_plugins())
    assert "summary" in capsys.readouterr().out


# docs/work/tui-panels.md AC 8
@pytest.mark.parametrize("pair", ["['movements', 'mix']", "('movements', 'mix')"])
def test_a_pair_shows_only_its_first_command(tmp_path, pair):
    result = _summary(tmp_path, f"{{'panels': [{pair}, 'progress']}}")
    assert _titles(result) == ["movements", "progress"]
    assert result.warnings == ()


@pytest.mark.parametrize(
    "item",
    ["['movements']", "['movements', 'mix', 'srpe']", "['movements', 3]", "['a', '']"],
)
def test_a_list_that_isnt_a_pair_is_skipped(tmp_path, item):
    result = _summary(tmp_path, f"{{'panels': [{item}, 'progress']}}")
    assert _titles(result) == ["progress"]
    assert result.warnings == (
        f"summary config: panels item 1 ({item}) is not a command; skipped",
    )
