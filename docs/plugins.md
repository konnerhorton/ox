---
icon: material/puzzle-edit
---

# Plugins

Plugins extend ox with custom analysis and generation. Each plugin receives a `PluginContext` (with `db` and `log`) and returns a `TableResult`, `TextResult`, `PlotResult` or `PanelsResult`.

## Built-in Plugins

`volume`, `e1rm`, `weighin` and `srpe` take a time window: `-s/--since` and `--until` limit what they show to a
date range. Each takes a count and unit counted back from today, `d` days, `w` weeks, `m` calendar months or `y`
calendar years (`30d`, `8w`, `6m`, `1y`), or a date (`2026-01-01`). Both ends are inclusive, so `--since 7d` is
the last seven days counting today, and `--since 2y --until 1y` is the year that ended a year ago. Either flag
works alone. The window limits what's shown, not what's computed: a rolling value (`srpe -o acwr`, `weighin`'s
rolling average) still uses the days before the start, and a binned output (weekly `volume`) keeps the bins at
each edge, which may be partial. `srpe -o load` reads them differently; see its entry. `mix` and `progress` take the
same flags.

`--latest` is for looking at a log after a break. It takes a count and unit, counted back from your newest completed
session (for `weighin`, your newest weigh-in) and not from today: `--latest 3m` is the last 3 months you trained. When
the same window counted from today would be empty, a table says so: `no sessions in the last 8 weeks; showing the 8
weeks to 2026-04-30`. It can't be combined with `--since` or `--until`.

### `volume`

Volume over time for a movement.

```
ox> volume -m squat
ox> volume -m deadlift --bin monthly --unit kg
ox> volume -m squat --since 8w
ox> volume -m squat --latest 3m
```

| Param | Default | Options |
|---|---|---|
| `-m/--movement` | *required* | movement name |
| `-b/--bin` | `weekly` | `daily`, `weekly`, `weekly-num`, `monthly` |
| `-u/--unit` | `lb` | any mass unit |
| `-s/--since` | none | start of the window: `8w`, `2026-01-01` |
| `--until` | none | end of the window: `1y`, `2025-12-31` |
| `--latest` | none | the window's length, ending at the newest data: `8w` |

### `e1rm`

Estimated 1RM progression. Only uses sets with `^rm` in the note.

```
ox> e1rm -m deadlift
ox> e1rm -m squat --formula epley --output plot
ox> e1rm -m squat --since 2025-01-01 --until 2025-12-31
```

| Param | Default | Options |
|---|---|---|
| `-m/--movement` | *required* | movement name |
| `-f/--formula` | `brzycki` | `brzycki`, `epley` |
| `-u/--unit` | `lb` | any mass unit |
| `-o/--output` | `table` | `table`, `plot` |
| `-s/--since` | none | start of the window: `8w`, `2026-01-01` |
| `--until` | none | end of the window: `1y`, `2025-12-31` |
| `--latest` | none | the window's length, ending at the newest data: `8w` |

Mark max-effort sets in your log with `^rm`:

```
2025-01-10 T deadlift: 315lb 1x3 "^rm top set"
```

### `weighin`

Body weight tracking with statistics and trend analysis.

```
ox> weighin
ox> weighin --output plot --window 14
ox> weighin --output stats
ox> weighin --output stats --since 3m
```

| Param | Default | Options |
|---|---|---|
| `-u/--unit` | `lb` | any mass unit |
| `-o/--output` | `table` | `table`, `plot`, `stats` |
| `-w/--window` | `0` | rolling average window (days) for `plot`; `0` draws no average |
| `-s/--since` | none | start of the window: `8w`, `2026-01-01` |
| `--until` | none | end of the window: `1y`, `2025-12-31` |
| `--latest` | none | the window's length, ending at the newest data: `8w` |

With a window, `table`, `stats` and the plot's points cover only the weigh-ins in it; the rolling average still
averages the days before its start.

Supports multiple scales — `stats` output shows per-scale breakdowns.

### `srpe`

Training load analysis from session RPE (sRPE). Computes arbitrary units (AU = rating × duration in minutes) from the `srpe:` line on each session.

sRPE is one of the best-established ways to track training load over time, and it needs no device beyond a
watch for the time. You rate the whole session's effort, usually on Foster's modified Borg scale (0–10) about 30
minutes after it ends, and the rating times the duration gives a load you can compare across very different
sessions: an easy 30-minute run rated 2 is 60 AU, a 10-minute AMRAP rated 8 is 80 AU.

