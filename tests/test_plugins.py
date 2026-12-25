"""Tests for the plugin system."""

import textwrap
from datetime import date
from pathlib import Path

import pytest

from ox.cli import print_load_summary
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

    def test_two_item_list_refused(self, tmp_path):
        code = textwrap.dedent("""\
            def register():
                d = {"fn": print, "description": "", "params": []}
                return [{**d, "name": "a"}, {**d, "name": "b"}]
        """)
        loaded = _load(tmp_path, '@plugin "p.py"\n', {"p.py": code})
        assert "a" not in loaded.ctx.plugins and "b" not in loaded.ctx.plugins
        path = (tmp_path / "p.py").resolve()
        assert loaded.plugin_warnings == (
            f"{path} registers 2 plugins; a file may register one. Not loaded.",
        )

    def test_ignores_file_without_register(self, tmp_path):
        loaded = _load(
            tmp_path, '@plugin "no_register.py"\n', {"no_register.py": "x = 1\n"}
        )
        assert loaded.user_plugins == ()

    def test_handles_register_error(self, tmp_path):
        code = 'def register():\n    raise RuntimeError("boom")\n'
        loaded = _load(tmp_path, '@plugin "bad_plugin.py"\n', {"bad_plugin.py": code})
        assert loaded.user_plugins == ()

    def test_handles_import_error(self, tmp_path):
        code = "import nonexistent_module_xyz\n"
        loaded = _load(tmp_path, '@plugin "broken.py"\n', {"broken.py": code})
        assert loaded.user_plugins == ()

    def test_missing_file(self, tmp_path):
        loaded = _load(tmp_path, '@plugin "does_not_exist.py"\n')
        assert loaded.user_plugins == ()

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
        assert loaded.plugin_warnings == ()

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

    def test_first_wins_same_file(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        loaded = _load(tmp_path, '@plugin "volume" "1"\n\n@plugin "volume" "2"\n')
        assert loaded.ctx.log.plugin_config("volume") == 1
        assert loaded.plugin_warnings == (
            "log.ox:3: 'volume' is already configured at log.ox:1; "
            "this config is ignored",
        )

    def test_first_wins_across_include(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        loaded = _load(
            tmp_path,
            '@plugin "volume" "1"\n@include "inc.ox"\n',
            {"inc.ox": '@plugin "volume" "2"\n'},
        )
        assert loaded.ctx.log.plugin_config("volume") == 1
        assert loaded.plugin_warnings == (
            "inc.ox:1: 'volume' is already configured at log.ox:1; "
            "this config is ignored",
        )

    def test_first_wins_file_then_name(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        loaded = _load(
            tmp_path,
            '@plugin "fixture.py" "1"\n@plugin "fixture" "2"\n',
            {"fixture.py": _plugin_code("fixture")},
        )
        assert loaded.ctx.log.plugin_config("fixture") == 1
        assert loaded.plugin_warnings == (
            "log.ox:2: 'fixture' is already configured at log.ox:1; "
            "this config is ignored",
        )

    @pytest.mark.parametrize(
        "config,reason",
        [
            ("{'a': [}", "doesn't parse: closing parenthesis '}' does not match"),
            ("open('x')", "doesn't parse: \"open('x')\" is not a literal (line 1)"),
        ],
    )
    def test_unparsable(self, tmp_path, monkeypatch, config, reason):
        monkeypatch.chdir(tmp_path)
        loaded = _load(
            tmp_path,
            f'@plugin "volume" "{config}"\n2025-01-10 T pullups: BW 5x10\n',
        )
        assert loaded.ctx.log.plugin_config("volume") is None
        assert len(loaded.plugin_warnings) == 1
        assert loaded.plugin_warnings[0].startswith(
            f"log.ox:1: config for 'volume' {reason}"
        )
        assert loaded.ctx.db.execute("SELECT count(*) FROM sessions").fetchone() == (1,)

    def test_unknown_name(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        loaded = _load(tmp_path, '@plugin "nope" "{}"\n')
        assert loaded.plugin_warnings == ("log.ox:1: config for unknown plugin 'nope'",)

    def test_failed_file_with_config_adds_no_warning(self, tmp_path):
        loaded = _load(tmp_path, '@plugin "missing.py" "{}"\n')
        assert loaded.plugin_warnings == ()

    def test_load_summary_prints_warnings(self, tmp_path, monkeypatch, capsys):
        monkeypatch.chdir(tmp_path)
        loaded = _load(tmp_path, '@plugin "nope" "{}"\n')
        print_load_summary(loaded)
        out = capsys.readouterr().err
        lines = out.splitlines()
        assert lines.index("log.ox:1: config for unknown plugin 'nope'") > 0
        assert "Loaded 0 completed" in lines[0]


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
