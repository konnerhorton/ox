# TODO

Items to fix, research or decide. Refer to them as "TODO #n"; numbers are never reused or
renumbered. When an item is resolved, move any decision into `SPEC.md` or the feature's
living doc and delete it here.

- [ ] **#6 Map `format:` values to a more descriptive data structure.** A short `format:` value (e.g.
  `"pavel-sprints"`) can't hold a full protocol on its own. Pavel sprints are 6 × (8s work / 22s rest)
  per set with 2 min between sets, and a `set-rest` argument on `intervals` was rejected as verbose and
  confusing. Instead, a format name could refer to a definition written once elsewhere, in the same way
  as the existing ideas: `@template` blocks (`STATUS.md` Open: the grammar parses them, nothing
  processes them, and `format:` has no link to them) and `docs/drafts/future.md` "Protocol metadata"
  ("defined once for the named session"). Until then, `formats` recognizes a named protocol by name and
  describes it in text.

- [ ] **#8 Publish the VSCode extension to Open VSX** (for VSCodium/Cursor users). It is on the VS Code
  Marketplace as `konnerhorton.ox-training-log`. Sign in to https://open-vsx.org with GitHub, sign
  the publisher agreement, create an access token, then from `editors/vscode` (system Node is 18;
  `ovsx` needs ≥20):
  ```bash
  npx -p node@22 -p ovsx -c "ovsx create-namespace konnerhorton -p <token>"   # first time only
  npx -p node@22 -p ovsx -c "ovsx publish ox-training-log-<version>.vsix -p <token>"
  ```
  Then add Open VSX back to the install section of `docs/editor-support.md`.

- [ ] **#11 Syntax highlighting for nano.** Ship `editors/nano/ox.nanorc` with install steps in
  `docs/editor-support.md`. It's regex-based, so it approximates the tree-sitter grammar the way the
  TextMate grammar and the micro plugin's `syntax/ox.yaml` do, and it's another copy to keep in step
  with `grammar.js`.

- [ ] **#12 Snippets in the VSCode extension.** Already on the SPEC roadmap ("Snippets for common
  entry patterns"). Add `contributes.snippets` with session block, single-line entry, weigh-in,
  note, `@movement`, `@template`, `@include` and stored query, using `$CURRENT_YEAR-$CURRENT_MONTH-$CURRENT_DATE`
  for dates. Ships as a version bump of the extension. Do this after LSP completions for session templates
  (SPEC roadmap), so the snippets cover what completions don't.

- [ ] **#13 Install the micro plugin through ox.** A wheel can't run code at install time, so ship
  `editors/micro` as package data plus a command that copies it to `$MICRO_CONFIG_HOME/plug/ox/`
  (default `~/.config/micro/plug/ox/`). Open CLI choice for `SPEC.md`: `ox --install-micro`, a
  separate `ox-editor install micro` script, or turning `ox` into a command group. Decide whether the
  plugin's version then follows ox's.

- [ ] **#14 Lint on save in the micro plugin.** Run `ox` lint from an `onSave` callback and show
  diagnostics with `buffer.NewMessage`, the way micro's built-in `linter` plugin works.

- [ ] **#15 List the micro plugin in micro's plugin channel** so `micro -plugin install ox` works.
  Needs a download URL per release and `Versions` in `editors/micro/repo.json`.

- [ ] **#16 Require a plugin's name to match its file name.** With one plugin per file, `@plugin "x.py"` would
  then register `x`, so `lint` could check configured names against user plugins without running them, and catch
  a file configured on its line and again by name. Not breaking to add. Trigger: a user plugin configured by a
  name that doesn't exist goes unnoticed in the editor.

- [ ] **#17 A declared config schema for plugins.** A plugin could declare the keys and types its config takes,
  so `lint` checks them instead of each plugin validating its own. Trigger: several plugins read configs
  (`summary`, `mix`, ...) and repeat the same validation.