Weeks run Sunday to Saturday: a weekly row's date is its Sunday, and `monotony`, `strain` and `load` use the same
weeks. Planned sessions (`completed: false`) don't count, since their rating is a guess; when the log has `srpe:`
lines on planned sessions, every table warns and names their dates.

```
ox> srpe
ox> srpe -b monthly
ox> srpe -o plot
ox> srpe -o acwr
ox> srpe -o monotony
ox> srpe -o strain
ox> srpe -o acwr --since 4w
ox> srpe -o load
ox> srpe -o load --since 2026-09-01
```

| Param | Default | Options |
|---|---|---|
| `-b/--bin` | `weekly` | `daily`, `weekly`, `monthly` |
| `-o/--output` | `table` | `table`, `plot`, `acwr`, `monotony`, `strain`, `load` |
| `-s/--since` | none | start of the window: `8w`, `2026-01-01` |
| `--until` | none | end of the window: `1y`, `2025-12-31` |
| `--latest` | none | the window's length, ending at the newest data: `8w` |

**Output modes:**

- **table** — AU totals per time bin (sessions, total/avg/max AU)
- **plot** — ASCII chart of AU over time
- **acwr** — Acute:Chronic Workload Ratio (7-day acute / 28-day chronic). Zones: undertraining (<0.8), sweet spot (0.8–1.3), caution (1.3–1.5), danger (>1.5)
- **monotony** — Weekly training monotony (mean daily AU / SD). High monotony (>2.0) with high load predicts overtraining
- **strain** — Weekly strain (AU × monotony). Risk levels: low, moderate, HIGH
- **load** — Where this week's load stands, in five rows:

  ```
  measure               AU    note
  last 7 days           980   from 2026-11-14
  this week so far      910   Sun–Fri, day 6 of 7
  this week, projected  948   96% by Fri, usually
  8-week average        1020  range 840–1210
  median week           990   30 weeks, 410–1350
  ```

  The projection divides the week so far by the share of a full week's AU your log has usually done by the same
  weekday (here 96% by Friday, over all full weeks). It is left blank as too early when that share is under 25%,
  because a projection from so little of the week is mostly noise. The 8-week average uses the last 8 full weeks;
  the median week uses all of them, empty weeks included. `--until` sets the date the table is as of (default
  today), and sessions after it don't count. `--since` sets where the full weeks start (default: your first sRPE
  session); it doesn't change the first two rows. `--latest 6m` does both: the table is as of your newest session. `-b`
  doesn't apply.

**Recording sRPE in your log:**

An `srpe:` line takes a 1–10 rating, how long the session ran, and an optional note. It can sit
anywhere in the block.

```
@session
date: 2025-01-06
name: Lower Strength
srpe: 5 PT45M "legs felt heavy"
squat: 155lb 4x5
@end
```

A session with no name works the same way, which is what a single run or a bit of grease-the-groove
work becomes when it needs a rating:

```
@session
date: 2025-01-08
run: PT30M "easy pace"
srpe: 3 PT30M
@end
```

The rating is stored on the session itself (`sessions.srpe_rating`, `srpe_duration_seconds`,
`srpe_note`), so it is queryable directly:

```sql
SELECT date, srpe_rating, srpe_duration_seconds / 60 AS minutes FROM sessions
WHERE srpe_rating IS NOT NULL ORDER BY date
```

### `wendler531`

Generates a 4-week Wendler 5/3/1 cycle as planned sessions (`completed: false`).

```
ox> wendler531 -m squat:315,bench:225
ox> wendler531 -m deadlift:405 --unit kg --start-date 2026-03-01
ox> wendler531 -m squat:315 -f log.ox
```

| Param | Default | Options |
|---|---|---|
| `-m/--movements` | *required* | `name:max` pairs, comma-separated |
| `-u/--unit` | `lb` | `lb`, `kg` |
| `-d/--start-date` | today | `YYYY-MM-DD` |
| `-r/--rm` | `true` | `true`, `false` — tag sets with `^rm` |
| `-f/--file` | none | Append the cycle to this `.ox` file (created if missing). Relative paths are relative to the current directory; `~` is expanded |

### `formats`

Reads each session's `format:` line against the format vocabulary below, and lists every value in
your log with what it means. A value that doesn't fit the vocabulary still loads and stays as you
wrote it; `formats` only reports it.

```
ox> formats
ox> formats -o problems
ox> formats -o vocabulary
```

| Param | Default | Options |
|---|---|---|
| `-o/--output` | `formats` | `formats`, `problems`, `vocabulary` |

**Output modes:**

- **formats** — one row per unique `format:` value: how many sessions use it, what it means, and
  any problem. Most-used first.
