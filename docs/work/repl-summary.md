# repl-summary: show a summary of the log when the REPL starts

## Intent

### Goal
When `ox <file>` loads a log, it prints a summary made of a few `rich` panels laid out side by side, then shows the
usual `ox>` prompt. Each panel is the output of a plugin command. The summary is itself a builtin plugin, `summary`,
configured from the log with an `@plugin` directive that takes a config string, as Beancount's `plugin` does:

```
@plugin "summary" "{
  'enabled': True,
  'panels': [
    'srpe -o load',
    'progress -n 3',
    'movements -m squat,bench-press,deadlift',
  ],
}"
```

(The 2026-11-17 example named `sessions` and `srpe -o acwr`, which were never built; decision 13 replaced them.)

### Why
- Today, opening the log shows only a load count. Seeing where training stands (recent sessions, when a key lift was
  last trained, training load, weight trend) means running several plugins by hand every time. `add` now writes
  sessions from the REPL, so the REPL is where you start a training day, and it should open on where things stand.
- We considered a full-screen dashboard (persistent panes, a form for `add`, live reload) and set it aside. It is
  several times the code, harder to test, and needs layouts for narrow terminals. A summary printed once with `rich`
  (already a dependency) gives most of the value. If it keeps feeling like it should stay on screen, that is the case
  for a full-screen version later, and the panels carry over because they are plugins.
- Config in the log, not beside it: the log is the source of truth (SPEC "Core Principles"), the settings travel with
  it, and lint and the LSP can check them while you edit. Beancount configures its plugins the same way.

### Constraints
- **Every panel is a plugin command:** a plugin name plus an argument string, parsed by `parse_plugin_args`, exactly
  as typed at the prompt. User plugins can be panels too.
- **The smallest grammar change that works.** `@plugin` gains an optional second string, the config. No new
  directive or block. The config is opaque to ox: each plugin parses its own, and it reaches the plugin through the
  log, so `PluginContext` stays `(db, log)`.
- **No new dependencies.** `ast.literal_eval` reads the config; `rich` lays out the panels.
- **Records, never prescribes** (SPEC non-goal "Not a workout planner or coach"). A panel may say "deadlift last
  trained 12 days ago", never "train deadlift today".
- **One panel can't break startup.** A panel that fails shows a one-line error in its place, and the REPL starts
  (decision 21).
- Fast enough to go unnoticed: the panels query the in-memory DB that is already built.

### Panels
The panels and the plugins behind them are decisions 8–12 (intent review, 2026-11-18). Each panel is a plugin worth
running by hand at the prompt, not one that exists only for the summary. All of them are built except the BJJ skills
panel (decision 19); the defaults are decision 20.

### Out of scope
- A full-screen dashboard, persistent panes, live reload on file change.
- Config for other plugins: the directive carries a config for any plugin name, but only `summary` reads one here.
- A user-level config file (e.g. `~/.config/ox/`).
- An e1RM panel (decision 7).
- Recommendations or planning output.
- A planned week compared with what was done. It may come back as a broader cycle plan (8–12 weeks) to compare
  against, as its own unit.

### SPEC sections touched
- "Core Principles": none changed; config in the log follows "Plain text is the source of truth".
- "Non-Goals": "No proprietary format extensions". The config string is a Python literal inside an ordinary quoted
  string, readable with no tooling; the spec confirms it stays within this.
- "Plugins": configuring plugins from the log is already there (`plugin-config`). This unit adds a fourth result
  type, `PanelsResult` (decision 18).
- "CLI": the REPL prints the summary at startup.
- `STATUS.md` "Done": the CLI bullet gains the startup summary; builtins gain `summary`.

### Decisions (intent review, 2026-11-17)
1. **Config lives in the log, through `@plugin`.** `@plugin "<x>" ["<config>"]`: a first argument ending in `.py`
   loads a file, as today; any other is the name of a plugin (builtin or user) being configured. Loading and
   configuring are separate lines. Chosen over an `ox.toml` beside the log (settings split from the log they describe)
   and over a new `@summary` block (more grammar for one feature).
2. **The config string is a Python literal read with `ast.literal_eval`,** multi-line allowed, as Beancount plugins
   do. Inner strings use single quotes. `summary` takes a dict, so it can grow keys: `enabled` (`False`: nothing at
   startup, the `summary` command still prints) and `panels` (a list of commands). No directive means the default
   panels.
