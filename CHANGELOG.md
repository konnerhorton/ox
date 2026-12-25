# Unreleased

- **One mistake no longer hides your log.** A mistyped date (`2025-02-30`), two stored queries or `@movement` blocks
  with one name, a missing plugin or an include that isn't text used to stop the log from loading, or print a
  traceback. Now everything else loads, and `ox lint` says what was left out. Only a log that can't be read at all
  fails to load.
- **Changed: an entry with an error is left out whole.** A mistake in a `@session` block could load a set as
  bodyweight, or give a movement another one's sets. Now the session is left out until you fix it, and every command
  says so: `1 error: parts of the log are left out. Run 'ox training.ox lint'.`
- **Fixed: a session with no `@end` no longer takes in the ones after it.** A block has to reach its `@end` before a
  blank line, another block or a line starting with a date. One that doesn't is left out by itself.
- **Changed: `ox lint` shows each issue's file and the lines left out,** as in
  `/home/me/logs/training.ox:12:32: Unknown unit ...: ... (line 12 left out)`, so an issue in an include can be found.
  Columns count from 1. It also lists problems with plugin files and their configs.
- **Changed: a missing include is an error,** at its `@include` line, and `ox lint` exits 1 for it.
- **Changed: when two plugin files register the same name, the first one wins.** The second used to.
- **Changed for scripts: `from ox.load import parse_file`,** in place of `ox.cli`. `log.diagnostics` is now
  `log.issues`. `ox.load.load_log` gives the log with its database and plugins.
- **The TUI reloads when a plugin file changes,** and when a missing include or plugin file appears.
- **Run `ox` from any folder without naming the log.** Put `log = "~/logs/training.ox"` in `~/.config/ox/config.toml`,
  and `ox`, `ox volume -m squat`, `ox add` and every other command use that log. `ox other.ox volume -m squat` still
  uses another one. See "Default log" in the CLI reference.
- **Open the log in your editor: `ox edit`.** It runs `$VISUAL` or `$EDITOR` at the end of the log, and works on a log
  that can't be read.
- **Changed: a log in the current folder without the `.ox` ending needs `./`,** as in `ox ./training.txt`. The first
  word is a log only if it ends in `.ox` or contains a slash. `ox` says so when it finds such a file.
- **Browse your log full-screen: `ox <file> tui`.** Small panels on the left say where your training stands: this
  week's load, movements you've let lapse, your training mix and your weight. Your sessions are listed below them,
  newest first. Select a panel (`1`–`9`) and its full result shows on the right with a plot or chart below. Select a
  session (`0`, then `j`/`k`) and each movement shows beside the last session with the same name, changes highlighted,
  with the notes below. `e` opens the session in `$VISUAL` or `$EDITOR` at its line, and the screen reloads when you
  save, or when the log changes in another window. The TUI only reads the log. The panels are the `summary` config's
  `'panels'`, where an item can now be a pair of commands, `['srpe -o load', 'srpe -o plot']`: the TUI shows both, the
  `summary` command the first. See "tui" in the CLI reference.
- **See what you've let lapse: `movements -o overdue`.** What you trained in two weeks in a row within the last 3 months
  and not in the last 2 weeks, longest since first. A configured group counts as one, so swapping a movement for a
  variation doesn't make it overdue.
- **See your training mix as a chart: `mix -o waffle`.** 100 coloured squares, one per 1% of your sRPE load, with a
  legend.
- **Look back from your newest session: `--latest`.** `--latest 3m` on `volume`, `e1rm`, `weighin`, `srpe`, `mix` and
  `progress` is the 3 months up to your newest session (or weigh-in), where `--since 3m` counts from today. After a
  break it still shows what you were last doing, and tables say how old that is. Your own plugins can take it with
  `LATEST_PARAM`; see "Helpers" in the plugin docs.
- **A plugin's result can carry a `brief`,** at most two short lines that stand for it in the TUI's small panels.
  Without one, the panel shows the result's first lines.
