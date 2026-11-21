# movements: how often each movement and group is trained, short-term against long-term

## Intent

### Goal
A builtin plugin, `movements`, prints one row per movement (or per configured group) with how often it was trained
over a short and a long window, the last date it was trained, and the usual gap between the days it is trained.
The rows are sorted so that a movement or group trained often in the past and rarely lately comes first.
Groups and a watch list come from the log's config:

```
@plugin "movements" "{
  'watch': ['tag:skill', 'swim*', 'sprint*'],
  'groups': {
    'front-lever': ['front-lever*'],
    'grip': ['tag:grip', 'wrist-sledge*'],
  },
}"
```

```
ox> movements
ox> movements -m squat-pistol,pullup-ring --short 2w
ox> movements --by group
```

### Why
- It is the skill maintenance panel of `repl-summary` (decisions 10, 13, 15), and the next unit in that order. It
  is also worth running by hand: today, "when did I last train X, and is that unusual?" means writing SQL in `query`.
- Evidence from the author's log (2024-08 to 2026-11; 118 movements trained, 39 of them on 20 or more days):
  - Staleness alone doesn't say whether a gap is unusual. `oh-press-kb` (119 training days, median gap 3 days) and
    `tgu-kb` (115 days, median gap 3) were last trained 144 and 159 days ago. `deadlift`, last trained 26 days ago,
    has a median gap of 7. A gap means something only next to that movement's usual gap.
  - Per movement alone is noisy. Some qualities carried on under new movement names, and some movements run in
    families (`front-lever-ring-advanced-tuck` and `front-lever-ring-advanced-tuck-pulls`). That's why groups come
    from config (decision 15).
  - Some movements were dropped on purpose: three wrist-sledge movements and one band shoulder movement, trained on
    32 days each, were last trained 171 to 192 days ago. Unfiltered, they sit at the top of the list, so the watch
    list chooses which rows show by default.
  - On 271 dates there is more than one session (BJJ and a lift on the same day, for example), so the plugin counts
    training days, not sessions.
  - The 90 `bjj-skill` entries have no sets, and the `training` view drops them (`repl-summary` decision 17). This
    plugin counts them as trained.

### Constraints
- **The tooling assumes no tag or naming convention** (`repl-summary` decision 14). A group or watch-list entry is a
  movement name, a name pattern (`swim*`) or a tag (`tag:grip`). The author's conventions stay in the author's log.
- **Config through `@plugin`** (SPEC "Plugins"): `log.plugin_config("movements")`, a dict; no config means every
  movement, with no groups.
- **Windows use the shared spellings** (SPEC "Plugins", time windows): `--short` and `--long` take `8w`, `6m` and so on,
  parsed through `ox.sql_utils`, anchored to today.
- **It records and never prescribes** (SPEC non-goal "Not a workout planner or coach"). The output gives counts,
  dates and gaps; it has no "due" or "neglected" label and no target.
- **Every completed session counts, including single-line entries and entries with no sets.** Planned sessions
  (`completed: false`) don't count.
- **A movement param gets completion** (CLAUDE.md conventions): `-m/--movements`, a comma-separated list.
- **No new dependencies.** Name patterns use `fnmatch` from the standard library.

### Out of scope
- The summary itself and its panel layout (`repl-summary`).
- Training mix by category (`mix`), the `srpe` load output, and changes since the last session of the same name
  (`progress`).
- Load or volume measures (sets, reps, tonnage) per movement. This plugin is about frequency; `volume` covers load.
- An "as of" date to view the table as it stood in the past. Can come later as `--until`, if wanted.
- Checking the config against a declared schema (`plugin-config`, out of scope). The plugin checks its own config.

### SPEC sections touched
- "Plugins": none changed. It follows config through `@plugin` and the shared window spellings.
- "Non-Goals", "Not a workout planner or coach": stays within it (constraint above).
- Other files: `src/ox/builtins/movements.py` (new), `docs/plugins.md` (the builtin and its config),
  `CHANGELOG.md` Unreleased, `STATUS.md`.

