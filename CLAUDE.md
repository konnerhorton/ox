# Ox

Plain text training log parser and analyzer.
Uses a custom tree-sitter grammar to parse `.ox` log files into structured data for querying and analysis.
Status and what's next: `STATUS.md`.

## Usage Notes
- `SPEC.md` is your guide for the goals, non-goals, and roadmap for this repo.
- Work follows the spec-driven-development process: each unit of work (feature, fix, decision) gets a
  branch and a `docs/work/<branch>.md` holding its intent, spec and plan. Files for merged units are history.
- `docs/work/TODO.md` is the backlog, referenced as "TODO #n".
- `GLOSSARY.md` defines the words for what ox shows (panel, summary, brief, group, main pane). Use them in code
  and docs.
- If you edit `tree-sitter-ox/grammar.js`, regenerate the parser:
  ```bash
  cd tree-sitter-ox && tree-sitter generate && cd ..
  ```
  The grammar is compiled into ox-train itself as `ox._grammar` (root `setup.py`). `[tool.uv] cache-keys`
  in `pyproject.toml` lists `parser.c`, so the next `uv sync` or `uv run` rebuilds the extension.
- Symptom of a stale C extension: a large, scattered wave of "Syntax error" diagnostic failures across
  `test_parse`/`test_db`/`test_integration` while `git status` is clean and `grammar.js` visibly contains the rule
  being rejected. Force a rebuild with `uv sync --reinstall-package ox-train` before investigating further.
