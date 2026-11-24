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
    'sessions -n 5',
    'movements -m squat,bench-press,deadlift --sort last',
    'srpe -o acwr -n 1',
  ],
}"
```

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
- **One panel can't break startup.** A panel that fails or has no data shows as an empty panel, and the REPL starts.
- Fast enough to go unnoticed: the panels query the in-memory DB that is already built.

### Panels
The panels and the plugins behind them are decisions 8–12 (intent review, 2026-11-18). Each panel is a plugin worth
running by hand at the prompt, not one that exists only for the summary.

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
- New cross-cutting decision for `SPEC.md`: plugins are configured from the log with `@plugin "<name>" "<config>"`,
  and the config string is the plugin's own to parse. Later plugins configure the same way.
- `STATUS.md` "Done": the CLI bullet gains the summary; builtins gain `summary`, `movements`, `sessions`.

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
   doesn't need to.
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
    than a load number.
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

### Open questions (🟡 Proposed)
1. 🟡 **Default panels** (no directive, or no `panels` key). To settle by iterating on real output, starting from the
   panels of decisions 8–12, with default panels that have no data left out.
2. 🟡 **A plugin that raises at runtime.** Lint can't see it. Proposed: a dim `error: <ExceptionType>` in the panel,
   not a plain empty panel, so a bug in a user plugin isn't silent.
3. 🟡 **The same name configured twice.** Proposed: the first directive wins, lint flags the rest.
4. 🟡 **Multi-line config strings in the grammar.** `quoted_string` is single-line; the config gets its own token
   that allows newlines. An unclosed quote then swallows the rest of the file as one parse error at the directive.
   VSCode's TextMate grammar and micro's `syntax/ox.yaml` each need a multi-line region for it.

## Spec

> **Stale.** Written for the earlier `ox.toml` intent. It is replaced by intent decisions 1–2 (config through
> `@plugin`) and 8–13 (panels, prerequisite units), and gets rewritten once those units are done.

### Changes
- **`src/ox/config.py` (new):** finds and reads `ox.toml`, returns a typed config plus a list of
  warnings. Holds only the `summary` table for now; later units (#10) add their own tables.
- **`src/ox/summary.py` (new):** turns the summary config into one `rich` renderable: each panel
  runs its plugin and becomes a `rich.panel.Panel`, laid out with `rich.columns.Columns`.
- **`src/ox/builtins/movements.py`, `src/ox/builtins/sessions.py` (new):** the two new builtins.
- **`src/ox/builtins/srpe.py`:** gains `-n/--last`, keeping the N most recent rows of any table output.
- **`src/ox/cli.py`:** `render_result` splits into `result_renderable(result)` (returns a
  renderable) and printing, so the REPL and panels render results the same way. Startup prints the
  summary after the load messages; new `summary` REPL command; `reload` re-reads `ox.toml`.
- **`SPEC.md`:** "What works today" gains the summary, the two builtins and `ox.toml`; a new
  "Configuration" section records the config decisions (D1–D4) as cross-cutting.
- **`docs/cli-reference.md`, `docs/plugins.md`:** document `ox.toml`, `summary`, `movements`, `sessions`, `srpe -n`.

### Decisions
1. 🟡 **Config is `ox.toml` beside the root `.ox` file, and only there.** The file passed to `ox`
   decides; files pulled in by `@include` don't have their own. No user-level config yet: the only
   per-user preference so far is "summary off", and one line in each log's `ox.toml` covers it. A
   user-level file can be added later as a lower-priority layer without changing this one.
2. 🟡 **Shape.** Every key is optional.
   ```toml
   [summary]
   enabled = true            # false: no summary at startup; `summary` still works

   [[summary.panels]]
   plugin = "movements"
   args = "-m squat,bench-press,deadlift --sort last"
   title = "Main lifts"      # optional; default is the command, e.g. "movements -m squat,..."
   ```
   No top-level `tracked_movements`: tracked movements are written into a panel's `args`. A
   panel is then exactly a command you could type at the prompt, `PluginContext` stays
   `(db, log)`, and user plugins get no second way to read config. A shared list only pays off
   once several panels need the same movements, and with the e1rm panel deferred (D8) none do.
3. 🟡 **Defaults.** With no `ox.toml`, or no `panels` key, the summary shows:
   `sessions -n 5`, `movements --sort sessions -n 8`, `srpe -o acwr -n 1`, `weighin -o stats`.
   "Tracked movements default to the most-trained" falls out of the second panel. `panels = []`
   means no panels, the same as `enabled = false`.
4. 🟡 **Errors never stop startup, and each is reported once.**
   - Unreadable or invalid TOML: one warning line naming the file and the `tomllib` message; the
     summary is skipped (not defaulted, since the file may have meant to turn it off).
   - Unknown keys, or a key of the wrong type: one warning each; that key is ignored.
   - A panel naming an unknown plugin, with bad args, or whose plugin raises any exception: that
     panel shows a one-line message in red (`unknown plugin: foo`, the `ValueError` text, or
     `error: <ExceptionType>: <message>`). The other panels render.
5. 🟡 **Empty panels.** A `TableResult` with no rows shows `no data` dim in its panel. Exception:
   panels from the default set (D3) that have no data are left out, so a log with no weigh-ins or
   sRPE doesn't open with two empty boxes it never asked for. A panel the user configured always shows.
6. **Layout.** Panels go left to right in config order and wrap to the next row when the terminal
   is too narrow (`Columns` does this). Each panel is as wide as its content; tables drop the row
   count footer the REPL prints. Plot panels are allowed but none is in the defaults (a 60-column
   plot only fits alone).
7. 🟡 **`summary` command** reprints the summary from the current DB and config. `reload` re-reads
   `ox.toml` but does not reprint; type `summary` after it. Tab completion includes `summary`.
8. 🟡 **e1rm is not a panel in this unit.** `e1rm` takes one movement and lists every `^rm` day,
   so a "latest e1RM per tracked lift" panel needs a multi-movement latest mode. That is its own
   change to an existing plugin; it gets a TODO item, not scope here.
9. **`movements` builtin.** One row per movement name over completed sessions:
   `movement, sessions, sets, reps, last, days_ago`. `sessions` counts distinct sessions,
   `reps` sums set reps, `last` is the most recent date, `days_ago` is days from `--as-of` to `last`.
   - `-m/--movement`: comma-separated names; only those rows, in the order given. A named
     movement never trained still gets a row (`0, 0, 0`, blank `last`/`days_ago`), so tracking a
     lift shows its absence.
   - `-s/--sort`: `last` (most recent first, default), `sessions`, `reps` (both descending),
     `name`. Ties break by name. Ignored when `-m` is given. Any other value is a `ValueError`.
   - `-n/--limit`: keep the first N rows after sorting. Must be ≥ 1.
   - `--as-of`: ISO date, default today. Exists so `days_ago` is testable and so you can look back.
10. **`sessions` builtin.** One row per completed session, most recent first:
    `date, name, movements, sets, srpe_AU`. `name` is blank for ad hoc sessions; `srpe_AU` is
    rating × minutes as in `srpe` (blank without sRPE). `-n/--limit` keeps the N most recent.
    Same-date sessions keep log order. Planned sessions are excluded.
11. **`srpe -n/--last`:** applies to the `table`, `acwr`, `monotony` and `strain` outputs, keeping
    the last N rows (all are chronological). Ignored for `plot`. Must be ≥ 1. Default: all rows.
12. **Records, never prescribes.** The new columns are counts and dates. The ACWR panel shows
    `srpe`'s existing zone labels unchanged; this unit adds no new wording that tells you what to do.

### Acceptance criteria
1. **Startup summary:** `ox examples/advanced.ox` with no `ox.toml` prints the load lines, then the
   default panels with titles `sessions -n 5`, `movements --sort sessions -n 8`, `srpe -o acwr -n 1`,
   then the `Type 'help'` line.
2. **Default panels without data:** a log with no weigh-ins and no sRPE shows only the `sessions`
   and `movements` panels, and no warning.
3. **Configured panels:** an `ox.toml` with two panels renders exactly those two, in order, with
   their `title`s (or the command as title when `title` is absent).
4. **Disabled:** `enabled = false` prints no panels at startup; `summary` then prints them.
5. **Bad TOML:** a syntax error in `ox.toml` prints one warning naming the file, no panels, and
   the prompt still appears; `query` works.
6. **Unknown key / wrong type:** `[summary] enabeld = false` prints one warning naming `enabeld`
   and the defaults render; `enabled = "no"` warns and is ignored.
7. **Failing panel:** panels for an unknown plugin, for `movements --sort bogus`, and for a user
   plugin that raises `RuntimeError("boom")` each show their message in place; a valid panel
   alongside them renders normally.
8. **Empty configured panel:** a configured `weighin -o stats` panel on a log with no weigh-ins
   shows `no data`.
9. **Narrow terminal:** rendered at width 40, the default panels stack one per row instead of
   overflowing side by side.
10. **`movements` golden values:** on a fixture with squat on 2025-01-01 (3x5) and 2025-01-08
    (5x5, 1x3), and bench-press on 2025-01-03 (5x5): `movements --as-of 2025-01-10` returns
    `squat, 2, 9, 43, 2025-01-08, 2` then `bench-press, 1, 5, 25, 2025-01-03, 7`.
    `--sort reps -n 1` returns only squat; `-m deadlift,bench-press` returns deadlift
    (`0, 0, 0`, blank, blank) then bench-press. A planned session's movements are not counted.
11. **`sessions` golden values:** on a fixture with three completed sessions and one planned,
    `sessions -n 2` returns the two most recent completed ones, newest first; a session with
    `srpe: 7 PT45M` shows `srpe_AU` 315.0.
12. **`srpe -n`:** on `examples/advanced.ox`, `srpe -o acwr -n 1` equals the last row of
    `srpe -o acwr`; `srpe -n 0` is a `ValueError`.
13. **`reload` re-reads config:** editing `ox.toml` then `reload` then `summary` shows the new panels.
14. **No regressions:** existing REPL commands and plugin output are unchanged; full test suite and
    ruff pass.
