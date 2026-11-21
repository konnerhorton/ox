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