- [ ] **#18 Bar-chart x-labels change between runs.** `ox.plot.bar` renders different x-tick labels for the same
  data depending on `PYTHONHASHSEED` (seen on `srpe -o plot` with `advanced.ox`): plotext's label decimation goes
  through a set. Fix by choosing the labels in `ox.plot` and passing them with `xticks`. Trigger: a test or a
  snapshot compares rendered bar lines.

- [ ] **#19 Week start as a setting.** Weekly bins and weeks (`srpe`'s `weekly` bin, `monotony`, `strain`,
  `-o load`) run Sunday–Saturday, fixed in `srpe-load`. A user whose week starts on Monday (ISO) can't change it.
  It would be a config key, through `@plugin`, for each plugin that bins by week, or one setting they share.
  The shared SQL bins (`ox.sql_utils.TIME_BINS`, used by `volume` and `e1rm`) disagree with each other: `weekly`
  starts on Sunday (`%w`), `weekly-num` numbers Monday-based weeks (`%W`), while `srpe`'s `weekly-num` is
  Sunday-based (`%U`). Make them agree when the setting lands.
  Trigger: a second user, or a second plugin that bins by week. The second is met since `tui-panels`: `movements -o
  overdue` looks for training in consecutive Sunday–Saturday weeks (`ox.sql_utils.week_start`, which `srpe` shares).

- [ ] **#20 An `X` rating for planned sessions' sRPE.** A planned session (`completed: false`) can only carry an
  `srpe:` line with a numeric rating, which reads as a guess at effort. Writing `srpe: X PT1H` would plan the
  duration and leave the rating to fill in once the session is done. Needs the grammar, the parser (rating
  `None`), lint, the LSP, both editor grammars and `add`. `srpe` ignores planned sessions and warns about the
  `srpe:` lines on them. Trigger: planning sessions in the log becomes a regular habit.

- [ ] **#21 Warnings on plots.** `PlotResult` carries no warnings, so `srpe -o plot` leaves planned sessions out
  without saying so, where every `srpe` table warns. Add `warnings` to `PlotResult` and print them above the
  plot, as for tables. Trigger: a second plot that has something to warn about.

- [ ] **#22 `progress` layout.** The `change` cell runs up to about 50 characters, so at a third of a terminal
  (70 columns) `rich` wraps it mid-value and cuts a long session name short (`lower-barbell-ad-…`). Options left
  open: separate `before` and `after` columns, the date inside the session cell, and a column with the previous
  session's date. In the summary, the `progress -n 3` panel is 74 columns wide on the author's log and nothing
  wraps. Trigger: use testing of `progress`.

- [ ] **#24 `add` from flags or stdin.** The one-shot `add` prompts on the terminal and fails without one.
  Trigger: a script needs to write a session.

- [ ] **#25 Machine-readable output** (CSV, `--json`) from a one-shot command, instead of `rich` tables.
  Trigger: a script needs to parse a result.

- [ ] **#26 A BJJ skills panel.** The summary's intent wanted the latest `skill:` entries with their notes, which
  say more about skill work than a load number. No plugin lists them yet, and `summary` only arranges plugins that
  exist. Note the `training` view drops movement entries with no sets, so the plugin must read `movements`.
  Trigger: a plugin that lists `skill:` entries.

- [ ] **#27 Per-editor line forms for the TUI's `e`.** It passes `+<line>` only, which vi, nano, micro, emacs and
  kak take; VS Code (`-g file:line`) and others open the file at the top. A table of forms keyed on the editor's
  name would fix it. Trigger: someone uses an editor that doesn't take `+N`.

- [ ] **#28 The TUI watching an include that's missing.** It polls only the files it read, so creating a missing
  include shows up only after the log itself changes or `e` reloads. Watching the missing paths too would fix it.
  Trigger: it trips someone up.

- [ ] **#29 What the summary's `'enabled': False` means once the REPL is gone.** It says only whether the REPL
  prints the summary at startup; the TUI ignores it and always shows the panels. Trigger: `retire-repl`.

