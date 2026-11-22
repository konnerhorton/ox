# mix: training mix by category over a window

## Intent

### Goal
A builtin plugin, `mix`, prints one row per training category with how much of the training in a window went to it,
as days, sessions and sRPE load. Categories come from the log's config:

```
@plugin "mix" "{
  'categories': ['strength', 'power', 'skill', 'conditioning', 'prehab', 'bjj'],
}"
```

```
ox> mix
ox> mix --since 4w
ox> mix --since 2026-09-01 --until 2026-10-31
```

### Why
- It is the training mix panel of `repl-summary` (decisions 11, 13, 16), and the next unit in that order. It is also
  worth running by hand: "has BJJ been crowding out strength lately?" today means SQL in `query`.
- Evidence from the author's log, since April 2026 when sRPE began (596 completed sessions):
  - **sRPE alone misses most of the skill and prehab work.** sRPE is on 152 sessions, all named; none of the 343
    single-line entries carry it. 87 of 126 sessions with skill work and 77 of 90 with prehab are single-line
    entries, so by AU alone those categories read as near zero. Days or sessions see them; AU says which work
    was hard. Neither measure is enough alone.
  - **Sessions span categories.** 71 sessions (12%) hold movements in more than one category, mostly
    skill + strength (`upper-*`) and strength + conditioning (`lower-*`). Counted in full under each, category AU
    sums to 33,051 against a real total of 25,297. Shares need a rule for splitting a mixed session.
  - **Movement tags are enough to categorize.** Every one of the 117 `@movement` definitions has exactly one
    category tag, and one recent session has no categorized movement. A mapping from session names to categories
    (left open by `repl-summary` decision 16) adds config without adding information here.
  - The 90 `bjj-skill` entries have no sets, and the `training` view drops them (`repl-summary` decision 17).

### Constraints
- **The tooling assumes no tag or naming convention** (`repl-summary` decision 14). Categories are named in config;
  with no config the plugin shows nothing but a warning saying how to configure it.
- **Config through `@plugin`** (SPEC "Plugins"): `log.plugin_config("mix")`, a dict.
- **The shared time window** (SPEC "Plugins"): `-s/--since` and `--until`, through `time_window`.
- **It records and never prescribes** (SPEC non-goal "Not a workout planner or coach"): no target mix, no
  "too little" label.
- **Every completed session counts, including single-line entries and entries with no sets** (`repl-summary`
  decision 17, settled as `movements` did: read `sessions` and `movements`, leave the `training` view as it is).
  Planned sessions (`completed: false`) don't count.
- **Same entry syntax as `movements`:** a movement name, a pattern, or `tag:<tag>`, matched the same way (one
  implementation, shared).
- **Config problems are warnings** above the table, as in `movements`. Lint checks only that the config parses.
- **No new dependencies.**

### Out of scope
- The summary panel layout (`repl-summary`).
- Mix over time (a row per week, a plot). Can come later as `--by week` or `-o plot`.
- Time as a measure. Set durations are sparse (skill entries average about a minute logged), and sRPE duration is
  already inside AU.
- Mapping session names to categories (decision 7).
- A target or "ideal" mix.

### SPEC sections touched
- "Plugins": none changed. It follows config through `@plugin` and the shared time window.
- "Non-Goals", "Not a workout planner or coach": stays within it.
- Other files: `src/ox/builtins/mix.py` (new); `src/ox/builtins/movements.py` (entry matching moves to a shared
  helper); `docs/plugins.md` (the builtin and its config; the config examples use `plugins/mix.py` as a user
  plugin, which a builtin `mix` would shadow, so they change); `docs/getting-started.md` (the same example);
  `CHANGELOG.md` Unreleased; `STATUS.md`.

### Decisions (intent review, 2026-11-22)
1. **Columns:** `category`, `days`, `sessions`, `AU`, `AU %`. `days` counts distinct dates with a session holding
   the category; `sessions` counts sessions holding it. Both count a mixed session under each of its categories,
   so they don't sum to the total; they aren't shares. `AU` is sRPE rating × minutes, split for mixed sessions
   (decision 3), so `AU %` sums to 100.
2. **Window default: `--since 8w`**, as the `repl-summary` example uses.
3. **A mixed session's AU is split by its movement entries:** an `upper` session with three skill entries and two
   strength entries gives 60% of its AU to skill. It roughly follows time spent. Rejected: an equal split among its
   categories (ignores how much of each), and counting in full under each with no `AU %` (the evidence's 31%
   overcount).
4. **Config forms.** `categories` is a list of tags (above), or a dict from a category name to entries, for logs
   whose categories don't line up with one tag each:
   `{'categories': {'strength': ['tag:strength', 'tag:power'], 'bjj': ['bjj-*']}}`.
