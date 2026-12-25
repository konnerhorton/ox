"""Tests for the plugin system."""

import textwrap
from datetime import date
from pathlib import Path

import pytest

from ox.data import Issue
from ox.load import load_log
from ox.plugins import (
    CommandOutcome,
    PluginContext,
    TextResult,
    builtin_plugins,
    read_plugin_config,
    run_command,
)
from ox.sql_utils import plugin_usage


def test_every_builtin_registers_one():
    from ox.builtins import e1rm, formats, srpe, volume, weighin, wendler531

    for mod in (volume, e1rm, weighin, wendler531, srpe, formats):
        descs = mod.register()
        if isinstance(descs, dict):
            descs = [descs]
        assert len(descs) == 1, mod.__name__
        assert descs[0]["name"] in builtin_plugins()


def _plugin_code(name: str) -> str:
    return textwrap.dedent(f"""\
        def _fn(ctx):
            return [], []

        def register():
            return {{"name": "{name}", "fn": _fn, "description": "", "params": []}}
    """)


def _registers(expression: str) -> str:
    return f"def register():\n    return {expression}\n"


def _issues(loaded) -> list[tuple[int, str]]:
    assert all(i.severity == "error" and i.left_out is None for i in loaded.issues)
    return [(i.line, i.message) for i in loaded.issues]


def _load(tmp_path: Path, src: str, files: dict[str, str] | None = None):
    """Write the log and any other files under tmp_path, then load_log it."""
    for rel, text in (files or {}).items():
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    log_file = tmp_path / "log.ox"
    log_file.write_text(src)
    return load_log(log_file)


class TestLoadFromLogDirectives:
    """Test @plugin directive discovery."""

    def test_loads_plugin_from_directive(self, tmp_path):
        loaded = _load(
            tmp_path,
            '@plugin "my_plugin.py"\n',
            {"my_plugin.py": _plugin_code("from-directive")},
        )
        assert "from-directive" in loaded.ctx.plugins
        assert "from-directive" in loaded.user_plugins

    def test_one_item_list(self, tmp_path):
        code = textwrap.dedent("""\
            def register():
                return [{"name": "listed", "fn": print, "description": "", "params": []}]
        """)
        loaded = _load(tmp_path, '@plugin "p.py"\n', {"p.py": code})
        assert "listed" in loaded.ctx.plugins

    # docs/work/log-loading.md AC 10
    @pytest.mark.parametrize(
        "code, reason",
        [
            (None, "no such file"),
            (
                "import nonexistent_xyz\n",
                "ModuleNotFoundError: No module named 'nonexistent_xyz' (line 1)",
            ),
            ("x = (\n", "SyntaxError: '(' was never closed (mine.py, line 1)"),
            ("raise ValueError('a\\nb')\n", "ValueError: a b (line 1)"),
            ("raise SystemExit\n", "SystemExit (line 1)"),
            (
                "\ndef register():\n    1 / 0\n",
                "ZeroDivisionError: division by zero (line 3)",
            ),
            ("x = 1\n", "it has no register() function"),
            (_registers("[]"), "it registers 0 plugins; a file must register one"),
            (
                _registers("[{'name': 'a', 'fn': print}, {'name': 'b', 'fn': print}]"),
                "it registers 2 plugins; a file must register one",
            ),
            (_registers("None"), "register() returned NoneType, not a dict"),
            (_registers("{'fn': print}"), "the plugin it registers has no name"),
            (
                _registers("{'name': 'a'}"),
                "the plugin it registers has no function `fn`",
            ),
        ],
    )
    def test_file_that_doesnt_load(self, tmp_path, capfd, code, reason):
        """The config on the line adds no second issue, and the rest loads."""
        files = {} if code is None else {"mine.py": code}
        entry = "2025-01-10 T pullups: BW 5x10\n"
        loaded = _load(tmp_path, entry + '@plugin "mine.py" "{}"\n', files)
        message = f"can't load plugin {tmp_path / 'mine.py'}: {reason}"
        assert loaded.issues == (Issue.at_directive(tmp_path / "log.ox", 2, message),)
        assert loaded.issues[0].severity == "error"
        assert loaded.user_plugins == ()
        assert loaded.ctx.plugins.keys() == builtin_plugins().keys()
        assert len(loaded.log.sessions) == 1
        assert capfd.readouterr() == ("", "")

    def test_the_first_file_with_a_name_wins(self, tmp_path):
        a, b = _plugin_code("same"), _plugin_code("same").replace('""', '"second"')
        src = '@plugin "a.py"\n\n@plugin "b.py" "1"\n'
        loaded = _load(tmp_path, src, {"a.py": a, "b.py": b})
        assert loaded.ctx.plugins["same"]["description"] == ""
        assert loaded.log.plugin_config("same") is None
        assert _issues(loaded) == [
            (3, f"plugin 'same' is already defined at {tmp_path / 'log.ox'}:1")
        ]

    def test_a_file_may_replace_a_builtin(self, tmp_path):
        loaded = _load(tmp_path, '@plugin "v.py"\n', {"v.py": _plugin_code("volume")})
        assert loaded.issues == ()
        assert loaded.user_plugins == ("volume",)
        assert loaded.ctx.plugins["volume"]["description"] == ""

    def test_path_in_include_resolves_against_its_file(self, tmp_path):
        loaded = _load(
            tmp_path,
            '@include "sub/inc.ox"\n',
            {
                "sub/inc.ox": '@plugin "plugins/x.py"\n',
                "sub/plugins/x.py": _plugin_code("x"),
            },
        )
        assert "x" in loaded.user_plugins