- **The REPL opens on a summary of your log.** After loading, `ox lift.ox` prints a few panels side by side:
  `srpe -o load`, `progress -n 3`, `movements -n 8`, `mix` and `weighin -o stats`, leaving out any with nothing to
  show. Pick your own panels, any plugin command as you'd type it, or turn it off at startup, from the log:
  `@plugin "summary" "{'panels': ['srpe -o load', 'movements -m squat,deadlift']}"`, or `'enabled': False`. Type
  `summary` to see it again. A panel that fails shows its error in its place and the REPL still starts. See
  "summary" in the plugin docs.
- **Plugins can return panels** (`PanelsResult`): several titled results, laid out side by side.
- **Run one command from the shell: `ox <file> <command> [args...]`.** Any command from the `ox>` prompt except
  `reload`, `help` and `exit` runs once, prints its output and exits: `ox lift.ox volume -m squat --since 8w`,
  `ox lift.ox query "SELECT ..."`, `ox lift.ox add`. The result goes to stdout and errors, warnings and
  `No results.` go to stderr, with no load banner. The exit code is 0 when the command ran, 1 when it failed (an
  SQL error, a plugin error, `lint` finding an error) and 2 when the command line was wrong. `ox lift.ox` alone
  still opens the REPL.
- **Fixed: a plugin error no longer ends the REPL.** It prints `error: <the error>` and the prompt comes back.
- **`<plugin> --help`** prints a plugin's usage line.
- **Changed: errors and warnings print on stderr,** in the REPL too, where they look the same.

- **See what changed since last time: `progress`.** Your 5 most recent named sessions, each against the previous
  completed session with the same name: the movements whose sets changed, before and after in the log's notation
  (`pullup  60lb 3x5 → BW 3x10`), the movements added or dropped, and a changed sRPE. A session with nothing
  changed shows `no changes`. `--session upper-day` lists one name's whole history; `-n`, `-s/--since` and
  `--until` choose which sessions to show. Notes and note-only lines aren't compared. In the REPL, Tab after
  `--session` completes your session names. See "progress" in the plugin docs.
- **See where this week's training load stands: `srpe -o load`.** Five rows: the last 7 days, this week so far,
  this week projected to a full week, the average of your last 8 full weeks, and your median week. The projection
  scales the week so far by how much of a week your log usually has done by the same weekday, and stays blank
  early in the week when that is under a quarter. `--until 2026-10-15` shows the table as it stood that day;
  `--since` sets which weeks the projection, the average and the median come from. See "srpe" in the plugin docs.
- **Changed: `srpe`'s weeks now run Sunday to Saturday.** A weekly row's date moves back a day, to the week's
  Sunday; `-b weekly-num` numbers Sunday-based weeks, and `monotony` and `strain` use the same weeks. This matches
  `volume` and `e1rm`'s weekly bins.
- **Changed: `srpe` no longer counts planned sessions** (`completed: false`). Every `srpe` table warns when the log
  has `srpe:` lines on planned sessions, and names their dates.
- **See your training mix: `mix`.** One row per category with the days, sessions and sRPE load (AU) that went to
  it over the last 8 weeks, plus each category's share of the load. Name your categories by tag,
  `@plugin "mix" "{'categories': ['strength', 'skill', 'conditioning']}"`, or as lists of movements, names or
  patterns, `{'categories': {'strength': ['tag:strength', 'tag:power'], 'bjj': ['bjj-*']}}`. A session that mixes
  categories splits its load by its movements, so the shares add up to 100%. `-s/--since` and `--until` change the
  window: `mix --since 4w`. Single-line entries and note-only sessions count toward days and sessions. See "mix"
  in the plugin docs.
- **See what you've stopped training: `movements`.** One row per movement with its training days over the last 4
  weeks and 6 months, the last date you trained it, the days since, and its usual gap between training days. Rows
  sort so that what you trained often before and rarely lately comes first. `-m` picks movements by name, pattern
  (`swim*`) or tag (`tag:skill`); `--short` and `--long` change the windows; `--sort` and `-n` order and trim the
  rows. Configure it from your log with a `watch` list of the movements to show and `groups` to report together:
  `@plugin "movements" "{'watch': ['tag:skill'], 'groups': {'grip': ['tag:grip']}}"`, then `movements --by
  group`. Sessions with only a note count, and so do single-line entries. See "movements" in the plugin docs.
- **Plugin tables can carry warnings.** Return `TableResult(columns, rows, warnings=(...))` and each warning
  prints in yellow above the table, even when it has no rows.