### Open questions (🟡 Proposed)
1. 🟡 **Columns:** `movement` (or `group`), `days <short>`, `days <long>`, `last`, `since` (days since last),
   `usual gap` (days). The window columns are named after their windows (`days 4w`, `days 6m`).
2. 🟡 **Window defaults:** `--short 4w`, `--long 6m`. Plain flags, not `--since`, because the plugin compares two
   windows rather than filtering one.
3. 🟡 **Usual gap is the median gap, in days, between consecutive training days over the whole log,** not the long
   window. `oh-press-kb` was trained once in the last 6 months, so a long-window gap wouldn't exist, and the "often
   before" this plugin should show is in the older history. The median and not the mean, so one injury layoff
   doesn't stretch it. Blank when the movement was trained on fewer than 3 days.
4. 🟡 **Default sort: `since` ÷ `usual gap`, largest first**, so "often before, rarely lately" comes first. A gap of
   144 days on a 3-day habit ranks above 26 days on a 7-day habit. Rows with no usual gap go last. `--sort` also
   takes `last`, `name` and the window columns. The ratio decides the sort and isn't shown, because a column of
   ratios starts to read as a verdict.
5. 🟡 **Config keys:** `watch`, a list of entries; `groups`, a dict from a group name to a list of entries. An entry
   is `tag:<tag>`, a pattern with `*`, `?` or `[` (matched with `fnmatch` against movement names), or an exact
   movement name. With no `watch`, every movement trained in the long window or holding a usual gap is shown.
   `-m` replaces the watch list for one call.
6. 🟡 **Groups:** `--by group` gives one row per configured group. A group counts as trained on a day when any
   movement in it was trained, and its usual gap and last date come from those days. A movement may belong to more
   than one group. `--by movement`, the default, ignores groups.
7. 🟡 **Config problems are warnings.** A config that isn't a dict, an unknown key, an entry that matches no movement,
   or a tag no `@movement` defines each give one warning line above the table, which then prints from the rest.
   Lint stays quiet about them: lint checks only that a config parses (`plugin-config` decision 5).
8. 🟡 **Tags come from `@movement` definitions.** A movement with no definition has no tags, so `tag:` entries can't
   match it. It still matches names and patterns.

## Spec

### Changes
- **`src/ox/builtins/movements.py` (new):** the `movements` builtin. Its function takes
  `ctx, movements=None, short="4w", long="6m", by="movement", sort="ratio", limit=None, today=None`. `today` is not a
  param; tests pass it, as with `time_window`.
- **`src/ox/plugins.py`:** `TableResult` gains `warnings: tuple[str, ...] = ()` (decision 9). Existing results are
  unchanged.
- **`src/ox/cli.py`:** `render_result` prints each of a table's warnings in yellow (`markup=False`) above the table,
  including when the table has no rows.
- **`SPEC.md`** "Plugins" (changed in this commit): the first bullet says a table may carry warnings (below).
- **`docs/plugins.md`:** a `movements` section (flags, columns, sort, config keys, entry syntax, one config example);
  `TableResult.warnings` where results are described.
- **`CHANGELOG.md`** Unreleased: the `movements` plugin and its config; table warnings for user plugins.

### Decisions
Decisions 1–8 settle the intent's open questions of the same numbers.

1. **Columns:** `movement` (`group` with `--by group`), `days <short>`, `days <long>`, `last`, `since`, `usual gap`.
   - The window columns are headed with the flag values as given: `days 4w`, `days 2026-01-01`.
   - `days` counts distinct dates with a completed session holding the movement, in the window.
   - `last` is the ISO date of the latest such date; `since` is whole days from `last` to today.
   - `usual gap` is in days, shown as a whole number when whole and with one decimal otherwise (`7`, `4.5`).
   - `last`, `since` and `usual gap` are blank (`""`) when they don't apply.
2. **Windows:** `--short` (default `4w`) and `--long` (default `6m`), each read as
   `time_window(since=value, today=today)`, so they take the shared spellings, end today and start where `--since`
   would. Neither has a short flag: `-s` means `--since` everywhere else, and this plugin has no `--since`. A bad
   value raises `time_window`'s `ValueError` with its leading `--since` replaced by the flag given
   (`--short: '8x' isn't a window. ...`), so `time_window`'s public signature doesn't change for one caller. The
   short window may be longer than the long one; nothing checks.