class TestRegistries:
    """The plugins belong to the loaded log."""

    def test_separate(self, tmp_path):
        """AC 11: whichever log loads last."""
        for name in ("a", "b"):
            (tmp_path / name).mkdir()
        files = {"mine.py": _plugin_code("mine")}
        mine = '@plugin "mine.py"\n'
        before = _load(tmp_path / "a", mine, files).ctx
        without = _load(tmp_path / "b", "").ctx
        after = _load(tmp_path / "a", mine, files).ctx
        for ctx in (before, after):
            assert run_command(ctx, "mine").stopped is None
        assert run_command(without, "mine").message == "unknown plugin: mine"

    def test_a_deleted_file_goes_with_the_next_load(self, tmp_path):
        src = '@plugin "gone.py"\n'
        loaded = _load(tmp_path, src, {"gone.py": _plugin_code("gone")})
        assert "gone" in loaded.ctx.plugins
        (tmp_path / "gone.py").unlink()
        assert "gone" not in _load(tmp_path, src).ctx.plugins

    def test_no_globals(self):
        """AC 17."""
        import ox.plugins

        for name in ("PLUGINS", "USER_PLUGINS", "LOAD_WARNINGS"):
            assert not hasattr(ox.plugins, name)


class TestPluginConfig:
    """Configs from @plugin directives reach the plugin through ctx.log."""

    def test_config_on_file_line(self, tmp_path):
        loaded = _load(
            tmp_path,
            '@plugin "fixture.py" "{\'a\': [1, 2]}"\n',
            {"fixture.py": _plugin_code("fixture")},
        )
        assert loaded.ctx.log.plugin_config("fixture") == {"a": [1, 2]}
        assert loaded.issues == ()

    def test_config_by_name(self, tmp_path):
        loaded = _load(
            tmp_path,
            '@plugin "fixture.py"\n@plugin "fixture" "{\n  \'a\': [1, 2],  # c\n}"\n',
            {"fixture.py": _plugin_code("fixture")},
        )
        assert loaded.ctx.log.plugin_config("fixture") == {"a": [1, 2]}

    def test_unconfigured_is_none(self, tmp_path):
        loaded = _load(
            tmp_path, '@plugin "fixture.py"\n', {"fixture.py": _plugin_code("fixture")}
        )
        assert loaded.ctx.log.plugin_config("fixture") is None
        assert loaded.ctx.log.plugin_config("volume") is None

    def test_builtin_by_name(self, tmp_path):
        loaded = _load(tmp_path, '@plugin "volume" "{\'x\': 1}"\n')
        assert loaded.ctx.log.plugin_config("volume") == {"x": 1}

    def test_config_in_include(self, tmp_path):
        loaded = _load(
            tmp_path,
            '@include "sub/inc.ox"\n',
            {"sub/inc.ox": '@plugin "volume" "[1]"\n'},
        )
        assert loaded.ctx.log.plugin_config("volume") == [1]

    @pytest.mark.parametrize(
        "src, more, name, line",
        [
            ('@plugin "volume" "1"\n\n@plugin "volume" "2"\n', "", "volume", 3),
            (
                '@plugin "volume" "1"\n@include "inc.ox"\n',
                '\n@plugin "volume" "2"\n',
                "volume",
                2,
            ),
            ('@plugin "fixture.py" "1"\n@plugin "fixture" "2"\n', "", "fixture", 2),
        ],
    )
    def test_first_wins(self, tmp_path, src, more, name, line):
        files = {"fixture.py": _plugin_code("fixture"), "inc.ox": more}
        loaded = _load(tmp_path, src, files)
        assert loaded.ctx.log.plugin_config(name) == 1
        file = tmp_path / "log.ox"
        assert _issues(loaded) == [
            (
                line,
                f"'{name}' is already configured at {file}:1; this config is ignored",
            )
        ]
        assert loaded.issues[0].file == (tmp_path / "inc.ox" if more else file)

    @pytest.mark.parametrize(
        "config,reason",
        [
            ("{'a': [}", "closing parenthesis '}' does not match"),
            ("open('x')", "\"open('x')\" is not a literal (line 1)"),
        ],
    )
    def test_unparsable(self, tmp_path, config, reason):
        src = f'@plugin "volume" "{config}"\n2025-01-10 T pullups: BW 5x10\n'
        loaded = _load(tmp_path, src)
        assert loaded.ctx.log.plugin_config("volume") is None
        ((line, message),) = _issues(loaded)
        assert line == 1
        assert message.startswith(f"config for 'volume' doesn't parse: {reason}")
        assert len(loaded.log.sessions) == 1

    def test_unknown_name(self, tmp_path):
        loaded = _load(tmp_path, '@plugin "nope" "{}"\n')
        assert _issues(loaded) == [(1, "config for unknown plugin 'nope'")]

    def test_name_without_config(self, tmp_path):
        ((line, message),) = _issues(_load(tmp_path, '\n@plugin "mix"\n'))
        assert (line, message.split(":")[0]) == (2, '@plugin "mix" does nothing')

    def test_issues_are_in_line_order_with_the_texts(self, tmp_path):
        loaded = _load(tmp_path, 'junk\n@plugin "nope" "1"\njunk\n')
        assert [i.line for i in loaded.issues] == [1, 2, 3]
        assert loaded.log.issues == loaded.issues