- **problems** — the same, only values with a problem.
- **vocabulary** — the rules below.

**The vocabulary.** The whole value is one quoted string: a name, then its arguments. Durations are
ISO 8601 (`PT30S`, `PT2M`).

| Value | Meaning |
|---|---|
| `"emom [interval]"` | One set starts every `interval` (default `PT1M`), e.g. `"emom PT2M"`, `"emom PT30S"` |
| `"alt-emom [interval]"` | Like `emom`, rotating through the movements, one per interval |
| `"intervals <work>:<rest>"` | Fixed work and rest durations, e.g. `"intervals PT4M:PT3M"` |
| `"superset <n>-<n>-…"` | Movements grouped in the order listed, e.g. `"superset 2-3-2"` for 7 movements |
| `"pavel-sprints"` | 6 sprints of 8s work / 22s rest per set, 2 min walk between sets |
| `"ladder"` | Reps climb by one each round |
| `"circuit"` | One set of each movement in turn, repeated |

Leave `format:` out for straight sets. The format describes timing only: the number of rounds comes
from the sets, and the session's length from `srpe:`.

```
@session
date: 2026-10-21
name: run-intervals
format: "intervals PT1M:PT1M"
run-warmup: PT10M
run-interval: 3x1 PT1M "80% effort"
run-recovery: 3x1 PT1M "easy jog"
srpe: 3 PT16M
@end
```

A value is reported when it isn't quoted, uses an unknown name, or has the wrong arguments for its
name; a `superset` is also reported, with the dates, when its groups don't add up to a session's
movement lines.

```
ox> formats
  format           sessions   meaning                  problem
 ──────────────────────────────────────────────────────────────────────────────────────────────────
  "emom"           3          one set every PT1M
  "emom PT2M"      2          one set every PT2M
  "e2mom"          1                                   unknown format "e2mom"
  "superset 2-2"   1          movements grouped 2, 2   groups add up to 4, not the movement count
                                                       on 2026-01-10

4 row(s)
```

### `movements`

How often each movement is trained, lately against before: one row per movement with its training days in a short
and a long window, the last date it was trained, the days since, and its usual gap. It counts every completed
session, including single-line entries and entries with no sets (a note only, such as a BJJ class), and counts a
day once however many sessions hold the movement. Planned sessions (`completed: false`) and dates after today don't
count.

```
ox> movements
ox> movements -m squat-pistol,pullup-ring --short 2w
ox> movements -m 'tag:skill,swim*'
ox> movements --by group
ox> movements --sort last -n 8
ox> movements -o overdue
```

| Param | Default | Options |
|---|---|---|
| `-m/--movements` | the `watch` list, or every movement | Entries, comma-separated (below); replaces `watch` for this call |
| `--short` | `4w` | A window ending today: `30d`, `8w`, `6m`, `1y` or a date, as `--since` takes |
| `--long` | `6m` | The same |
| `--by` | `movement` | `movement`, `group` (one row per configured group) |
| `--sort` | `ratio` | `ratio`, `last`, `name`, `short`, `long` |
| `-n/--limit` | all | Keep the first N rows after sorting |
| `-o/--output` | `table` | `table`, `overdue` (below) |

**Columns:**

- **movement** (or **group**): the row's name.
- **days 4w**, **days 6m**: the days in each window with a completed session holding the movement. Each is headed
  with the window as given.
- **last**: the latest of those days. **since**: days from `last` to today.
- **usual gap**: the median of the days between consecutive training days over the whole log, not only the long
  window, so a habit you've stopped still shows its old rhythm. The median, so one layoff doesn't stretch it.
  Blank with fewer than three training days.

A movement defined with `@movement` but never trained shows with 0 days and blanks.

**Sort.** `ratio`, the default, puts first what was trained often before and rarely lately: days since divided by
the usual gap, largest first, so 144 days on a 3-day habit comes before 26 days on a 7-day habit. Rows with no
usual gap follow, oldest `last` first, then rows never trained. The ratio orders the rows and isn't shown.
`last` is oldest first; `name` is alphabetical; `short` and `long` are most days first. Ties sort by name.

**Overdue.** `-o overdue` lists what you were training regularly and have let lapse: trained in two weeks in a row
(Sunday to Saturday) within the last 3 months, and not in the last 2 weeks. A configured group counts as one, so
swapping a movement for a variation in the same group doesn't make it overdue. Each group has one row, and so does each
movement in no group. Overdue rows come first, longest since first; the rest follow, most recently trained first, and
what was never trained is left out. `-m` and `watch` pick movements, and one that's in a group shows as its group.
`--by`, `--sort`, `--short` and `--long` don't apply. In the TUI, `days 3m` is left out when the table doesn't fit.