3. **Usual gap:** the median of the gaps, in days, between consecutive training dates over the whole log, up to today.
   It needs at least 3 training dates (2 gaps) and is blank with fewer. Dates after today are ignored everywhere.
4. **Sort.** `--sort` takes `ratio` (default), `last`, `name`, `short`, `long`.
   - `ratio`: `since ÷ usual gap`, largest first. Rows with no usual gap follow, oldest `last` first. Rows never
     trained come last.
   - `last`: oldest first, never trained last. `name`: alphabetical. `short` and `long`: most days first.
   - Ties in any sort break by name. Another value raises `ValueError` listing the accepted ones.
   - The ratio isn't a column (intent question 4).
5. **Entries.** An entry is `tag:<tag>`, a pattern (it contains `*`, `?` or `[`; matched with `fnmatch.fnmatchcase`
   against names), or an exact movement name.
   - The movements an entry can match are every name in a completed session plus every `@movement` definition. A
     defined movement never trained shows as a row with 0 days and blanks.
   - Config keys: `watch` (a list of entries) and `groups` (a dict from group name to a list of entries).
   - `-m/--movements` takes a comma-separated list of the same entries and replaces `watch` for one call.
   - Rows for `--by movement`: the movements the entries match. With neither `-m` nor `watch`, every movement matches.
   - `-m` completes movement names (the param is named `movements`). Typing a pattern or `tag:` works, but isn't
     completed.
6. **Groups:** `--by group` gives one row per configured group, in config order before sorting. A group's training
   dates are the union of its movements' dates, and every column is computed from that union. A movement may be in
   several groups. `watch` and `-m` don't apply to groups; `-m` with `--by group` raises `ValueError`
   (`-m applies to --by movement`). `--by` takes `movement` or `group`; another value raises `ValueError`. With no
   groups configured, `--by group` returns no rows and the warning `no groups configured for movements`.
7. **Config problems are warnings on the table** (decision 9), and the table prints from what remains:
   - a config that isn't a dict: `movements config must be a dict; ignored`; the plugin runs unconfigured.
   - an unknown key: `movements config: unknown key 'x'`.
   - `watch` that isn't a list of strings, or `groups` that isn't a dict: that key is ignored, with
     `movements config: 'watch' must be a list of strings`, or the same for `groups` with "a dict of lists of
     strings". A single group whose value isn't a list of strings is ignored with a warning naming it.
   - an entry that matches nothing: `'<entry>' matches no movement`, prefixed `group '<name>': ` inside a group.
     Applies to `-m` entries too. A group whose entries match nothing still shows, with 0 days.
   - Each warning appears once per call.
8. **Tags come from `@movement` definitions only** (`movement_tags`). `tag:<t>` matches the definitions holding `t`.
   A tag that no definition holds matches nothing and gets the warning above.
9. **Warnings travel on `TableResult`,** not through `logging` or a `TextResult`. A plugin returns one result, and
   `mix` will warn the same way (`repl-summary` decision 16). The summary's panels can show them too. A field with an
   empty default leaves every existing plugin and user plugin as is.
10. **`-n/--limit`** keeps the first N rows after sorting, so a summary panel can be `movements -n 8`. It takes a whole
    number of at least 1; anything else raises `ValueError`.
11. **Counted sessions** are the completed ones (`completed = 1`), read from `sessions` joined to `movements`, not
    from the `training` view. That way entries with no sets count (`repl-summary` decision 17), and so do
    single-line entries.

### SPEC.md bullet (Plugins)
- **Every analysis feature is a plugin,** builtin or user. A plugin receives the parsed log and its database and
  returns a table, text or a plot. A table may carry warnings, which print above it.

### Acceptance criteria
Golden values use `today = 2026-11-21`. Windows: `4w` starts 2026-10-25, `6m` starts 2026-05-22, and `2w` starts
2026-11-08 (`time_window` decision 1). Fixture log, worked by hand:

| movement | defined tags | completed training dates | notes |
|---|---|---|---|
| `pullup-ring` | `skill, pull` | 11-14, 11-16, 11-18, 11-20 | 11-16 is a single-line entry; 11-18 has two sessions holding it |
| `oh-press-kb` | `strength` | 04-01, 04-04, 04-07, 04-10 | |
| `deadlift` | (none) | 10-01, 10-08, 10-15, 10-26 | a planned session (`completed: false`) on 11-21 also holds it |
| `bjj-skill` | `skill` | 11-10, 11-17 | entries are a note only, no sets |
| `squat-zercher` | `strength` | (never) | |

1. **Movement rows, default flags:**

   | movement | days 4w | days 6m | last | since | usual gap |
   |---|---|---|---|---|---|
   | oh-press-kb | 0 | 0 | 2026-04-10 | 225 | 3 |
   | deadlift | 1 | 4 | 2026-10-26 | 26 | 7 |
   | pullup-ring | 4 | 4 | 2026-11-20 | 1 | 2 |
   | bjj-skill | 2 | 2 | 2026-11-17 | 4 | |
   | squat-zercher | 0 | 0 | | | |

   Ratios are 75, 3.71 and 0.5. `deadlift`'s gaps are 7, 7 and 11. The planned 11-21 session isn't counted, the
   single-line entry and the set-less entries are, and 11-18 counts once.
2. **`--short 2w`:** the column is headed `days 2w`, and the values are pullup-ring 4, bjj-skill 2, the rest 0.
3. **Usual gap:** gaps of 4 and 5 days give `4.5`; two training dates give a blank.
4. **Sorts:** `--sort last` → oh-press-kb, deadlift, bjj-skill, pullup-ring, squat-zercher. `--sort name` is
   alphabetical. `--sort short` → pullup-ring (4), bjj-skill (2), deadlift (1), then oh-press-kb and squat-zercher
   (0 each, by name). `--sort x` raises `ValueError`.
5. **Watch:** with config `{'watch': ['tag:skill', 'deadlift']}`, the rows are deadlift, pullup-ring, bjj-skill.
   `-m 'oh-press*,squat-zercher'` gives oh-press-kb and squat-zercher, ignoring `watch`.
6. **Groups:** with `{'groups': {'pull': ['tag:pull'], 'lifts': ['deadlift', 'oh-press*'], 'empty': ['nothing*']}}`,
   `--by group` gives:

   | group | days 4w | days 6m | last | since | usual gap |
   |---|---|---|---|---|---|
   | lifts | 1 | 4 | 2026-10-26 | 26 | 7 |
   | pull | 4 | 4 | 2026-11-20 | 1 | 2 |
   | empty | 0 | 0 | | | |

   `lifts`' gaps are 3, 3, 3, 174, 7, 7, 11, with median 7. The table carries one warning,
   `group 'empty': 'nothing*' matches no movement`.
7. **Group errors:** `--by group` with no config returns no rows and `no groups configured for movements`.
   `-m deadlift --by group` and `--by x` raise `ValueError`.
8. **Config warnings:** each case in decision 7 gives its message and the table still prints. A list config (not a
   dict) prints all movements. `{'watch': 'deadlift'}` ignores `watch`. `{'watch': ['tag:nope']}` warns
   `'tag:nope' matches no movement` and shows no rows. An unknown key warns and changes nothing else.
9. **Limit:** `-n 2` gives oh-press-kb and deadlift. `-n 0` and `-n x` raise `ValueError`.
10. **Rendering:** `render_result` prints a table's warnings in yellow above it, and still prints them when the table
    has no rows (before "No results."). A warning holding `[red]` prints literally.
11. **Through the CLI:** `movements` is listed by `plugins`. `parse_plugin_args` accepts
    `-m a,b --short 2w --long 1y --by group --sort last -n 5`. `-m` completes movement names after a comma.
    `movements --short 8x` prints the red error naming `--short`, and the REPL carries on.