- [ ] **#30 `quick-add`: log one line from the shell, and see the latest sessions.** From the author's use of jrnl and
  topydo (2026-12-23): `ox add "squat: 135lb 5x5"` appends a single-line entry dated today, `ox add yesterday "..."`
  another day, and `ox last 5` shows the most recent sessions. `ox add` alone keeps its prompts. To settle: which date
  words it takes, how it tells a date from a line, and whether it previews before writing. `add.py` already checks a
  line with the parser before writing. Overlaps #24 (`add` from flags). Trigger: after `tui-panels` and #31.

- [ ] **#31 Give loading a log its own module.** Loading lives in `cli.py` (`load_log`, `parse_file`, two private
  functions returning 8-tuples) and fills the globals `PLUGINS`, `USER_PLUGINS` and `LOAD_WARNINGS`. Wanted: a path in;
  a complete loaded log with every problem out, or an error and nothing changed. Checked 2026-12-23:
  - A load that fails after the plugins load (two stored queries with one name) leaves the registry changed. A user
    plugin is lost only if the same edit removed its `@plugin` line. The TUI works around it by putting the registry
    back (`restore_plugins` in `tui.py`), which this can drop.
  - An error in an included file is reported with its line but no file name (`Diagnostic` has no file field).
  - Importing `ox.tui` imports `prompt_toolkit`, through `ox.cli`.
  - `docs/api-reference.md` publishes `from ox.cli import parse_file`, so that import must keep working or be changed
    on purpose. Most test files import from `ox.cli` too.

  Trigger: after `tui-panels`, before `retire-repl`.

- [ ] **#32 `/` to filter the TUI's sessions list** by session or movement name. The author's list is over 1,200 lines
  long. Trigger: `tui-panels` is done and finding an old session is still slow.

- [ ] **#33 Gaps in `srpe -o plot`.** It draws a bar only for a week that has sRPE, side by side with the next, so a
  break doesn't show: 6 months of the author's log is 19 bars for about 26 weeks. Every week in the window should have
  its place, and a week with no sessions should look different from one whose sessions have no `srpe:`. Trigger:
  `tui-panels` is done.

- [ ] **#34 `pint` slows every command's start.** Importing `ox.cli` takes about 0.6 s, and `pint` is some 0.35 s of
  it: about 0.2 s to import, and 0.15 s to build the `UnitRegistry` in `ox.units` (measured 2026-12-23). Options: build
  the registry on first use, define only the units ox needs, or try `pint`'s on-disk cache (`cache_folder`). Any command
  that loads a log with weights needs the registry, so building it later only helps those that don't. Trigger: one-shot
  commands feel slow, or `quick-add` (#30) makes them frequent.

- [ ] **#35 `volume` counts planned sessions.** With 100 lb x 1 done and 200 lb x 1 planned (`completed: false`),
  `volume -m squat` reports 300 lb over 2 reps (checked 2026-12-24). `wendler531` writes planned sessions, so adding a
  cycle to the log inflates its volume. `e1rm`, `srpe`, `mix`, `movements` and `progress` leave them out, each with its
  own check; `volume` has none. Fix `volume`, and consider one place for the rule, so that a new plugin gets it without
  asking. `STATUS.md` "Open" is out of date here: it says only `srpe` treats planned sessions specially. Trigger: none
  needed, it's a bug.

- [ ] **#36 `volume` is wrong for weights not in kg or lb.** 1000 g x 1 shows as 1000 lb, where `e1rm` shows 2.2 lb
  (checked 2026-12-24). The grammar takes `g`, `oz`, `stone`, `t`, `grain`, `ct` and more, but `weight_sql_expr` in
  `ox.sql_utils` converts only `kilogram` and `pound` (`_DB_UNITS`) and passes other numbers through unchanged. User
  plugins that call it are wrong the same way. Cover every unit the grammar takes, and fail on one it doesn't know.
  Trigger: none needed, it's a bug, though the author's log may only use kg and lb.