- **Limit a report to a time window.** `volume`, `e1rm`, `srpe` and `weighin` take `-s/--since` and `--until`:
  a count and unit counted back from today (`30d`, `8w`, `6m`, `1y`) or a date (`2026-01-01`). Both ends are
  inclusive, and either works alone: `volume -m squat -s 8w`, `e1rm -m squat --since 2025-01-01 --until
  2025-12-31`. Rolling values (`srpe -o acwr`, `weighin`'s rolling average) still count the days before the
  window starts, so they don't change at its edge. Your own plugins can take the same flags with
  `SINCE_PARAM`, `UNTIL_PARAM` and `time_window` from `ox.sql_utils`; see "Helpers" in the plugin docs.
- **Fixed: the plugin docs gave `weighin -w`'s default as 7.** It is 0, which draws no rolling average.
- **Configure a plugin from your log.** Put a config after a plugin's name, `@plugin "volume" "{'x': 1}"`, or
  after the path that loads its file, `@plugin "plugins/my_plugin.py" "{'unit': 'kg'}"`. The config is
  a Python literal in double quotes; it may span lines, and strings inside it use single quotes. A plugin reads
  it with `ctx.log.plugin_config(name)`. `lint` and the editor flag a config that doesn't parse, a name with
  no config, and a name configured twice; the REPL warns about these at startup and still starts. VS Code and
  micro highlight a config as a string across lines. See "Configuring a Plugin" in the plugin docs.
- **One plugin per file.** A plugin file's `register()` may now return its descriptor dict directly. A file
  whose `register()` returns more than one plugin no longer loads; the REPL says which file.
- **Fixed: `@plugin` paths in an included file** now resolve against that file, as the docs said, instead of
  against the log you opened.
- **Plugin helpers are public and documented.** Import `weight_sql_expr` (convert weights to a unit
  you choose) and `time_bin_expr` (group dates by day, week or month) from `ox.sql_utils`; "Helpers"
  in the plugin docs shows how, with an example plugin. They were `_weight_sql_expr` and
  `_time_bin_expr`, and those names are gone.
- **A vocabulary for `format:`, and a `formats` command to check it.** Write a session's timing as
  one quoted value: `"emom"`, `"emom PT2M"`, `"alt-emom PT30S"`, `"intervals PT4M:PT3M"` (work:rest),
  `"superset 2-3-2"`, or a named protocol (`"pavel-sprints"`, `"ladder"`, `"circuit"`). `formats`
  lists every value in your log with what it means; `formats -o problems` shows only the ones that
  don't fit (not quoted, an unknown name, wrong arguments, or superset groups that don't add up to
  the session's movements), and `formats -o vocabulary` prints the rules. Other values still load
  unchanged.
- **Square brackets show up in tables.** A note like `"[pr] felt strong"` in a `query` result, or any
  plugin table cell with `[...]` in it, lost the bracketed text.
- **Syntax highlighting in micro.** A plugin for the micro editor lives in `editors/micro`. Copy it to
  `~/.config/micro/plug/ox` and `.ox` files open highlighted in your current colorscheme. See
  "micro Plugin" in the editor support docs.
- **`add` logs a session from the REPL.** Type `add` at the `ox>` prompt and answer one prompt per
  field: date (today by default), name, format, one line per movement, sRPE and note. Give a
  session name you've used before and its last format and movements come back prefilled, ready to
  edit; on a new movement line, `sq<Tab>` fills in `squat: 185lb 5x5` from the last time you did
  it. Each line is checked as you type it, and you see the session before it's written. `add` only
  appends to the end of the file you opened, then reloads the log.
- **Tab completion knows where you are in the REPL.** After a plugin name, `-<Tab>` offers its
  flags (with `required` or the default beside each); after `-m`/`--movement` it offers movement
  names from your log, most recently trained first; after `query` it offers stored query names.
  Tab no longer offers command names in the middle of a line.
- **Multi-word plugin flags use hyphens.** A param named `start_date` is passed as `--start-date`,
  as the plugin docs already showed. The underscore spellings (`--start_date`, `--y_step`,
  `--x_scale`) no longer work; the error suggests the hyphenated flag.
- **Weight, distance and duration apply to every rep.** `pavel-sprints: 3x6 50yd` is 18 sprints of
  50yd (900yd), and `hang: BW 3x5 PT30S` is 15 hangs of 30s. Nothing in the format changes; the
  docs now say so, and `TrainingSet.total_distance` / `total_duration` and
  `Movement.total_distance()` / `total_duration()` compute the totals.
- **`TrainingSession` rejects sRPE fields that can't be written as an `srpe:` line.** Building one
  with a rating but no duration (or the reverse), or with a note but neither, now raises
  `ValueError` at construction instead of crashing later in `to_ox()`. Parsed logs are unaffected.
- **Lint no longer has hints for the pre-0.6 syntax.** `*`/`!` entry flags, positional session
  headers and `srpe: "5; PT45M"` are still rejected, but with the general diagnostic (`Syntax
  error`, the missing-`date:` hint, or the sRPE-line hint) instead of a migration message.

# v0.6.1

Ox is on PyPI. Install it with `uv tool install ox-train` (or `pip install ox-train`). The name `ox`
was taken, so only the distribution is renamed: the commands are still `ox` and `ox-lsp`, and the
import package is still `ox`. Nothing changes in the `.ox` format.

- **Prebuilt wheels** for Linux (x86_64, aarch64), macOS (Intel, Apple Silicon) and Windows
  (x86_64) on Python 3.12+. Other platforms build from the sdist, which needs a C compiler.
- **The grammar ships inside ox.** The tree-sitter parser is compiled into the wheel as
  `ox._grammar`, replacing the separate `tree-sitter-ox` package, so the grammar and the parser
  always match.
- **`scripts/migrate_ox.py` is gone.** Lint still names the pre-0.6 syntax, without the pointer to
  the script.

# v0.6.0

A data model release. Sessions gained a real header, sets gained duration and distance, and sRPE
became a first-class field instead of a movement named `srpe`. The syntax change is a clean break —
`scripts/migrate_ox.py` converts an existing log.

## Breaking changes

- **The `*` / `!` flags are gone.** A single-line entry is now `date T movement: details`. `T` marks
  a training entry, parallel to `W` for a weigh-in. It is a type marker, not a state flag.
- **Planning moved to the session block.** There is no single-line form for planned work; write
  `completed: false` on a session instead. Plans that never happen are simply never written.
- **The positional session header is gone.** `@session` is followed by `date:`, then any of `name:`,
  `completed:`, `format:`, `srpe:`, `note:`, and movement lines in any order.
- **`srpe: "5; PT45M"` is no longer a movement.** Write `srpe: 5 PT45M "optional note"`. Ratings must
  be whole numbers; the old regex accepted fractions. The old quoted form is now a syntax error, and
  `lint` (and the LSP) flags it with a pointer to the migration script. A malformed `srpe:` line
  records no sRPE.
- **A movement cannot be named `date`, `name`, `completed`, `format`, or `srpe`** inside a session
  block — those now start keyword lines.
- **`Entry.flag: str` is now `Entry.completed: bool`.** In SQL, `sessions.flag TEXT` became
  `completed INTEGER NOT NULL DEFAULT 1`.
- **Single-line entries no longer borrow their movement's name** as the session name. They are ad hoc,
  so `sessions.name` is NULL for them.

Convert an existing log with:

```bash
python scripts/migrate_ox.py training.ox --in-place
```

The script refuses to guess. Planned single-line entries, fractional sRPE ratings, and sRPE buried
mid-note stop it with a message naming the line.

## Sessions

- **Names are optional.** `@session` with only a `date:` records a few things done in the same window
  without inventing a name for them.
- **`completed:`** — `true` by default, `false` for planned work. `to_ox()` leaves true implicit.
- **`format:`** — a free-text stub naming a session's shape, e.g. `5/3/1 wave`. No `@template`
  linkage yet.

## Duration and distance as set fields

Reps, weight, duration, and distance are independent per-set fields, and a set may carry all four.
Previously the grammar parsed `duration` and `distance` but the parser discarded both, so every
`run: PT30M` line produced a movement with zero sets.

```
plank: BW PT45S 3x1           # 3 sets, 45-second hold each
weighted-plank: 45lb PT30S 3x1
run: 5km PT25M                # one set, 5km in 25 minutes
farmer-carry: 32kg 40m 4x1
plank: PT30S/PT25S/PT20S      # per-set durations
sprint: 100m/200m/400m        # per-set distances, or 100/200/400m
```

- A field given once applies to every set; given as a `/`-list it maps one value per set.
- Set count comes from the rep scheme. With none, it is the length of the longest `/`-list, or one.
- Durations are ISO 8601 and stored as `timedelta`; distances are `pint.Quantity` and keep the unit
  as written, so `3mi` stays in miles.
- New SQL columns: `sets.duration_seconds`, `sets.distance_magnitude`, `sets.distance_unit`.

## First-class sRPE

- `srpe: <rating> <duration> ["note"]` on a session, in any position within the block.
- Stored as `sessions.srpe_rating`, `srpe_duration_seconds`, `srpe_note`, and exposed in the
  `training` view — queryable without the plugin.
- The `srpe` plugin reads those columns in one query. `_SRPE_PATTERN`, `_parse_srpe`, and
  `_parse_iso_duration_minutes` are gone along with both note-scanning paths.

## Lint hints

`lint` and the LSP now name common mistakes instead of reporting a bare "Syntax error":

- curly quotes (`“` `”`) used in place of `"`
- the pre-0.6 syntax: `*` / `!` entry flags, positional session headers, and `srpe: "5; PT45M"`,
  each with a pointer to `scripts/migrate_ox.py`
- malformed `srpe:` lines (fractional ratings, missing durations, placeholders)
- `135lbs` / `24kgs` (use `lb` / `kg`) and non-ISO durations like `25min` (use `PT25M`)
- unclosed quotes, single-line entries missing `T`, and invalid `completed:` / `date:` values
- session blocks that don't start with `date:`, and blocks missing `@end`

Error recovery often wraps a whole session block in one error, so each broken line in it gets its
own diagnostic instead of the block reporting once at its first line.

`lint` also warns about lines that parse but would silently lose or invent data:

- a repeated `name:`, `completed:`, `format:`, or `srpe:` line in one session (only the first is used)
- an sRPE rating outside 1–10
- a `/`-list whose length disagrees with the set count, e.g. `PT30S/PT20S/PT10S 2x1`

Warnings are labelled as such in `lint` output and reach the LSP at warning severity. The parser
no longer prints "potentially incomplete entry" to stdout for the last case.

## Fixes

- **Quoted strings no longer span lines.** An unclosed quote used to run on to the next `"` in the
  file, silently absorbing every entry in between into one note. It is now an error on its own line.

## Editor support

- Movement completion no longer fires on a session's keyword lines. The old check assumed a one-line
  header and excluded by line arithmetic; it now excludes by keyword.
- Session fields are offered as completions inside a `@session` block.
- The VSCode grammar highlights `T`, the session fields, and the `srpe:` line.

## Plugins

- **`wendler531 -f/--file <path>`** appends the generated cycle to an `.ox` file (created if missing,
  never overwritten), separated from existing content by a blank line.

# v0.5.0

First release after v0.2.0. This is a large jump — the reports system has been replaced by a proper plugin architecture, parsing has grown in several directions, and the CLI, LSP, and docs have all been reworked. The notes below group changes by theme rather than by commit.

## Breaking changes

- **`@exercise` blocks are now `@movement` blocks.** The block type, the parsed dataclass (`MovementDefinition`), and the tree-sitter grammar all use the new name. Update any `.ox` logs that use the old directive.
- **The `run` REPL command has been removed.** Use `plugins` to list available plugins, and invoke a plugin directly by name (e.g. `volume -m squat`). Avoid naming a custom plugin the same as a built-in command (`query`, `tables`, `reload`, `lint`, `plugins`, `help`, `exit`, `quit`) — built-ins win the name lookup.
- **Reports have been replaced by plugins.** The previous `report` / `generate` CLI commands are gone. The `stats` and `history` plugins were removed; other analyses moved to the new plugin system.
- **Unit normalization.** `lbs` has been unified to `lb`. The grammar now accepts any pint-compatible mass unit (`g`, `oz`, `stone`, `grain`, `kg`, `lb`, …).
- **Time tokens are ISO 8601.** Durations are written `PT30M`, `PT1H30M15S`, etc.

## New plugins

Four built-in plugins ship with this release:

- **`e1rm`** — Estimated 1RM progression from sets tagged with `^rm`, with Brzycki and Epley formulas and table/plot output.
- **`weighin`** — Body-weight tracking with rolling average, trend, multi-scale breakdown, and plot.
- **`srpe`** — Session RPE training load, AU totals per time bin, and ACWR / monotony / strain output modes.
- **`wendler531`** — Generates a 4-week Wendler 5/3/1 cycle as planned sessions (`!` flag), with optional `^rm` tagging and configurable start date and unit.

The existing `volume` plugin remains.

## Plugin system

- Plugins are first-class. A plugin exports `register()` and its functions receive `PluginContext(db, log)`, returning `TableResult`, `TextResult`, or `PlotResult`.
- Load user plugins from your log with `@plugin "path/to/plugin.py"`. Paths resolve relative to the `.ox` file.
- User plugins loaded via `@plugin` override built-ins with the same name.
- On startup, the CLI prints the list of user plugins that were loaded.
- The REPL lists plugins via `plugins` and invokes them by name.

## Parser and language features

- **Movement definitions** — `@movement name … @end` blocks with `equipment`, `tags`, `note`, and `url` fields. Parsed into `MovementDefinition` and exposed on `TrainingLog.movement_definitions`.
- **Notes are first-class objects** — both single-line `note "…"` entries and in-session `note:` lines flow through `Note` / session notes and into the database.
- **Stored queries** — `2025-01-10 query "name" "SELECT …"` lines are parsed and surfaced via the `query` command by name.
- **Weigh-ins** — `date W weight [time] [scale]` lines parse into `WeighIn` dataclasses and populate a `weigh_ins` table.
- **Implied units in progressive weights** — `160/185/210lb` now parses correctly; each segment inherits the nearest following unit.
- **`BW` inside progressions** — `BW/24kg/32kg` and similar forms work without lint errors.
- **Parse diagnostics / linter** — parse errors are collected on load and surfaced via the `lint` command and through the LSP.
- **SQLite `REGEXP`** — available in `query` expressions.
- **Short flags** on plugin parameters (e.g. `-m`, `-b`).

## CLI

- `plugins` — new command to list available plugins.
- Plugins are invoked directly by name. Running a plugin with no args prints its usage.
- `reload` — re-parse the current log from disk without leaving the REPL. Reprints parse diagnostics and re-announces loaded user plugins.
- `tables -h` — show column details alongside the table/view list.
- `query name` — recall a stored query by name, or run inline SQL with `query SELECT …`.
- `--version` reads from `pyproject.toml` so there is a single source of truth.

## Plots

All built-in plots now route through a small `plot` facade over `plotext`, giving consistent axes, markers, and legends across `e1rm`, `weighin`, and `srpe`. The earlier hand-rolled ASCII plots are gone.

## Editor support

- **VSCode** — syntax highlighting updated to cover `@movement`, `@session`, `@template`, `@plugin`, `@include`, `note` entries, `query` entries, and the `equipment`/`tags`/`note`/`url` fields inside movement definitions. Comment folding is fixed.
- **LSP** — movement-name autocomplete is populated from `@movement` blocks in the parsed log; diagnostics surface parse errors and invalid `@include` paths; comment folding is supported.

## Documentation

- `docs/getting-started.md` covers movement definitions, session-level notes, stored queries, and `@plugin` loading.
- `docs/plugins.md` documents every built-in plugin, loading rules, the plugin API, and reserved names.
- `docs/api-reference.md` now lists every dataclass (including `MovementDefinition`), the full `TrainingLog` surface, and the plugin result types.
- `docs/cli-reference.md` reflects the current command set.
- `docs/editor-support.md` clarifies that VSCode is the only shipped extension; Neovim and Helix users can wire up the grammar and `ox-lsp` directly.

## Fixes

- `e1rm` only considers completed sessions.
- Progressive weights with `BW` no longer trigger lint errors.
- Weekly time bins default to Sunday dates.
- Single-line sessions now use the movement name as the session name.