class TestReadPluginConfig:
    def test_literals(self):
        assert read_plugin_config(" {'a': (1, 'b'), 'c': None} ") == {
            "a": (1, "b"),
            "c": None,
        }

    @pytest.mark.parametrize(
        "text,reason",
        [
            ("{'a': [}", "closing parenthesis '}' does not match"),
            ("{\n  'a': x,\n}", "'x' is not a literal (line 2)"),
            ("{'a': 1 + 'b'}", "not a Python literal"),
            ("1 +", "invalid syntax (line 1)"),
            ("  \n ", "the config is empty"),
        ],
    )
    def test_rejects(self, text, reason):
        with pytest.raises(ValueError) as e:
            read_plugin_config(text)
        assert str(e.value).startswith(reason)
        assert "\n" not in str(e.value)


class TestPluginUsageCommand:
    """Test plugin_usage output format."""

    def test_starts_with_name(self):
        entry = {"params": [{"name": "x", "type": str, "required": True}]}
        usage = plugin_usage("test", entry)
        assert usage.startswith("test ")
        assert "run " not in usage


class TestRunCommand:
    """docs/work/tui-panels.md AC 1: an outcome for every command, never a raise."""

    USAGE = "echo -t/--text <text> [--count <count>]"

    @pytest.fixture
    def ctx(self):
        def echo(ctx, text, count=1, today=None):
            if text == "value":
                raise ValueError("bad value")
            if text == "runtime":
                raise RuntimeError("boom")
            return TextResult(f"{text} {count} {today}")

        entry = {
            "name": "echo",
            "fn": echo,
            "description": "",
            "params": [
                {"name": "text", "type": str, "required": True, "short": "t"},
                {"name": "count", "type": int, "required": False, "default": 1},
            ],
        }
        plain = {"name": "plain", "fn": lambda ctx: TextResult("hi")}
        return PluginContext(None, None, {"echo": entry, "plain": plain})

    def test_result(self, ctx):
        outcome = run_command(ctx, "Echo  -t 'a b' --count 2")
        assert outcome == CommandOutcome(TextResult("a b 2 None"), usage=self.USAGE)

    def test_today_reaches_only_plugins_that_take_it(self, ctx):
        today = date(2026, 10, 31)
        assert run_command(ctx, "echo -t a", today).result.text == "a 1 2026-10-31"
        assert run_command(ctx, "plain", today).result == TextResult("hi")

    @pytest.mark.parametrize(
        "command, stopped, message",
        [
            ("echo --help", "help", None),
            ("echo", "usage", None),
            ("echo --count 2", "usage", "Missing required flag(s): --text"),
            ("echo --nope 1", "usage", "Unknown flag: --nope"),
            ("echo -t 'a", "usage", "No closing quotation"),
            ("echo -t value", "failed", "bad value"),
            ("echo -t runtime", "failed", "error: RuntimeError: boom"),
        ],
    )
    def test_stopped(self, ctx, command, stopped, message):
        assert run_command(ctx, command) == CommandOutcome(
            stopped=stopped, message=message, usage=self.USAGE
        )

    @pytest.mark.parametrize("command", ["nope -m x", ""])
    def test_unknown_plugin(self, ctx, command):
        outcome = run_command(ctx, command)
        assert outcome.stopped == "usage"
        assert outcome.message.startswith("unknown plugin: ")
        assert outcome.usage is None