3. **The summary is a builtin plugin, `summary`.** It keeps "all analysis features are plugins" true for the summary
   itself, and the REPL's `summary` command is an ordinary plugin call.
4. **No `tracked_movements` setting.** Tracked movements are written into a panel's args
   (`movements -m squat,deadlift`), so a panel is exactly a command you could type.
5. **Errors show as empty panels.** A panel that names an unknown plugin, has bad args or returns no rows shows as
   empty. Lint and the LSP report the unknown name, bad args and an unparsable config while you edit, so the summary
   doesn't need to. Superseded by decisions 20 and 21: lint doesn't check config contents (TODO #17).
6. **`reload` does not reprint the summary.** `add` reloads after every append, and the panels would follow each
   session logged. `reload` picks up config changes by re-parsing the log; type `summary` to see them.
7. **No e1RM panel in this unit.** `e1rm` takes one movement and lists every `^rm` day; a "latest e1RM per tracked
   lift" panel needs a multi-movement mode, which gets a TODO item.

### Decisions (intent review, 2026-11-18)
Evidence: the author's own log (about 2 years, 600+ sessions; sRPE on nearly every named session since April 2026,
never on single-line entries). Session names already sort sessions by type (`bjj-*`, `swim-*`, `run-*`, `upper-*`,
`lower-*`), and named sessions repeat with a fixed set of movements. Movements trained more than 100 times have gone
months untouched, and some qualities (grip) carried on under new movement names, so staleness per movement alone is
noisy.