```
ox> movements -o overdue
  movement      overdue   since   last         days 3m
 ──────────────────────────────────────────────────────
  run           yes       20      2026-10-11   2
  swing         yes       17      2026-10-14   2
  front-lever             3       2026-10-28   3
  squat                   13      2026-10-18   2

4 row(s)
```

**Entries.** Wherever `movements` takes a list of movements (`-m`, `watch`, a group), each entry is one of:

- `tag:<tag>`: the movements whose `@movement` definition holds that tag. A movement with no definition has no
  tags.
- a pattern holding `*`, `?` or `[`, matched against movement names: `swim*`, `front-lever-*`.
- a movement name.

The names an entry can match are every movement in a completed session plus every `@movement` definition. An entry
that matches nothing prints a warning above the table.

**Config.** Both keys are optional:

- `watch`: a list of entries, the rows shown by default. Without it, every movement shows.
- `groups`: a dict from a group name to a list of entries. With `--by group`, each group is one row, trained on a
  day when any of its movements was, and every column comes from those days. A movement may be in several groups.
  `watch` and `-m` don't apply to `--by group`.

```
@plugin "movements" "{
  'watch': ['tag:skill', 'swim*', 'sprint*'],
  'groups': {
    'front-lever': ['front-lever*'],
    'grip': ['tag:grip', 'wrist-sledge*'],
  },
}"
```

A config problem (not a dict, an unknown key, a key of the wrong type, an entry that matches nothing) prints a
warning above the table, and the table prints from the rest of the config.

```
ox> movements
  movement        days 4w   days 6m   last         since   usual gap
 ────────────────────────────────────────────────────────────────────
  oh-press-kb     0         0         2026-04-10   225     3
  deadlift        1         4         2026-10-26   26      7
  pullup-ring     4         4         2026-11-20   1       2
  bjj-skill       2         2         2026-11-17   4
  squat-zercher   0         0

5 row(s)
```

### `mix`

How the training in a window split across your categories: one row per category with the days, sessions and sRPE
load that went to it. It counts every completed session in the window, including single-line entries and entries
with no sets (a note only, such as a BJJ class). Planned sessions (`completed: false`) don't count. It reports the
mix and doesn't judge it: there is no target.

```
ox> mix
ox> mix --since 4w
ox> mix --since 2026-09-01 --until 2026-10-31
ox> mix -o waffle --latest 8w
```

| Param | Default | Options |
|---|---|---|
| `-s/--since` | `8w` | The window's start: `30d`, `8w`, `6m`, `1y` or a date |
| `--until` | none (no end) | The window's end, in the same forms |
| `--latest` | none | The window's length, ending at the newest completed session: `8w` |

**Columns:**

- **category**: the category, in config order, then `(uncategorized)` when something in the window is in no
  category, then `(total)`.
- **days**: the days in the window with a session holding the category.
- **sessions**: the sessions holding it. A session holds a category when one of its movements is in it, so a
  mixed session counts under each of its categories, and `days` and `sessions` don't add up to the total row.
- **AU**: the category's share of the sRPE load (`srpe:` rating × minutes), rounded. A session without `srpe:` adds
  none, so single-line entries show in `days` and `sessions` but not here.
- **AU %**: the category's share of the total AU, which does add up to 100 (give or take rounding). Blank when the
  window has no sRPE.

**Waffle.** `-o waffle` draws the sRPE load as 100 coloured squares, one per 1%, with a legend: largest share first,
`(uncategorized)` last. The shares are rounded so that they add up to 100. Work with no `srpe:` line has no load, so it
has no squares; the table still counts its days.

**Splitting a mixed session.** A session's AU is shared among its movement entries, each counting once: an `upper`
session with three skill entries and two strength entries gives 60% of its AU to skill and 40% to strength. An
entry whose movement is in two categories gives half to each. An entry in no category, or a session with no
movement entries at all, goes to `(uncategorized)`.

**Config.** `categories` is either a list of tags, each a category of the movements whose `@movement` definition
holds that tag:

```
@plugin "mix" "{
  'categories': ['strength', 'power', 'skill', 'conditioning', 'prehab', 'bjj'],
}"
```

or a dict from a category name to a list of entries, as `movements` takes them (a name, a pattern, `tag:<tag>`),
for when your categories don't line up with one tag each:

```
@plugin "mix" "{'categories': {'strength': ['tag:strength', 'tag:power'], 'bjj': ['bjj-*']}}"
```