5. **Uncategorized and doubly categorized movements.** A movement matching no category gets one warning and its
   share goes to an `(uncategorized)` row, so the totals stay true. A movement matching two categories gets one
   warning and counts under each (its AU share split between them).
6. **A total row** with distinct days, sessions and AU over the window, so `days` and `sessions` can be read
   against it.
7. **Categories come from movements only, for now** (settles `repl-summary` decision 16's open part). No mapping from
   session names; it can come back if a log needs it.
8. **Published examples name only shipped plugins.** The config examples in `docs/plugins.md` and
   `docs/getting-started.md` came from the `plugin-config` intent, where `mix` was a hypothetical user file. They
   configure `summary`, `sessions` and `plugins/mix.py`, none of which exist, and a builtin `mix` would shadow the
   file. This unit rewrites them around shipped plugins (`movements`, `mix`), and its close-out adds the rule to
   `CLAUDE.md` conventions.

## Spec

### Changes
- **`src/ox/builtins/_entries.py` (new, private):** `definitions(db)`, `match_entry(...)` and `match_entries(...)`,
  moved unchanged from `movements.py` (minus the leading underscore), so `mix` and `movements` share one
  implementation. A refactor commit of its own. `_load_builtins` imports modules by name, so this module isn't
  loaded as a plugin.
- **`src/ox/builtins/mix.py` (new):** the `mix` builtin. Its function takes
  `ctx, since="8w", until=None, today=None`. `today` is not a param; tests pass it, as with `movements`.
- **`src/ox/plugins.py`:** `_load_builtins` imports `mix`.
- **`docs/plugins.md`:** a `mix` section after `movements` (flags, columns, how a mixed session's AU splits, config
  forms, warnings, one config example). "Configuring a Plugin" rewritten around shipped plugins (decision 8):
  `@plugin "movements" "{'watch': ['tag:skill']}"`, a multi-line `mix` config, `@plugin "plugins/my_plugin.py"
  "{'unit': 'kg'}"` for the file form, and the `plugin_config` code sample reads `my_plugin`'s config.
- **`docs/getting-started.md`:** its config example uses `movements` and `mix`.
- **`CHANGELOG.md`** Unreleased: the `mix` plugin; the "Configure a plugin" entry's example becomes
  `@plugin "plugins/my_plugin.py" "{'unit': 'kg'}"`.
- **`SPEC.md`:** unchanged.

### Decisions
Intent decisions 1–8 hold; these make them exact.

1. **A session holds a category** when one of its movement entries is a movement in that category. Every completed
   session in the window counts: block sessions and single-line entries, with or without sets, read from `sessions`
   joined to `movements` (not the `training` view). Planned sessions don't count.
2. **Categories.** `categories` in the config is either:
   - a list of strings: each string `s` is a category named `s` holding the entries `['tag:s']`; or
   - a dict from a category name to a list of entries (names, patterns, `tag:<t>`, as in `movements`).
   Rows follow config order.
3. **Columns** `category`, `days`, `sessions`, `AU`, `AU %`:
   - `days`: distinct dates in the window with a session holding the category.
   - `sessions`: sessions in the window holding it.
   - `AU`: the category's share of each session's sRPE load (rating × duration in minutes), summed, shown rounded
     to a whole number (`round`). A session without `srpe:` adds nothing.
   - `AU %`: the category's AU over the total AU × 100, from unrounded values, one decimal. Rounded shares may sum
     to 99.9 or 100.1. Blank in every row when the total AU is 0.
4. **Splitting a session's AU** (intent decision 3). Each movement entry in the session has weight 1, shared
   equally among its movement's categories (a movement in two categories gives each 0.5), or given wholly to
   `(uncategorized)` when it is in none. A category gets `AU × its weights ÷ the number of entries`. The same
   movement entered twice is two entries. A session with no movement entries gives all its AU to
   `(uncategorized)`.
5. **`(uncategorized)` row,** after the categories, when a session in the window holds an uncategorized entry or has
   no entries. Its `days` and `sessions` count those sessions. Every configured category shows, with zeros if
   nothing in the window holds it.
6. **`(total)` row,** last: distinct days and sessions in the window, the total AU, and `100.0` (blank when the
   total AU is 0).
7. **Window:** `-s/--since` (default `8w`) and `--until`, through `time_window(since, until, today)`, its errors
   as they are.
8. **Warnings** (on the table, each once per call; the table still prints from what's left):
   - no config, or no `categories`: `no categories configured for mix`, and no rows.
   - a config that isn't a dict: `mix config must be a dict; ignored`, then as for no config.
   - an unknown key: `mix config: unknown key 'x'`.
   - `categories` that is neither a list of strings nor a dict: `mix config: 'categories' must be a list of tags or
     a dict of lists of entries`, then as for no config. A dict value that isn't a list of strings:
     `mix config: category 'x' must be a list of strings; ignored`.
   - an entry that matches nothing: `category '<name>': '<entry>' matches no movement` (for the list form, the
     entry is `tag:<name>`).
   - a movement in a session in the window that is in no category: `'<movement>' is in no category`; in more than
     one: `'<movement>' is in 2 categories: a, b`, categories in config order. Movements outside the window
     don't warn.

### Acceptance criteria
Golden values use `today = 2026-11-22`; `--since 8w` starts 2026-09-28 (`time_window`: 56 days back is 09-27, and
`--since` starts the day after). Fixture, worked by hand:

| movement | tags |
|---|---|
| `squat` | `strength` |
| `pullup` | `strength`, `pull` |
| `handstand`, `l-sit` | `skill` |
| `bike` | `conditioning` |
| `jump-rope` | `conditioning`, `skill` |
| `bjj-roll` | `bjj` |
| `mystery` | (no definition) |

| | date | kind | sRPE (AU) | entries |
|---|---|---|---|---|
| A | 11-20 | block `upper` | 7, PT60M (420) | handstand, l-sit, pullup, squat |
| B | 11-18 | block `lower` | 6, PT50M (300) | squat, bike, jump-rope |
| C | 11-18 | single-line | | handstand |
| D | 11-15 | block `bjj-nogi` | 8, PT90M (720) | bjj-roll, a note only (no sets) |
| I | 11-12 | block `walk` | 3, PT30M (90) | none |
| E | 11-10 | single-line | | mystery |
| H | 09-28 | single-line | | squat |
| G | 09-27 | block | 5, PT40M (200) | squat |
| F | 11-22 | block, `completed: false` | 9, PT60M (540) | squat |

Config: `{'categories': ['strength', 'skill', 'conditioning', 'bjj']}`.

AU shares by hand: A gives strength 2/4 and skill 2/4 of 420 (210 each). B's weights are strength 1,
conditioning 1 + 0.5, skill 0.5, over 3 entries: 100, 150 and 50. D gives bjj 720; I gives (uncategorized) 90.

1. **Default window:**

   | category | days | sessions | AU | AU % |
   |---|---|---|---|---|
   | strength | 3 | 3 | 310 | 20.3 |
   | skill | 2 | 3 | 260 | 17.0 |
   | conditioning | 1 | 1 | 150 | 9.8 |
   | bjj | 1 | 1 | 720 | 47.1 |
   | (uncategorized) | 2 | 2 | 90 | 5.9 |
   | (total) | 6 | 7 | 1530 | 100.0 |

   Warnings: `'jump-rope' is in 2 categories: skill, conditioning` and `'mystery' is in no category`. G (outside the
   window) and F (planned) don't count; D (no sets), I (no entries) and the single-line entries do. B and C share
   11-18, so skill has 2 days from 3 sessions.
2. **`--since 2026-11-16`:** strength 2, 2, 310, 43.1; skill 2, 3, 260, 36.1; conditioning 1, 1, 150, 20.8;
   bjj 0, 0, 0, 0.0; no `(uncategorized)` row; (total) 2, 3, 720, 100.0. Only the jump-rope warning.
3. **`--until 2026-09-30`:** strength 1, 1, 0, blank; skill, conditioning and bjj 0, 0, 0, blank; (total) 1, 1, 0,
   blank.
4. **Dict form:** `{'categories': {'lifting': ['squat', 'pull*'], 'other': ['tag:skill', 'tag:nope']}}`, default
   window: lifting 3, 3, 310, 20.3; other 2, 3, 310, 20.3; (uncategorized) 4, 4, 910, 59.5; (total) 6, 7, 1530,
   100.0. Warnings: `category 'other': 'tag:nope' matches no movement`, and `is in no category` for bike, bjj-roll
   and mystery.
5. **Config warnings:** each case in decision 8 gives its message. No config, a list config and
   `{'categories': 'strength'}` give no rows. `{'categories': {'a': ['squat'], 'b': 'x'}}` shows `a` and warns about
   `b`. An unknown key warns and changes nothing else.
6. **Rounding:** a session with AU 100 split over three single-category entries shows 33 in each row and
   33.3 in each `AU %`.
7. **Through the CLI:** `mix` is listed by `plugins`; `parse_plugin_args` accepts `-s 4w --until 2026-11-01`;
   `mix --since 8x` prints `time_window`'s red error and the REPL carries on.
8. **`movements` unchanged** after the refactor: its tests pass untouched.
9. **`example.ox` and `advanced.ox`:** `mix` runs on each and gives the no-config warning and no rows.
10. **Docs:** no published file (`docs/*.md` outside `docs/work/`, `README.md`, `CHANGELOG.md`) holds
    `@plugin "summary"`, `sessions -n` or `plugins/mix.py`.
11. Full test suite and ruff pass.

## Plan

All three steps on Opus in one session: step 1 is small, so a session boundary to build it on Sonnet would cost
more than it saves.

### 1. `movements: move entry matching to a shared module` (Opus)
- `src/ox/builtins/_entries.py` (new): `definitions(db)`, `match_entry(entry, names, tags)` and
  `match_entries(entries, names, tags, warnings, prefix="")`, moved from `movements.py` with their docstrings and
  the leading underscore dropped. Module docstring: the entry syntax (name, pattern, `tag:<t>`), shared by the
  builtins that take entries.
- `src/ox/builtins/movements.py`: import them from `ox.builtins._entries`; drop the moved code and the `fnmatch`
  import.
- No behavior change and no new tests: `tests/test_movements.py` passes untouched (AC 8).

### 2. `mix: add the mix builtin, training mix by category` (Opus)
- `src/ox/builtins/mix.py` (new), following `movements.py`'s layout:
  - module docstring with usage and the config forms;
  - `_read_config(raw) -> (categories: dict[str, list[str]] | None, warnings)`: spec decisions 2 and 8 (dict check,
    unknown keys, list form → `{s: [f"tag:{s}"]}`, dict form with per-category value checks);
  - `_sessions(db, window)`: completed sessions in the window with `date`, AU (`srpe_rating ×
    srpe_duration_seconds / 60`, or 0), and their movement entries in order, as a `LEFT JOIN` of `sessions` to
    `movements` so a session with no entries still appears (decisions 1, 4);
  - `mix_report(ctx, since="8w", until=None, today=None)`: `time_window`; resolve each category's entries with
    `match_entries` over trained ∪ defined names; map each movement to its categories (config order); accumulate
    per row the set of dates, the set of session ids and the AU share (decision 4); the in-no-category and
    in-several-categories warnings for movements in the window (decision 8); build rows in config order, then
    `(uncategorized)` if any, then `(total)` (decisions 3, 5, 6); `AU` with `round`, `AU %` with one decimal or
    `""` when the total is 0;
  - `register()`: name `mix`, params `{**SINCE_PARAM, "default": "8w"}` and `UNTIL_PARAM` from `ox.sql_utils`
    (`SINCE_PARAM`'s own default is `None`).
- `src/ox/plugins.py`: `_load_builtins` imports and registers `mix`.
- `tests/test_mix.py` (new), in the style of `tests/test_movements.py` (an inline `FIXTURE`, `make_ctx`, `run`
  with `today=TODAY`):
  - AC 1: the default table, row for row, and its two warnings;
  - AC 2, AC 3: `--since 2026-11-16`, `--until 2026-09-30`;
  - AC 4: the dict form, rows and warnings;
  - AC 5: one test per config-warning case (parametrized where the outcome is "no rows");
  - AC 6: the rounding case, its own small log;
  - AC 7: listed by `plugins`; `parse_plugin_args` with `-s 4w --until 2026-11-01`; `run_plugin` with
    `--since 8x` prints the error;
  - AC 9: `example.ox` and `advanced.ox` give the no-config warning and no rows.
- Full suite and ruff (AC 11).

### 3. `mix: document mix, fix config examples, close out` (Opus)
- `docs/plugins.md`: the `mix` section after `movements`; "Configuring a Plugin" examples and the `plugin_config`
  code sample rewritten (spec "Changes").
- `docs/getting-started.md`: its config example.
- `CHANGELOG.md` Unreleased: a `mix` entry in the user's words; the "Configure a plugin" entry's example.
- `tests/test_mix.py`: AC 10, a test that reads the published files (`docs/*.md`, `README.md`, `CHANGELOG.md`) and
  finds none of `@plugin "summary"`, `sessions -n` and `plugins/mix.py`. No docs test exists to extend.
- Close-out:
  - `STATUS.md`: `mix` into "Done" (the builtins list); "Next" moves to the `srpe` load output; the
    `repl-summary` line drops `mix` from its prerequisites.
  - `CLAUDE.md` conventions (intent decision 8): published docs and the CHANGELOG show only shipped plugins;
    an intent's hypothetical examples stay in its work file.
  - `SPEC.md`: unchanged (spec "Changes").
  - `docs/work/TODO.md`: nothing deferred with a trigger, unless the build turns something up.
- Look at the rendered table in the REPL on `examples/advanced.ox` with a config, once, before closing.