8. **Load panel: rolling 7 days, plus a weighted short week.** The current calendar week so far is shown scaled to a
   full week, next to the rolling 7-day total, against the recent average and the range since sRPE began. No
   comparison by matching weekdays. A raw week-to-date total looks light early in the week (on a Wednesday the
   author's log showed under half a normal week).
9. **Recent sessions panel: what changed since the previous session of the same name.** The last few sessions, each
   with per-movement changes against the previous session with that name (load, reps, sets, duration, distance).
   The panel shows the deltas and gives no verdict: one change can raise volume and lower intensity at once (60lb
   3x5 to BW 3x10). Sessions with no comparable numbers (BJJ) show rolls and sRPE instead. Matching by name works
   because named sessions repeat.
10. **Skill maintenance panel, per movement and per skill family.** Counts over a short and a long window, last
    date, and the usual gap between sessions, sorted so "often before, rarely lately" comes first. Skill families
    come from movement tags, so swapping one exercise for another in the same family doesn't read as neglect.
    It records the pattern; it sets no targets (SPEC non-goal "Not a workout planner or coach").
    Where the groups come from is superseded by decision 15.
11. **Training mix panel, by category.** Sessions are categorized by session name, with movement tags as the fallback
    for single-line entries, which have no name. Effort can be counted as sRPE AU, time, or session count. The
    measure, the mapping from names to categories, and the windows are left to that plugin's own intent and spec.
    How a category is found is superseded by decision 16.
12. **Recent BJJ skills panel.** The latest `skill:` entries with their notes. For skill development these say more
    than a load number. Deferred by decision 19.
13. **The panels' plugins come first, in their own units, and this unit only arranges them.** Order: config through
    `@plugin` (decisions 1–2, split out of this unit because `mix` needs a config as well); shared time windows
    (`--since 8w`); `movements`; `mix`; the `srpe` load output; `progress`; then this unit. This replaces the
    `movements` and `sessions` builtins the 2026-11-17 intent listed under "Panels". The author's log is migrated
    to `@movement` definitions with skill-family tags before `movements` and `mix` are built.

### Decisions (after migrating the author's log, 2026-11-19)
Evidence: tagging all 117 movements in the author's log. A third grouping (category, family and tags) was too much
to maintain; most families repeated the name (`l-sit-*`, `dip-*`) or the other tags. The log now names movements
base, then equipment, then variant (`squat-zercher`, `dip-ring`), gives each movement one plain category tag, and
keeps family tags only where names can't group.

14. **The tooling assumes no tag or naming convention.** Every grouping a plugin uses (categories, skill groups) is
    a list of tags or name patterns (`l-sit*`) in that plugin's config, through `@plugin` (decisions 1–2). So the
    config must hold lists, not only scalar settings. The author's conventions stay in the author's log.
15. **Skill maintenance groups come from config** (amends decision 10): each group is tags or name patterns. The watch
    list may include movements outside any `skill` category (the author's swimming and sprints are conditioning).
16. **Training mix categories come from config** (amends decision 11): a list of category tags. A movement matching
    none or more than one gets a warning, not a guess. Session-name mapping is left to `mix`'s own intent.
17. **The `training` view drops movement entries that have no sets** (it inner-joins `sets`). The author's 90
    `bjj-skill` entries are notes only, so `mix` and the BJJ skills panel (decision 12) must not read only that view.
    Settle the fix (a left join, or a separate count) in the `mix` unit.

### Decisions (direction, 2026-11-24)
18. **Panels printed at startup, after a one-shot CLI.** Of three directions (panels printed at startup; a one-shot
    CLI first, then the panels; a full-screen interface now), the author chose the second. `one-shot-cli` merges first
    and gives the REPL and `ox <file> <command>` one command dispatch; this unit then prints panels at startup,
    returned as a new `PanelsResult` (titled plugin results the CLI lays out; SPEC "Plugins" changes). A full-screen
    interface comes later as its own unit. Chosen over a full-screen interface now: several times the code, harder to
    test, and it needs narrow layouts, an `add` form, live reload and a choice of prompt_toolkit full-screen vs Textual.

### Decisions (spec, 2026-11-24)
These settle the 2026-11-17 open questions, now that the panels' plugins are built.

19. **The BJJ skills panel (decision 12) is deferred** to TODO #26. No plugin lists `skill:` entries yet, and this
    unit only arranges plugins that exist (decision 13).
20. **Default panels:** `srpe -o load`, `progress -n 3`, `movements -n 8`, `mix`, `weighin -o stats`, in that order.
    A default panel with no data is left out, so a log with no sRPE, weigh-ins or `mix` config doesn't open on
    empty boxes it never asked for. A panel the user configured always shows. Settles open question 1.
21. **A failing panel shows a red one-line error in its place** (`error: RuntimeError: boom`), not an empty panel.
    Lint can't see runtime errors and doesn't check config contents (TODO #17), so the panel has to report itself.
    Amends decision 5; settles open question 2.
22. **Open questions 3 and 4 were settled by `plugin-config`:** the first config for a name wins and lint flags the
    rest; the config token may span lines (SPEC "Plugins").

## Spec

### Changes
- **`src/ox/plugins.py`:** new result types `Panel` and `PanelsResult`.
- **`src/ox/builtins/summary.py` (new):** the `summary` builtin. Reads its config, runs each panel's plugin, and
  returns a `PanelsResult`. Also `startup_enabled(log) -> bool`, which the CLI asks before printing at startup.
  Registered in `_load_builtins`.
- **`src/ox/cli.py`:** `render_result` splits into `result_renderable(result)`, which returns a `rich` renderable,
  and printing, so the REPL and the panels render a result the same way. `render_result` lays out a `PanelsResult`.
  The REPL prints the summary after the load lines and before the `Type 'help'` line; `help` lists `summary`.
- **`SPEC.md`:** "Plugins" names `PanelsResult` as a fourth result type; "CLI" says the REPL opens on the summary.
- **`docs/plugins.md`:** `summary`, its config and defaults; `PanelsResult` for plugin authors.
  **`docs/cli-reference.md`:** the startup summary and the `summary` command.
- **`docs/work/TODO.md`:** #26, the BJJ skills panel (decision 19).

### Decisions
1. **`PanelsResult` is titled plugin results** (SPEC "Plugins").
   ```python
   @dataclass(frozen=True, slots=True)
   class Panel:
       title: str
       result: TableResult | TextResult | PlotResult | None = None
       error: str | None = None   # one line, shown instead of a result

   @dataclass(frozen=True, slots=True)
   class PanelsResult:
       panels: tuple[Panel, ...]
       warnings: tuple[str, ...] = ()   # printed above the panels, as for a table
   ```
   A panel holds a result or an error, never both. Any plugin may return one; the CLI lays it out. A panel can't
   hold a `PanelsResult`: one level is all the layout handles.
2. **`summary`'s config** is a dict; every key is optional.
   - `enabled` (bool, default `True`): `False` prints nothing at startup; the `summary` command still prints.
   - `panels` (list of strings, default decision 20's list): each string a command as typed at the prompt.
     `[]` means no panels: nothing at startup, and the `summary` command prints `No panels.` on stderr.
   - No config, or no `panels` key, gives the defaults.
3. **A bad config warns and falls back; it never stops startup.** Each problem is one warning, beginning
   `summary config:`, in the result's `warnings`.
   - Not a dict: warning, and the whole config is ignored (defaults, enabled).
   - An unknown key: warning naming it; ignored.
   - `enabled` not a bool: warning; treated as `True`.
   - `panels` not a list: warning; defaults. An item that isn't a non-empty string: warning naming its position;
     that item is skipped.
   - A config that doesn't parse already warns at load (`plugin-config`), and `summary` then sees no config, so the
     defaults show. Accepted (spec review, 2026-11-24), even though such a config may have meant
     `enabled: False`; the load warning says what happened.
4. **Running a panel.** The first word is the plugin name, the rest its argument string, split as the REPL splits a
   line. The title is the command as written. Each failure is one line in the panel's `error`, and the other panels
   still run:
   - not a plugin (including REPL commands such as `query`): `unknown plugin: <name>`;
   - `summary` itself: `summary can't be a panel`;
   - bad args (`parse_plugin_args` raises), or a missing required arg: its message, e.g. `Unknown flag: --nope`;
   - the plugin raises `ValueError`: its message; any other exception: `error: <Type>: <message>`, as `run_plugin`
     prints it;
   - the plugin returns a `PanelsResult`: `<name> returns panels; it can't be a panel`.
5. **Empty panels.** A panel has no data when its result is a `TableResult` with no rows, a `TextResult` with blank
   text, or a `PlotResult` with no lines. A default panel with no data is left out, warnings and all (decision 20).
   A configured panel with no data shows `no data`, dim. An error is never "no data": a failing default panel shows.
6. **A table's warnings in a panel** are one dim yellow line under the table, `1 warning: run '<command>' to see it`
   (or `N warnings: ...`). Accepted in spec review: `mix` warns per unmatched movement, and printing every line
   would make the panel taller than its table.
7. **Layout.** Each panel is a `rich.panel.Panel` with its title on the border, as wide as its content. Panels go
   left to right in config order, each row holding as many panels as fit at their own widths, wrapping to a new row
   when the next doesn't fit. Tables drop the `N row(s)` footer the REPL prints under them. Plots are allowed; none is a default.
8. **Startup.** After the load lines, the REPL runs `summary` (unless `startup_enabled` is false) and prints it on
   stdout, as any result. A `summary` replaced by a user plugin of the same name runs instead; `startup_enabled`
   still reads the config for `summary`. `reload`, and the reload after `add`, don't reprint it (decision 6).
9. **The `summary` command** is an ordinary plugin call: `summary` at the prompt, `ox <file> summary` from the shell
   (exit 0 even when a panel shows an error: the command ran). It takes no arguments. It is listed by `plugins` and
   completed like any plugin.
10. **Dates for tests.** `summary` takes `today=` as the date-relative builtins do (not a flag) and passes it to each
    panel's plugin whose function has a `today` parameter. The others (`weighin`, most user plugins) run without it.
11. **Records, never prescribes.** The summary adds titles, `no data` and error lines, and no wording of its own
    about what to train.

### Acceptance criteria
1. **Startup:** `ox examples/advanced.ox` at the prompt prints the load lines, then panels titled `srpe -o load`,
   `progress -n 3`, `movements -n 8`, `weighin -o stats` (no `mix`: the log configures no categories), then the
   `Type 'help'` line. The panels are on stdout and no warning is printed.
2. **Defaults without data:** a log with sessions but no sRPE, weigh-ins or `mix` config shows only the
   `progress -n 3` and `movements -n 8` panels, and no warning.
3. **Configured panels:** `{'panels': ['movements -n 2', 'progress -n 1']}` renders exactly those two, in that
   order, titled by their commands.
4. **Disabled:** `{'enabled': False}` prints no panels at startup; `summary` at the prompt then prints the defaults,
   and `ox <file> summary` prints them on stdout with exit 0.
5. **No panels:** `{'panels': []}` prints nothing at startup; `summary` prints `No panels.` on stderr.
6. **Bad config:** `{'enabeld': False}` gives one warning naming `enabeld`, and the defaults render;
   `{'enabled': 'no'}` warns and the summary prints; `"['srpe']"` (not a dict) warns and the defaults render;
   `{'panels': ['mix', 3]}` warns about item 2 and renders the `mix` panel.
7. **Failing panels:** panels `bogus`, `query SELECT 1`, `summary`, `movements --nope`, `movements --sort bogus`
   and a user plugin that raises `RuntimeError("boom")` show, in order, `unknown plugin: bogus`,
   `unknown plugin: query`, `summary can't be a panel`, `Unknown flag: --nope`, `movements`' `ValueError` message and
   `error: RuntimeError: boom`. A `progress -n 1` panel among them renders its table, and the prompt appears.
8. **Empty configured panel:** a configured `weighin -o stats` panel on a log with no weigh-ins shows `no data`.
9. **Table warnings:** a configured `mix` panel whose config leaves two movements unmatched shows its table and
   `2 warnings: run 'mix' to see them`.
10. **Layout:** rendered at width 200, the panels of criterion 3 sit side by side; at width 40 they stack, one per
    row. No panel shows a `row(s)` footer.
11. **`today`:** `summary(ctx, today=date(2025, 3, 1))` on `advanced.ox` gives, for each default panel, the result
    its plugin gives when run with the same `today` (and `weighin -o stats` as it gives without one).
12. **No reprint:** `reload` and a successful `add` print the load lines and no panels.
13. **No regressions:** existing commands and plugin output are unchanged; the full test suite and ruff pass.

## Plan

### Build steps
All steps on Opus, in one session or split after step 3. Each step: `uv run pytest` and
`uv run ruff check src/ tests/` green before its commit.

1. **`cli: split render_result into result_renderable and printing`** (Opus). Refactor, no behavior change.
   - `src/ox/cli.py`: `result_renderable(result, footer=True) -> RenderableType | None` builds the `rich` table
     (with the `N row(s)` footer when `footer`), the text, or the plot lines (`Group` of `Text`); `render_result`
     prints table warnings on `err_console`, `No results.` for an empty table, and otherwise prints the renderable.
   - Tests: existing `tests/test_cli.py` and `tests/test_cli_oneshot.py` pass unchanged.
2. **`repl-summary: add PanelsResult and lay it out in the CLI`** (Opus).
   - `src/ox/plugins.py`: `Panel`, `PanelsResult` (Spec D1) and `has_data(result) -> bool` (Spec D5); module
     docstring names the fourth type.
   - `src/ox/cli.py`: `render_result` handles `PanelsResult`: its warnings on `err_console` (yellow), `No panels.`
     on stderr when empty, else rows of `rich.panel.Panel(..., title=..., expand=False)`
     packed to the terminal width (see Notes from the build). Panel body: the
     error in red; `no data` dim; else `result_renderable(result, footer=False)` plus, for a table with warnings,
     the dim yellow count line (Spec D6).
   - Tests (new `tests/test_panels.py`, rendering a `PanelsResult` built by hand through a `Console` with a fixed
     width): AC 10 (width 200 side by side, width 40 stacked, no `row(s)`), the `no data` body of AC 8, the
     warning line of AC 9 (`1 warning ... it`, `2 warnings ... them`), an error body, AC 5's `No panels.`.
3. **`repl-summary: add the summary builtin`** (Opus).
   - `src/ox/builtins/summary.py` (new): `DEFAULT_PANELS`; `_read_config(config) -> (enabled, panels, is_default,
     warnings)` (Spec D2–D3); `_run_panel(ctx, command, today) -> Panel` (Spec D4: `shlex`-style split as the REPL
     does, `PLUGINS` lookup, the required-arg check and `parse_plugin_args` as in `ox.cli.run_plugin`, `today`
     passed only when `inspect.signature(fn)` has it, Spec D10); `summary_report(ctx, today=None)` drops default
     panels without data (Spec D5); `startup_enabled(log)`; `register()` with no params.
   - `src/ox/plugins.py`: `summary` in `_load_builtins`.
   - Tests (new `tests/test_summary.py`, calling the plugin function on logs in `tmp_path`, `load_plugins(log)`
     first): AC 2, 3, 6, 7 (user plugin `boom.py` written in the fixture, as in `tests/test_cli_oneshot.py`), the
     data half of AC 8 and AC 9 (a `mix` config leaving two movements unmatched; see `tests/test_mix.py` fixtures),
     AC 11 against `examples/advanced.ox` with `today=date(2025, 3, 1)`, and `summary` listed by `plugins`.
4. **`repl-summary: print the summary when the REPL starts`** (Opus).
   - `src/ox/cli.py`: after `print_load_summary` at startup, `print_startup_summary(state)` (runs `summary` when
     `startup_enabled(log)`), before the `Type 'help'` line; `reload` and `add`'s reload unchanged (Spec D8); `show_help`
     lists `summary`.
   - Tests (new `tests/test_summary_cli.py`, through `tests/repl_driver.py`): AC 1 (panel titles in order, no
     `mix`, panels before `Type 'help'`; stdout via `run(...).stdout` if click separates it, else order in the
     output), AC 4 (startup quiet; `summary` at the prompt; `ox <file> summary` on stdout, exit 0), AC 5 startup
     half, AC 7's "the prompt appears", AC 12 (`reload` and an `add` print no panel titles).
5. **`repl-summary: document the summary, close out`** (Opus).
   - `SPEC.md` "Plugins" (`PanelsResult`) and "CLI" (the REPL opens on the summary).
   - `docs/plugins.md`: a `summary` section (config, defaults, empty and failing panels); `PanelsResult` under
     "Writing a Plugin"; `summary` in "Configuring a Plugin" examples. `docs/cli-reference.md`: startup summary
     under "Usage", a `summary` command section.
   - `CHANGELOG.md` Unreleased; `docs/work/TODO.md` #26 (BJJ skills panel, trigger: a `skill:` plugin); TODO #22
     closed or kept after looking at the real `progress` panel; `STATUS.md` (Done, clear In progress, Next:
     `project-checkpoint`); `CLAUDE.md` conventions ("returns `TableResult`, `TextResult`, `PlotResult` or
     `PanelsResult`").
   - `tests/test_mix.py`: drop `'@plugin "summary"'` from the hypothetical list once the docs show it.
   - Look at the startup output on `examples/advanced.ox` and the author's log at 80 and 160 columns before
     committing.

### Acceptance criteria → tests
| AC | Test | Step |
|---|---|---|
| 1 startup | `test_summary_cli.py` | 4 |
| 2 defaults without data | `test_summary.py` | 3 |
| 3 configured panels | `test_summary.py` | 3 |
| 4 disabled | `test_summary_cli.py` | 4 |
| 5 no panels | `test_panels.py`, `test_summary_cli.py` | 2, 4 |
| 6 bad config | `test_summary.py` | 3 |
| 7 failing panels | `test_summary.py`, `test_summary_cli.py` | 3, 4 |
| 8 empty configured panel | `test_summary.py`, `test_panels.py` | 3, 2 |
| 9 table warnings | `test_summary.py`, `test_panels.py` | 3, 2 |
| 10 layout | `test_panels.py` | 2 |
| 11 `today` | `test_summary.py` | 3 |
| 12 no reprint | `test_summary_cli.py` | 4 |
| 13 no regressions | full suite and ruff at every step | all |

### Notes from the build
- **Startup skips an empty summary** (step 4). `run_command(state, "summary", "")` would print `No panels.` at
  startup on a log where every default panel is empty, such as a new log, which decision 20 meant to avoid.
  `print_startup_summary` calls the builtin directly and prints only when it has panels or warnings. A user plugin
  named `summary` still runs through `run_command`.
- **Panels are packed into rows, not laid out by `rich.columns.Columns`** (step 5, amends Spec D7's mechanism).
  `Columns` aligns its items in a grid, so the widest panel sets every column's width: on the author's log at 160
  columns, `movements -n 8` (95 wide) and `weighin -o stats` (91) kept all five panels stacked. `_PanelRows` in
  `ox.cli` measures each panel and starts a new row when the next one doesn't fit; at 160 columns the author's log
  shows two, two and one.