Without `categories`, `mix` shows no rows and a warning saying to configure it. A config problem, an entry that
matches nothing, a movement in the window that is in no category, and one in more than one category each print a
warning above the table; the table prints from the rest.

```
ox> mix --since 2025-01-01
'kb-dh-swing' is in 2 categories: lower, conditioning
'kb-tgu' is in no category

  category          days   sessions   AU      AU %
 ───────────────────────────────────────────────────
  lower             17     17         4258    38.7
  upper             15     15         3422    31.1
  conditioning      18     18         2232    20.3
  power             8      8          562     5.1
  (uncategorized)   7      7          515     4.7
  (total)           39     39         10990   100.0

6 row(s)
```

### `progress`

What changed in your recent sessions, each against the previous session with the same name: the movements whose
sets changed, shown before and after in the log's notation, the movements added or dropped, and the sRPE. It
records the changes and doesn't judge them: no column says whether a change went up or down.

```
ox> progress
ox> progress --session upper-gymnastics --since 6m
ox> progress -n 10
```

| Param | Default | Options |
|---|---|---|
| `--session` | none (every name) | One session name, matched exactly (case included); quote a name with a space |
| `-n/--limit` | 5, or none with `--session` or a window | Keep the newest N sessions |
| `-s/--since` | none (no start) | The window's start: `30d`, `8w`, `6m`, `1y` or a date |
| `--until` | none (no end) | The window's end, in the same forms |
| `--latest` | none | The window's length, ending at the newest completed session: `8w` |

Only completed sessions with a `name:` are listed or compared. Single-line entries and other unnamed sessions have
nothing to compare with, and planned sessions (`completed: false`) are skipped, so a session is compared with the
last completed one of its name. The window limits which sessions are listed, not what they're compared with: the
previous session may fall before `--since`. With `--session`, a name that no completed session has prints a
warning.

**Columns:** one row per change, newest session first.

- **date**, **session**: on a session's first row only, so each session reads as a group.
- **movement**: the movement, or `(srpe)` for the session's sRPE; blank for a session's only row when nothing
  changed or it's the first session of its name.
- **change**: `<before> → <after>` for a changed movement (`60lb 3x5 → BW 3x10`), `added: <sets>` or
  `dropped: <sets>`, the same for sRPE (`6 PT45M → 7 PT50M`), `no changes`, or `first session`.

**What counts as a change.** A movement's sets are compared rep for rep, with their weight, duration and distance;
spelling doesn't matter (`5x5` and `5/5/5/5/5` are the same). Notes are never compared, nor are a session's
`note:`, `format:` or `srpe:` note. Movement entries with no sets (a note only, such as a BJJ technique line) are
left out, so their coming and going isn't reported. Entries pair by name in order: a second `squat` line in a
session pairs with the second `squat` line in the previous one, or shows as added.

```
ox> progress

  date         session          movement       change
 ────────────────────────────────────────────────────────────────────
  2025-02-28   Upper Heavy      pullup         25lb 5x3 → 25lb 4x4
                                (srpe)         8 PT1H → 8 PT55M
  2025-02-27   Lower Volume     burpee         added: BW 5x10
                                goblet-squat   dropped: 32kg 5x10
  2025-02-25   Upper KB         kb-oh-press    32kg 5x4 → 32kg 6x5
                                kb-snatch      24kg 6x6 → 32kg 5x5
                                pullup         BW 5x8 → 15lb 5x5
                                kb-tgu         24kg 4x1 → 32kg 4x1
                                (srpe)         6 PT45M → 7 PT50M
  2025-02-24   Lower Strength   squat          175lb 4x5 → 185lb 5x5
                                deadlift       205lb 3x5 → 225lb 4x3
                                (srpe)         6 PT50M → 7 PT55M
  2025-02-20   Light KB                        first session

13 row(s)
```

### `summary`

Where your training stands, at a glance: a few plugin commands' results in panels side by side. The REPL prints it
when it opens; type `summary` to see it again.

```
ox> summary   # with 'panels': ['progress -n 2', 'movements -n 4'], on examples/advanced.ox
╭────────────────────────── progress -n 2 ───────────────────────────╮ ╭─────────────────────────── movements -n 4 ────────────────────────────╮
│                                                                    │ │                                                                       │
│   date         session        movement       change                │ │   movement       days 4w   days 6m   last         since   usual gap   │
│  ────────────────────────────────────────────────────────────────  │ │  ───────────────────────────────────────────────────────────────────  │
│   2025-02-28   Upper Heavy    pullup         25lb 5x3 → 25lb 4x4   │ │   squat          0         0         2025-02-27   636     3           │
│                               (srpe)         8 PT1H → 8 PT55M      │ │   pullup         0         0         2025-02-28   635     3.5         │
│   2025-02-27   Lower Volume   burpee         added: BW 5x10        │ │   goblet-squat   0         0         2025-02-24   639     4           │
│                               goblet-squat   dropped: 32kg 5x10    │ │   kb-oh-press    0         0         2025-02-28   635     4           │
│                                                                    │ │                                                                       │
╰────────────────────────────────────────────────────────────────────╯ ╰───────────────────────────────────────────────────────────────────────╯
```

