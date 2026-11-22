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