12. **`example.ox` and `advanced.ox`:** `movements` runs on each with no config and returns a row per movement.
13. Full test suite and ruff pass; `TableResult(columns, rows)` with no warnings behaves as before.

## Plan

Four build commits, all on Opus (step 1 is too small to be worth a session on Sonnet, and steps 2–3 are the
calculation and its edge cases). Steps 1–2 fit one session; start a new one before step 3. Each commit passes
`uv run pytest` and `uv run ruff check src/ tests/`. The new tests live in `tests/test_movements.py`, except where a
step names another file; it calls `load_plugins()` before looking up the builtin (CLAUDE.md).

**Fixture.** `tests/test_movements.py` holds the acceptance-criteria log as a string fixture, written to `tmp_path`
and loaded through `ox.cli.load_log`, so `@movement` tags and `@plugin "movements" "<config>"` go through the real
path. Tests that vary the config prepend the `@plugin` line. It follows the spec's table, with:
- `pullup-ring` on 11-16 as a single-line entry (`2026-11-16 T pullup-ring: BW 1x5`; a bare `BW 5` is a syntax
  error), and two session blocks on 11-18 holding it.
- `bjj-skill` entries as a note only (`bjj-skill: "guard retention"`), which load as a movement with 0 sets.
- the planned 11-21 session holding `deadlift`.
- a completed `deadlift` session on 2026-12-05, after today, to prove spec decision 3 ("dates after today are
  ignored everywhere"). It changes no golden value.

**Correction to AC 4.** With the default `--short 4w`, `deadlift` has 1 day in the short window (10-26), not 0, so
`--sort short` gives pullup-ring 4, bjj-skill 2, deadlift 1, then oh-press-kb and squat-zercher (0 each, by name).
The order the AC states holds; its parenthetical is fixed in the AC in this commit.

### 1. `movements: carry warnings on TableResult and print them` (Opus)
- `src/ox/plugins.py`: `TableResult` gains `warnings: tuple[str, ...] = ()` (spec decision 9).
- `src/ox/cli.py`: `render_result` prints each warning with `console.print(w, style="yellow", markup=False)` (as
  `print_load_summary` does) before the empty-table check, so warnings print before "No results." too.
- `tests/test_cli.py`: AC 10 (warnings above the table, above "No results.", `[red]` printed literally) and AC 13's
  last clause (`TableResult(columns, rows)` renders as before, `warnings == ()`).

### 2. `movements: add the movements builtin, one row per movement` (Opus)
- `src/ox/builtins/movements.py` (new): `movements_report(ctx, movements=None, short="4w", long="6m",
  by="movement", sort="ratio", limit=None, today=None)`, with a module docstring giving usage, and `register()`.
  `by` takes only `movement` in this step (`group` arrives in step 3).
  - Validate first, before any query: both windows, then `by`, `sort` and `limit` (spec decisions 2, 4, 10).
    `_window(value, flag, today)` calls `time_window(since=value, today=today)` and re-raises its `ValueError` with
    the leading `--since` replaced by `flag`.
  - Data: `_training_dates(db, today) -> dict[str, list[date]]` from `SELECT DISTINCT m.name, s.date FROM sessions
    s JOIN movements m ON m.session_id = s.id WHERE s.completed = 1 AND s.date <= ? ORDER BY s.date` (spec decision
    11; `DISTINCT` makes two sessions on a day count once). Defined names from `movement_definitions`, tags from
    `movement_tags` joined to it (decision 8). The names an entry can match are the trained names plus the defined
    ones (decision 5).
  - `_match_entry(entry, names, tags) -> set[str]`: `tag:<t>`, a pattern (`*`, `?` or `[`, via
    `fnmatch.fnmatchcase`), or an exact name. `-m` is split on commas, stripped, empties dropped; each entry that
    matches nothing adds `'<entry>' matches no movement`. With no `-m`, every name is a row (the `watch` key is step
    3).
  - `_stats(dates, short_w, long_w, today)`: counts via `Window.contains`, `last`, `since`, and the usual gap,
    `statistics.median` of the consecutive gaps with at least 3 dates, else `None`. `_fmt_gap` prints a whole value
    as an int and anything else with one decimal.
  - Sorting on the raw values, then formatting blanks as `""` (decisions 1, 4). `ratio`'s key is a tier (has a gap,
    trained with no gap, never trained), then `-since/gap`, then `last` ascending for the second tier; every sort ends
    with the name. Columns are headed with the flag values as given (`days 4w`).
  - `limit` is an `int` param (short `n`, as `weighin`'s `--window` is an int); below 1 raises `ValueError`, and
    `-n x` raises `int()`'s `ValueError` from `parse_plugin_args`, which `run_plugin` prints in red.
  - Warnings are deduplicated in order (`dict.fromkeys`) and returned on the `TableResult`.
  - Params: `movements` (short `m`), `short`, `long`, `by`, `sort`, `limit` (short `n`). No short flag for `short`
    or `long` (decision 2). `movements` gets name completion from `ox.completion` unchanged: it already completes the
    segment after the last comma and skips one holding `:`.
- `src/ox/plugins.py`: `_load_builtins` imports and registers `movements`; the module docstring's builtin list gains
  it.
- Tests: AC 1 (the full golden table, including the planned 11-21 and the future 12-05 sessions not counting); AC 2;
  AC 3 (unit tests of the gap helper: `[d, d+4, d+9]` → `4.5`, two dates → `None`, and `_fmt_gap`); AC 4 (each sort,
  and `--sort x` naming the accepted values); AC 5's `-m 'oh-press*,squat-zercher'` and an `-m` entry that matches
  nothing; AC 8's `'tag:nope'` warning through `-m`; AC 9; AC 11 (listed by `plugins`; `parse_plugin_args` on the
  full flag string, with `--by group` parsed though not yet run; completion after `movements -m squat,` through the
  existing completer test helper; `run_plugin(ctx, "movements", "--short 8x")` prints the message naming `--short`
  and returns); AC 12 on `example.ox` and `advanced.ox` (one row per trained-or-defined movement, by a query worked
  independently of the plugin's).

### 3. `movements: read watch and groups from the log's config` (Opus)
- `src/ox/builtins/movements.py`:
  - `_read_config(raw) -> (watch, groups, warnings)`, each decision 7 message word for word: not a dict, unknown
    key, `watch` not a list of strings, `groups` not a dict, a single group not a list of strings (that group
    dropped, the rest kept).
  - `--by movement`: `-m` if given, else `watch` if configured, else every name. `watch` entries that match nothing
    warn as `-m` entries do.
  - `--by group`: `-m` raises `ValueError("-m applies to --by movement")`; no groups gives no rows and
    `no groups configured for movements`; otherwise one row per group in config order, its dates the sorted union of
    its matched movements' dates, then the same `_stats`, sort and limit. A group entry matching nothing warns with
    the `group '<name>': ` prefix, and the group still shows with 0 days. The first column is headed `group`.
- Tests: AC 5's watch case; AC 6 (the golden group table and its one warning); AC 7; AC 8 (each config case gives its
  message and the table still prints: a list config prints every movement, `{'watch': 'deadlift'}` ignores watch,
  an unknown key changes nothing else, one bad group among good ones). A warning repeated by two entries appears once
  (decision 7, last bullet).

### 4. `movements: document the movements builtin, close out` (Opus)
- `docs/plugins.md`: a `### movements` section after `formats` (flags, columns, sort, config keys, entry syntax, the
  intent's config example); "Writing a Plugin" says a `TableResult` may carry `warnings`, printed above it.
- `docs/cli-reference.md`: `movements` where the builtins are listed.
- Tests: AC 13, the full suite and ruff.
- Close-out: `CHANGELOG.md` Unreleased (the `movements` plugin and its config; table warnings for user plugins, in
  the user's words); `STATUS.md` "Next" moves to `mix`, the `repl-summary` line drops `movements` from its
  prerequisites, and Done's builtin list gains `movements`; `SPEC.md` is already updated (spec commit). Ask what a
  future session would get wrong and put it in `CLAUDE.md` or memory if anything.