Each panel is a plugin command, written as you'd type it at the prompt, and titled with it. With no config, the
panels are:

```
srpe -o load
progress -n 3
movements -n 8
mix
weighin -o stats
```

A default panel with nothing to show is left out, so a log with no sRPE, no weigh-ins or no `mix` categories
doesn't open on empty boxes. Choose your own panels, in order, with a config:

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

| Key | Default | Meaning |
|---|---|---|
| `enabled` | `True` | `False`: nothing at startup; `summary` still prints |
| `panels` | the list above | Commands, one per panel, or pairs of them (below). `[]`: nothing at startup, and `summary` prints `No panels.` |

**In the TUI.** [`ox tui`](cli-reference.md#tui) shows the same `panels`, each as a small box with a brief, and the
selected one in full. An item may be a pair of commands: the TUI shows the second below the first, and `summary` shows
only the first.

```
@plugin "summary" "{'panels': [['srpe -o load', 'srpe -o plot --latest 6m'], 'movements -o overdue']}"
```

With no `panels`, the TUI has its own defaults, less any with nothing to show:

| Panel | Command | Below it |
|---|---|---|
| Load | `srpe -o load` | `srpe -o plot --latest 6m` |
| Movements | `movements -o overdue` | |
| Mix | `mix --latest 8w` | `mix -o waffle --latest 8w` |
| Weight | `weighin -o stats --latest 3m` | `weighin -o plot --latest 6m` |

The TUI runs every panel's command when it opens, each time the log changes, and when a resize changes the plots' width.
So don't use a command that writes a file as a panel (`wendler531` with `--file`): it would write again each time, and
one that writes to the log would reload without end.

Any plugin can be a panel, your own included, except `summary` itself and a plugin that returns panels. REPL
commands such as `query` aren't plugins, so they can't be panels.

- **A panel you chose that has nothing to show** says `no data`.
- **A panel that fails** shows its error in red in its place (`unknown plugin: bogus`, `Unknown flag: --nope`,
  `error: RuntimeError: boom`), and the other panels and the REPL carry on.
- **A table's warnings** are counted under it (`2 warnings: run 'mix' to see them`); run the command to read them.
- **A bad config** (an unknown key, `enabled` that isn't `True` or `False`, an item in `panels` that isn't a
  command) prints a warning starting `summary config:`, and that part falls back to its default. A config that
  doesn't parse leaves `summary` unconfigured, so the default panels show.

Panels go left to right and wrap to a new row when the next one doesn't fit the terminal. Tables in a panel drop the
`N row(s)` line. `ox lift.ox summary` prints it from the shell, and `reload` and `add` don't reprint it.

## Loading Plugins

Plugins come from two sources:

1. **Built-ins** — shipped with ox (`volume`, `e1rm`, `weighin`, `wendler531`, `srpe`, `formats`, `movements`, `mix`,
   `progress`, `summary`)
2. **`@plugin` directives** — Python files referenced from your `.ox` log

To load a custom plugin, add an `@plugin` directive to your log file. A path ending in `.py` loads that file,
resolved relative to the `.ox` file that contains the directive:

```
@plugin "plugins/my_plugin.py"
@plugin "../shared/team_plugin.py"
```

Plugins loaded via `@plugin` override built-ins with the same name. When two plugin files register the same name, the
first one counts, in load order: a file's own directives, then each `@include`d file's.

A plugin file that's missing, raises an error or doesn't register one plugin is left out, and the rest of the log
loads. `ox lint` lists it at its `@plugin` line, with the reason:

```
/home/me/logs/training.ox:3:1: can't load plugin /home/me/logs/plugins/my_plugin.py: NameError: name 'x' is not defined (line 12)
```

## Configuring a Plugin

A plugin can take settings from your log. Put a config after the plugin's name, or after the path that loads its
file:

```
@plugin "movements" "{'watch': ['tag:skill']}"
@plugin "mix" "{
  'categories': ['strength', 'conditioning', 'skill'],
}"
@plugin "summary" "{'panels': ['srpe -o load', 'progress -n 3']}"
@plugin "plugins/my_plugin.py" "{'unit': 'kg'}"
```

A built-in has no file, so it is configured by name. A user plugin can be configured either way; the name is the
one its `register()` gives.

The config is a Python literal (a dict, list, string, number, `True`/`False`/`None`) inside double quotes:

- It may span lines, and may hold comments (`#`) and blank lines.
- It can't contain `"`: write strings inside it with single quotes.
- Names, calls and arithmetic aren't literals, so `{'start': today()}` is rejected.
- What the keys mean is up to the plugin; its own docs list them.

If a plugin is configured more than once, the first config wins, in load order: a file's own directives, then each
`@include`d file's.

`ox lint` lists as errors the later configs, a config that doesn't parse, one for a name that no plugin has, and
`@plugin "<name>"` with no config. The log still loads, without that config.

A plugin reads its config with `ctx.log.plugin_config(name)`, which returns the parsed value, or `None` when the log
doesn't configure that plugin:

```python
def my_plugin(ctx: PluginContext):
    config = ctx.log.plugin_config("my_plugin") or {}
    unit = config.get("unit", "kg")
    ...
```

### Reserved names

Avoid naming a plugin the same as a built-in REPL command (`query`, `tables`, `reload`, `lint`, `plugins`, `help`, `exit`, `quit`) — built-ins win the name lookup and the plugin will be unreachable.

## Writing a Plugin

Export a `register()` function returning the plugin's descriptor, a dict. A file registers one plugin. (A list
holding one descriptor also works; a file whose `register()` returns several isn't loaded, and `ox lint` says so.)
Each plugin function receives a `PluginContext` as its first argument and returns a `TableResult`, `TextResult`,
`PlotResult` or `PanelsResult`. A `TableResult` may carry `warnings`, a tuple of strings, each printed in yellow above
the table.

A `TableResult`, `TextResult` or `PlotResult` may carry a `brief`, a tuple of at most two plain strings: what the TUI
shows of the result in its small panel, such as `brief=("520 last 7 days", "500 8-week average")`. Don't fit it to a
width. A lone line that's too long breaks after a comma, and items that still don't fit are left out with a ` …`.
Without a brief, the panel shows a table's first two rows, or the first two lines that aren't blank.

A `TableResult` may also name `spare` columns, such as `spare=("count",)`: the TUI leaves them out, the last one first,
when the table is too wide for the space it has. The CLI always prints every column.

A `PanelsResult` is several results side by side, as `summary` shows them. Each `Panel` has a title and either a
`result` (a table, text or plot; not another `PanelsResult`) or a one-line `error`; a panel with neither shows
`no data`. Its `warnings` print above the panels:

```python
from ox.plugins import Panel, PanelsResult

return PanelsResult(
    (Panel("squat", squat_table), Panel("bench", error="no bench sessions")),
    warnings=("...",),
)
```

```python
from ox.plugins import PluginContext, TableResult, TextResult, PlotResult

def my_plugin(ctx: PluginContext, movement: str, unit: str = "lb"):
    """ctx.db is a sqlite3.Connection; ctx.log is the parsed TrainingLog."""
    rows = ctx.db.execute(
        "SELECT date, SUM(reps) FROM training WHERE movement_name = ? GROUP BY date",
        (movement,),
    ).fetchall()
    return TableResult(["date", "total_reps"], rows)

    # A table may carry warnings, printed in yellow above it:
    # return TableResult(columns, rows, warnings=("'x' matches no movement",))

    # Or return TextResult("generated .ox content")
    # Or return PlotResult(["line1", "line2", ...]); a line may be a rich.text.Text, for colour

def register():
    return {
        "name": "my-plugin",
        "fn": my_plugin,
        "description": "Total reps per day",
        "params": [
            {"name": "movement", "type": str, "required": True, "short": "m"},
            {"name": "unit", "type": str, "required": False, "default": "lb", "short": "u"},
        ],
    }
```

### Descriptor fields

**Plugin:**

| Field | Required | Description |
|---|---|---|
| `name` | yes | CLI name |
| `fn` | yes | Callable (receives `PluginContext` + params) |
| `description` | yes | Short description |
| `params` | yes | Parameter descriptors |

**Parameter:**

| Field | Required | Description |
|---|---|---|
| `name` | yes | Python identifier, passed to `fn` as a keyword argument. The long flag is the name with `_` → `-` |
| `type` | yes | Python type (`str`, `int`, etc.) |
| `required` | yes | Whether required |
| `default` | no | Default value |
| `short` | no | Single-char short flag |

A multi-word param named `start_date` is passed as `--start-date`; `--start_date` is rejected.

A param named `movement` or `movements` gets movement-name completion in the REPL: pressing Tab
after its flag offers movement names from the log (for `movements`, per comma-separated item).

### Helpers

`ox.sql_utils` has helpers for building plugin SQL and for taking a time window the way the builtins do.

```python
from ox.sql_utils import (
    LATEST_PARAM, SINCE_PARAM, UNTIL_PARAM, old_data_warning, time_bin_expr, time_window, weight_sql_expr
)
```

`weight_sql_expr` and `time_bin_expr` each return a SQL expression as a string, to put in your query with an
f-string.

**`weight_sql_expr(magnitude_col, unit_col, target_unit)`** converts a weight column to
`target_unit`. `magnitude_col` and `unit_col` name the columns holding the number and its unit (in
the `training` view, `weight_magnitude` and `weight_unit`). `target_unit` is any Pint mass unit:
`"kg"`, `"lb"`, `"pound"`, `"oz"`. The units the database stores, `kilogram` and `pound`, are
converted; a value stored in any other unit passes through unconverted. A `target_unit` Pint doesn't
know raises `ValueError`, and one that isn't a mass (`"meter"`) raises Pint's `DimensionalityError`.

**`time_bin_expr(bin, col="date")`** groups a date column into periods. `bin` is one of `daily`
(`2025-01-08`), `weekly` (the date of that week's Sunday), `weekly-num` (`2025-W01`) or `monthly`
(`2025-01`); any other name raises `ValueError`. `col` names the date column.

**`time_window(since=None, until=None, today=None, latest=None, newest=None)`** turns the flags' values into
a `Window`, with the spellings and boundaries the builtins use (see "Built-in Plugins"): a count and unit counted back from `today`
(default: today's date), or a `YYYY-MM-DD` date; months and years clamp to the end of a shorter month. A value
that isn't one of those, or a start after the end, raises `ValueError`, which the REPL prints like a bad flag.
Call it first in your plugin, so a bad value fails before any work. For `--latest`, pass its value as `latest` and the
date of your newest data as `newest`, a `date` no later than today; with no `newest` it counts back from today.

**`old_data_warning(latest, newest, today, noun)`** returns the line a table should carry in its `warnings` when a
`--latest` window shows old data, or `None` when it doesn't. `noun` is what the data is, such as `"sessions"`.

**`Window`** has `start` and `end` (`datetime.date`, inclusive; `None` is unbounded) and two methods:
`contains(d)` takes a `date` or an ISO date string, for filtering rows in Python; `sql(col="date")` returns a
`(clause, params)` pair for a `WHERE`, such as `("date >= ? AND date <= ?", ("2026-01-01", "2026-03-31"))`, or
`("1 = 1", ())` with neither bound. `col` is put in the clause as written.

**`SINCE_PARAM`**, **`UNTIL_PARAM`** and **`LATEST_PARAM`** are the param descriptors for `-s/--since`, `--until` and
`--latest`. Add them to your `params` and take `since=None, until=None, latest=None`; the values reach your function as
strings, for `time_window`.

**`ox.plot`** draws the builtins' plots: `scatter`, `multi_series` and `bar` each return lines for a `PlotResult`.
They're 60 columns wide unless you pass `width`. The TUI draws them narrower on a small terminal, which works only for a plot
that doesn't pass one.

Weekly tonnage across all movements, in a unit you choose, over an optional window:

```python
from ox.plugins import PluginContext, TableResult
from ox.sql_utils import SINCE_PARAM, UNTIL_PARAM, time_bin_expr, time_window, weight_sql_expr


def tonnage(ctx: PluginContext, unit: str = "kg", bin: str = "weekly", since=None, until=None):
    span_clause, span_params = time_window(since, until).sql("date")
    period = time_bin_expr(bin, "date")
    weight = weight_sql_expr("weight_magnitude", "weight_unit", unit)
    rows = ctx.db.execute(
        f"""
        SELECT {period} AS period, ROUND(SUM(reps * {weight}), 1)
        FROM training
        WHERE weight_magnitude IS NOT NULL AND {span_clause}
        GROUP BY period
        ORDER BY period
        """,
        span_params,
    ).fetchall()
    return TableResult(["period", f"tonnage ({unit})"], rows)


def register():
    return {
        "name": "tonnage",
        "fn": tonnage,
        "description": "Total weight lifted per period",
        "params": [
            {"name": "unit", "type": str, "required": False, "default": "kg", "short": "u"},
            {"name": "bin", "type": str, "required": False, "default": "weekly", "short": "b"},
            SINCE_PARAM,
            UNTIL_PARAM,
        ],
    }
```