- Releasing the VSCode extension (`editors/vscode`): bump `version` in `package.json`, add a `CHANGELOG.md`
  entry, then `npm install && npx -p node@22 -p @vscode/vsce -c "vsce package"` (system Node is 18, an apt
  package — don't replace it; `vsce` needs ≥20). Upload the `.vsix` at
  https://marketplace.visualstudio.com/manage via the extension's ⋯ → Update. No PAT: Azure DevOps rejects
  the personal Microsoft account ("does not exist in tenant 'Microsoft Services'").
- The VSCode extension deliberately ships no color theme: a theme replaces the user's wholesale and
  leaves other languages uncolored. Pick grammar scopes by checking how the built-in theme JSON
  (`/usr/share/code/resources/app/extensions/theme-defaults/themes/`) resolves them, not from
  memory. VS Code's defaults are now Dark 2026 / Light 2026, and `keyword.operator` is uncolored
  in all of them.
- The micro plugin (`editors/micro`) likewise ships no colorscheme. Its `syntax/ox.yaml` uses only groups that
  micro's built-in colorschemes define, checked against the `color-link` lines in the binary
  (`strings /usr/bin/micro | grep '^color-link'`). RE2 takes the first matching alternative, not the longest,
  so put longer alternatives (progressive weights) first.
- `PLUGINS` is a global registry and some tests clear it: a test that looks up a builtin calls `load_plugins()`
  first rather than relying on an earlier load.
- TUI tests (`tests/test_tui.py`) are sync and wrap `App.run_test()` in `asyncio.run` (no async test plugin).
  Textual's headless driver can't suspend, so tests that press `e` replace `OxApp.run_editor` with a fake. On
  `App`, `log` is Textual's logger: the app keeps the training log as `ox_log`. Pass `OxApp` a `today`, which it
  hands to the panels' plugins, or their windows count from the real date.
- Tests never read the real `~/.config/ox/config.toml`: an autouse fixture in `tests/conftest.py` points
  `XDG_CONFIG_HOME` at an empty folder. A script outside pytest that runs `ox` with no file does read it.
- The REPL reads nothing from piped stdin ("Input is not a terminal"). To run a command from a script, use
  `ox [FILE] <command> [args...]`: results on stdout, the rest on stderr, exit codes in SPEC "CLI".

## Commands

```bash
uv run pytest                  # run all tests
uv run pytest tests/test_parse.py  # run a specific test file
uv run ruff check src/ tests/  # lint
uv run ruff format src/ tests/ # format
```

## Project Structure

Where the layout isn't obvious from the file names:

```
src/ox/
  parse.py      - Tree-sitter node → data structures (the core parser)
  sql_utils.py  - Helpers for plugins: parse_plugin_args, plugin_usage, weight_sql_expr, time_bin_expr,
                  time_window (--since/--until/--latest)
  plot.py       - Thin facade over plotext (scatter, multi_line, bar); returns PlotResult lines
  completion.py - REPL tab completion, including add's line and name completers
  render.py     - How a plugin result looks: printed, as a panel's brief, and in full in the TUI's main pane
  config.py     - The default log: ~/.config/ox/config.toml, and the rule that tells a log from a command
  editor.py     - $VISUAL/$EDITOR command line, shared by `ox edit` and the TUI
  tui.py        - `ox [FILE] tui`, the Textual app: layout, keys, reloading; imported only when tui runs
  session_view.py - A session as the TUI shows it: the comparison table and the notes (rich, no Textual)
  grammar.py    - LANGUAGE: the compiled grammar (C extension ox._grammar, built from _grammar.c by setup.py)
tests/
  conftest.py      - Shared fixtures (simple_log_*, log_with_*, weigh_in_multi_scale_*, simple_db, example_db)
  test_reports.py  - SQL utils, volume plugin, arg parsing, plugin registry
  test_cli_add.py  - add end to end through prompt_toolkit pipe input (paced: completion is async)
  smoke.py         - Installed-package smoke test (run by cibuildwheel and the release workflow, not pytest)
examples/
  example.ox       - Reference log: entries, sessions, movement definitions
  advanced.ox      - 8 weeks of sRPE-tracked training
  plugin_template.py, plugins/ - Starting points for user plugins
```

## .ox File Format

Every form, with examples: `docs/getting-started.md` (`@template` is only in the grammar; it's parsed and not
processed).

Weight, duration, and distance are independent per-set fields — a set may carry all of them at once.
Each applies to every rep in the set, so totals multiply by reps (`3x6 50yd` is 900yd, `3x5 PT30S` is 7m30s).
Given once, a field broadcasts across every set; given as a `/`-list, it maps one value per set.
Set count comes from the rep scheme (`5x1` is five sets of one rep). With no rep scheme, the count is
the length of the longest `/`-list, defaulting to one set — so `run: PT30M` is a single 30-minute set.

Planning is expressed only by a session block's `completed: false`; a single-line entry always records
training that happened.

## Conventions

- Python 3.12, dependencies managed with uv
- Frozen dataclasses with `slots=True` for data structures
- `pint.Quantity` for all weight values (never raw numbers)
- Movement names are hyphenated lowercase (e.g. `kb-oh-press`, `bench-press`)
- `to_ox()` methods serialize back to .ox format (round-trip support)
- Tree-sitter nodes are processed in `parse.py`; data structures live in `data.py` — keep this separation
- All analysis features are plugins (builtins or user-defined). Plugins receive `PluginContext(db, log)` and return
  `TableResult`, `TextResult`, `PlotResult` or `PanelsResult`
- Plugin param `name`s are Python identifiers; the CLI flag is the name with `_` → `-` (`start_date` →
  `--start-date`, the only accepted spelling)
- A plugin param named `movement` or `movements` gets movement-name completion in the REPL (`ox.completion`)
- A plugin param named `session` gets completion of completed session names, inserted shell-quoted
- Published docs (`docs/*.md` outside `docs/work/`, `README.md`) and `CHANGELOG.md` show only shipped plugins in
  examples; an intent's hypothetical plugins stay in its work file (`tests/test_mix.py` checks the known ones)
- CLI commands: `plugins` to list available plugins, `query` for raw SQL. Plugins are invoked by name directly
  (e.g. `volume -m squat`)

