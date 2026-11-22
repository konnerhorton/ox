# srpe-load: where this week's training load stands

## Intent

### Goal
A new output of the `srpe` builtin, `srpe -o load`, prints where training load stands today in one short table:
the rolling 7-day AU, the current calendar week so far and projected to a full week, against the recent weekly
average and the range of full weeks since sRPE began. It is small enough to be a `repl-summary` panel.

```
ox> srpe -o load
```

### Why
- It is the load panel of `repl-summary` (decision 8) and the next unit in that unit's order (decision 13). It is
  also worth running by hand: "is this a normal week?" today means reading `srpe` weekly rows or `-o acwr` and doing
  the arithmetic.
- Evidence from the author's log (152 sRPE sessions, 2026-04-01 to 2026-11-20; 32 full Mon–Sun weeks):
  - **A raw week-to-date total misleads early in the week**, and so does scaling it linearly (× 7 / days elapsed).
    Load is uneven across the week: Mon–Sun shares are 18 / 21 / 11 / 23 / 18 / 4 / 6 %, so 91% of a week is done
    by the end of Friday. Projected from the days so far, the median error against the week's real total is:

    | through | Mon | Tue | Wed | Thu | Fri | Sat |
    |---|---|---|---|---|---|---|
    | linear (× 7 / days) | 36% | 27% | 14% | 16% | 20% | 17% |
    | by the log's own weekday shares | 38% | 11% | 14% | 10% | 10% | 6% |

    Linear overshoots late in the week, because the weekend is light. Monday is too early either way.
  - **The range since sRPE began includes a layoff.** Weekly AU runs 0–1624 (median 862), but 8 of the 32 weeks
    are 0 and the monthly average of weekly AU fell to 234, 38 and 370 over June–August. A range that includes
    those says little about a normal week.
  - The rolling 7-day total is already computed: it is `-o acwr`'s `acute_AU`, and its `chronic_AU` is a 28-day
    weekly rate.

### Constraints
- **Records, never prescribes** (SPEC "Non-Goals"). The output shows numbers and their comparison, no verdict or
  zone: unlike `-o acwr`, no "sweet spot" or "danger".
- **Time windows** (SPEC "Plugins"): `srpe` already takes `--since` and `--until`; `-o load` must give them a
  meaning or reject them, not ignore them silently.
- **Fits a panel.** A handful of rows and at most three columns, readable in a third of a terminal width.
- No new dependencies; computed in Python from the sessions table, as the other outputs are.

### Out of scope
- The other `repl-summary` panels and the summary itself.
- Changing the existing outputs (`table`, `plot`, `acwr`, `monotony`, `strain`), except for the week start and
  planned sessions (decisions 5–6).
- Load from sessions without `srpe:` (single-line entries). `mix` counts those as days and sessions; here load
  means sRPE AU only.
- Comparing this week with the same weekday of earlier weeks (`repl-summary` decision 8 rules it out).

### SPEC sections touched
- "Plugins": none changed; `--until` as an as-of date (decision 4) follows "the window limits what's shown, not
  what's computed". The Sunday week start (decision 5) is specific to `srpe` until TODO #19 makes it a setting.
- "Non-Goals": "Not a workout planner or coach" binds the output (no zones).
- `docs/plugins.md` `srpe` section: the new output mode, Sunday weeks, planned sessions. `CHANGELOG.md` Unreleased,
  including the changed week start (weekly rows move by a day). `STATUS.md`: Next becomes
  `progress`.

### Decisions (intent review, 2026-11-22)
1. **The projection uses the log's usual share for the weekday.** The projected week is the week so far divided by
   the share of a full week's AU the log usually has done by that weekday, from the full weeks in the window. About
   half the error of a linear projection from the second day on (evidence above). It reads past weeks by weekday but
   compares no weekday with another, so it stays within `repl-summary` decision 8. A linear projection (× 7 / days)
   was rejected: it overshoots late in the week. On a week's first day the projection is marked as early.
2. **The recent average is the last 8 full weeks,** `mix`'s default window. Chosen over 4 weeks (`-o acwr`'s chronic
   window), which follows a single odd week too closely.
3. **The range counts every full week in the window,** empty ones included. The first months of sRPE were
   inconsistent, and `--since` is the way to leave them out, rather than a rule that drops weeks.
4. **Today is the as-of date; `--until` moves it.** The current week is today's week, even when nothing has been
   logged since (a week with no training shows 0 so far, not last week's numbers). `--until 2026-10-15` shows the
   table as it stood that day, which also makes it testable. `--since` limits the weeks that feed the weekday
   shares, the average and the range.
5. **Weeks run Sunday–Saturday, in every `srpe` output:** the `weekly` and `weekly-num` bins, `monotony`, `strain` and
   `-o load`. This changes the existing outputs, which use ISO weeks (Monday–Sunday). A setting for the week start
   is TODO #19. The weekday shares above are the same whichever day starts the week; the projection errors were
   measured on Monday-start weeks, and the spec recomputes them for Sunday-start ones.
6. **Planned sessions don't count, in any `srpe` output,** and `srpe` warns when the log has `srpe:` lines on
   planned sessions (`completed: false`): a planned session's rating is a guess, not load. An `X` rating for
   planned sessions is TODO #20.

### Open questions (🟡 Proposed)
1. 🟡 **Shape: rows `last 7 days`, `this week so far`, `this week, projected`, `8-week average`, `full weeks`**,
   columns `measure`, `AU`, `note` (e.g. "Thu, 5 of 7 days", "median 862"). To settle against real output, in the
   spec.

## Spec

### Evidence, recomputed for Sunday weeks
Same log, weeks Sunday–Saturday (decision 5), 2026-04-01 to 2026-11-20. The share of a full week's AU usually done
by the end of each day, Sun to Sat, is 5 / 23 / 45 / 56 / 78 / 96 / 100 %. The median error of each projection
against the week's real total:

| through | Sun | Mon | Tue | Wed | Thu | Fri |
|---|---|---|---|---|---|---|
| linear (× 7 / days) | 100% | 34% | 16% | 17% | 15% | 17% |
| by the log's weekday shares | 100% | 43% | 19% | 16% | 9% | 4% |

The shares beat linear from Wednesday on and lose a little on Monday and Tuesday. Sunday says nothing either way
(little training is done then). Decision 1 holds; decision 3 below replaces its "marked as early on the first day"
with a rule that depends on the log, not on the weekday.

### Changes
- **`src/ox/builtins/srpe.py`:**
  - `-o load`: a new output (decisions 1–8 below). `srpe_report` gains `today: date | None = None`, which is not a
    param: tests pass it, as with `mix` and `movements`. It goes to `time_window(since, until, today)` and is the
    default as-of date.
  - Weeks start on Sunday in every output (intent decision 5): the `weekly` bin's period is the week's Sunday,
    `weekly-num` uses `%Y-W%U` (Sunday-based week numbers) instead of `%W`, and `monotony` and `strain` bucket
    Sunday–Saturday.
  - Only completed sessions count, in every output (intent decision 6); the warning of decision 9.
- **`tests/test_srpe.py`:** the new tests below; the existing weekly assertions follow the Sunday week.
- **`docs/plugins.md`** `srpe` section: `load` in the output table and modes, weeks Sunday–Saturday, planned
  sessions not counted, an `-o load` example and what `--since`/`--until` do to it.
- **`CHANGELOG.md`** Unreleased: `srpe -o load`; under changes, weekly `srpe` rows, `monotony` and `strain` now run
  Sunday–Saturday (a weekly row's date moves back a day); `srpe` no longer counts planned sessions, and warns about
  `srpe:` lines on them.
- **`STATUS.md`:** Next becomes `progress`; the Done "Data and analysis" bullet mentions `srpe`'s load output.
- **`SPEC.md`:** unchanged.

### Decisions
Intent decisions 1–6 hold; these make them exact. "AU" is a completed session's rating × duration in minutes;
a day's AU is the sum over its sessions.

1. **The as-of date `D`** is `--until`'s date, or today. Only sessions on or before `D` count. A week is Sunday to
   Saturday; the current week starts on the Sunday `W0` on or before `D`, and `D` is its day `k` (Sunday is 1,
   Saturday 7).
2. **Full weeks** are the weeks from Sunday to Saturday that lie wholly in `[S, W0 − 1 day]`, where `S` is
   `--since`'s date, or the first completed session with `srpe:` on or before `D`. A full week with no AU counts,
   as 0 (intent decision 3). `--since` doesn't affect the last 7 days or the current week.
3. **The usual share by day `k`** is, over all full weeks, the AU on their first `k` days divided by their total AU
   (pooled, so a heavy week weighs more than a light one). The projection is the week so far divided by that
   share. It is left blank, with a note, when the share is under 25% (the log usually has less than a quarter of
   its week done by then: in the author's log, Sunday and Monday, where the error is 43% or more), or when the full
   weeks hold no AU. On day 7 the share is 100% and the projection equals the week so far.
4. **The 8-week average** is the mean AU of the last 8 full weeks, or of all of them when there are fewer, with
   the count in the note.
5. **The median week** is the median AU of all full weeks, with their count, first Sunday and range in the note.
6. **Rows and columns** (intent open question 1; the notes shortened in the test step, 2026-11-22, so the table
   fits a third of a terminal: about 53 columns on the author's log).
   Columns `measure`, `AU`, `note`; AU rounded to a whole number with `round`; a blank AU is `None`:

   | measure | AU | note |
   |---|---|---|
   | `last 7 days` | AU from `D − 6` to `D` | `from <D−6>` |
   | `this week so far` | AU from `W0` to `D` | `Sun–<day>, day k of 7`; on a Sunday `Sun, day 1 of 7` |
   | `this week, projected` | decision 3 | `<share>% by <day>, usually`, or `too early: <share>% by <day>`, or `nothing to compare` |
   | `8-week average` | decision 4 | `range <min>–<max>`, or `<n> weeks, <min>–<max>` when n < 8 |
   | `median week` | decision 5 | `<n> weeks, <min>–<max>` |

   `<day>` is the three-letter weekday of `D`; `<share>` is the share × 100, rounded; `1 week`, not `1 weeks`.
   With no full weeks, the last three rows have a blank AU and the note `none since <S>`.
7. **No data:** with no completed session with `srpe:` on or before `D`, the table has the columns and no rows
   (as the other outputs do when empty).
8. **`--bin` is ignored** by `-o load`, as it is by `acwr`, `monotony` and `strain`. `--since` after `--until`
   fails as `time_window` already makes it.
9. **The planned-session warning,** on every table output (`table`, `acwr`, `monotony`, `strain`, `load`),
   empty tables included, whatever the window: `1 planned session has an srpe: line and isn't counted: <date>`,
   or `<n> planned sessions have an srpe: line and aren't counted: <date>, <date>, <date>`, earliest first, the
   first three dates and then `…` if there are more. A plot has no warnings
   (`PlotResult` carries none), so `-o plot` only leaves them out, rather than adding warnings to
   `PlotResult` in this unit (TODO #21).

### Golden values
Fixture `load_log`, AU worked by hand (rating × minutes):

| week (Sun) | sessions | week AU |
|---|---|---|
| 2025-02-02 | Mon 02-03 5 × PT40M = 200; Wed 02-05 5 × PT60M = 300; Fri 02-07 5 × PT20M = 100 | 600 |
| 2025-02-09 | Mon 02-10 5 × PT60M = 300; Thu 02-13 10 × PT60M = 600 | 900 |
| 2025-02-16 | Thu 02-20 4 × PT75M = 300 | 300 |
| 2025-02-23 (current) | Mon 02-24 5 × PT60M = 300; Tue 02-25 4 × PT50M = 200; Wed 02-26 6 × PT50M = 300 | |

plus a planned session (`completed: false`) on 2025-02-27 with `srpe: 5 PT60M`.

Each case passes `today` and, where shown, `since`/`until`. A blank AU is `None`.

- **G1: as of Tue 2025-02-25, `--since 2025-02-02`.** `D` = 02-25, `W0` = 02-23, `k` = 3. Full weeks: 02-02 (600),
  02-09 (900), 02-16 (300). AU by Tue in them: 200 + 300 + 0 = 500 of 1800, a share of 27.8%.
  - `last 7 days` 800 (02-20 300, 02-24 300, 02-25 200; 02-26 is after `D`), `from 2025-02-19`
  - `this week so far` 500, `Sun–Tue, day 3 of 7`
  - `this week, projected` 500 / (500 / 1800) = 1800, `28% by Tue, usually`
  - `8-week average` (600 + 900 + 300) / 3 = 600, `3 weeks, 300–900`
  - `median week` 600, `3 weeks, 300–900`
- **G2: as of 2025-02-25, no `--since`.** `S` is the first session, Mon 02-03, so the week of 02-02 isn't full:
  full weeks 02-09 (900) and 02-16 (300). Share by Tue 300 / 1200 = 25%, exactly the threshold, so shown.
  - `this week, projected` 500 / 0.25 = 2000, `25% by Tue, usually`
  - `8-week average` 600, `2 weeks, 300–900`; `median week` 600, `2 weeks, 300–900`
- **G3: as of Mon 2025-02-24, `--since 2025-02-02`.** `k` = 2; share by Mon 500 / 1800.
  - `last 7 days` 600 (02-20, 02-24); `this week so far` 300, `Sun–Mon, day 2 of 7`
  - `this week, projected` 300 / (500 / 1800) = 1080, `28% by Mon, usually`
- **G4: as of Sun 2025-02-23, `--since 2025-02-02`.** `k` = 1; share by Sun 0 / 1800.
  - `last 7 days` 300 (02-20); `this week so far` 0, `Sun, day 1 of 7`
  - `this week, projected` blank, `too early: 0% by Sun`
- **G5: as of 2025-02-25, `--since 2025-02-17`.** No week lies wholly in [02-17, 02-22].
  - `last 7 days` 800 and `this week so far` 500, as G1 (`--since` doesn't affect them)
  - the last three rows blank, each `none since 2025-02-17`
- **G6: as of Sat 2025-03-01, `--since 2025-02-02`.** `k` = 7, share 100%.
  - `this week so far` 300 + 200 + 300 = 800 (the planned 02-27 session doesn't count), `Sun–Sat, day 7 of 7`
  - `this week, projected` 800, `100% by Sat, usually`
- **G7: as of 2025-02-01.** No session on or before `D`: columns, no rows, and the planned-session warning.
- **G8: the 8-week cap.** Fixture `ten_weeks`: one session each Wednesday from 2025-01-08 to 2025-03-12, rating
  1, 2, …, 10 with PT100M, so the weeks from Sun 2025-01-05 hold 100, 200, …, 1000 AU. As of Wed 2025-03-19 with
  `--since 2025-01-05`: `k` = 4, the current week is empty.
  - `this week so far` 0; `this week, projected` 0, `100% by Wed, usually`
  - `8-week average` mean(300…1000) = 650, `range 300–1000`
  - `median week` (500 + 600) / 2 = 550, `10 weeks, 100–1000`
- **G9: Sunday weeks in the other outputs.** On `srpe_session_log_content` (Mon 03-10 4 × PT30M = 120, Wed 03-12
  7 × PT45M = 315, Mon 03-17 5 × PT30M = 150), `-b weekly` gives `("2025-03-09", 2, 435.0, 217.5, 315.0)` and
  `("2025-03-16", 1, 150.0, 150.0, 150.0)`; `monotony` and `strain` weeks are `2025-03-09` and `2025-03-16`. A
  session on Sun 2025-03-16 is in the week `2025-03-16`. `weekly-num` puts Sat 2025-03-15 in `2025-W10` and Sun
  2025-03-16 in `2025-W11`.
- **G10: planned sessions.** On `load_log`, `-b monthly` gives February 2025 as 9 sessions, 2600 AU (the planned
  session's 300 left out). Every table output's warnings are
  `("1 planned session has an srpe: line and isn't counted: 2025-02-27",)`. With four planned sessions:
  `4 planned sessions have an srpe: line and aren't counted: <d1>, <d2>, <d3>, …`, earliest first.

### Acceptance criteria
1. `srpe -o load` returns a `TableResult` with columns `measure`, `AU`, `note` and the five rows of decision 6, in
   that order, with the values and notes of G1. (`test_load_g1`)
2. With no `--since`, the full weeks start at the first Sunday on or after the first session (G2).
   (`test_load_default_start`)
3. The projection is shown at a share of exactly 25% (G2) and blank under it (G4). (`test_load_threshold`)
4. The as-of date is `--until` or today; sessions after it don't count (G1, G3). (`test_load_as_of`)
5. `--since` limits only the full weeks; with none, the last three rows read `none since <S>` (G5).
   (`test_load_since`)
6. On a week's last day the projection equals the week so far (G6). (`test_load_saturday`)
7. With no data on or before the as-of date, the table has no rows (G7). (`test_load_empty`)
8. The 8-week average uses only the last 8 full weeks; the median week uses all (G8). (`test_load_eight_weeks`)
9. `weekly`, `weekly-num`, `monotony` and `strain` use Sunday–Saturday weeks (G9). (`test_weekly_starts_sunday`,
   `test_weekly_num_sunday`, `test_monotony_strain_sunday_weeks`)
10. No output counts a planned session, and every table output carries the warning of decision 9, singular and
    plural (G10). (`test_planned_not_counted`, `test_planned_warning`)
11. The existing `srpe` tests pass, with only their weekly expectations moved to Sunday weeks.
12. `docs/plugins.md` documents `-o load`, Sunday weeks and planned sessions; `CHANGELOG.md` has the entries listed
    under "Changes".
13. Checked by eye in the test step: `srpe -o load` on the author's log reads well at a third of a terminal width
    (decision 6).

## Plan

Four build commits. Steps 1–2 on Sonnet, then a new session for steps 3–4 on Opus. Each commit passes
`uv run pytest` and `uv run ruff check src/ tests/`. All code is in `src/ox/builtins/srpe.py`; all new tests are in
`tests/test_srpe.py` unless named otherwise.

### 1. `srpe-load: count completed sessions only, warn about planned` (Sonnet)
- `_extract_srpe_data`: add `AND completed = 1` to its query.
- New `_planned_warning(db) -> tuple[str, ...]`: the planned sessions with `srpe:` (whole log, earliest first),
  worded as spec decision 9; `()` when there are none.
- `srpe_report`: every `TableResult` it returns, empty ones included, carries those warnings (build the result,
  then `dataclasses.replace(result, warnings=...)` at a single return point, or pass them in each branch). Plot
  results are unchanged.
- Tests: the `load_log` fixture (golden values table, with the planned 02-27 session) and a four-planned-session
  log. `test_planned_not_counted` (G10's monthly row; and `acwr`, `monotony`, `strain` totals don't include
  the 300), `test_planned_warning` (singular on every table output, the empty one too; plural with `…`; plot
  has none). AC 10.

### 2. `srpe-load: start weeks on Sunday` (Sonnet)
- New `_week_start(d: date) -> date`: the Sunday on or before `d` (`d - timedelta(days=(d.weekday() + 1) % 7)`).
- `_compute_period`: `weekly` returns `_week_start(d)`; `weekly-num` uses `%Y-W%U`.
- `_weekly_daily_buckets`: keys weeks by `_week_start`.
- Docstrings that say Mon–Sun now say Sun–Sat.
- Tests: `test_weekly_starts_sunday`, `test_weekly_num_sunday`, `test_monotony_strain_sunday_weeks` (G9).
  `tests/test_time_windows.py`: in `test_srpe_table_partial_first_bin` and
  `test_srpe_weekly_outputs_partial_first_week`, the week label `2025-01-13` becomes `2025-01-12`. `advanced.ox`
  has no Sunday sessions, so its weekly groups and their numbers don't change; if one does, stop and check it by
  hand against the file, don't take the new value from the code. AC 9, 11.

### 3. `srpe-load: add the load output` (Opus)
- New `_load_report(data, as_of: date, since: date | None) -> TableResult`, data as from `_extract_srpe_data`,
  implementing spec decisions 1–7: daily AU, `W0 = _week_start(as_of)`, `k`, the full weeks in `[S, W0 − 1]`, the
  pooled share, the 25% threshold, the 8-week average and the median week (`statistics.median`), the notes.
  Small helpers for the full weeks and the notes if it reads better; no new module.
- `srpe_report`: `"load"` in `_valid_outputs`; a `today: date | None = None` keyword, passed to
  `time_window(since, until, today)`; for `load`, `as_of = span.end or today or date.today()` and
  `since = span.start`. The docstring and the module's usage list name `-o load`.
- Tests: the `ten_weeks` fixture; `test_load_g1`, `test_load_default_start`, `test_load_threshold`,
  `test_load_as_of`, `test_load_since`, `test_load_saturday`, `test_load_empty`, `test_load_eight_weeks`, each
  asserting the rows of its golden case exactly. `test_load_as_of` runs G1 both through `today` and through
  `--until 2025-02-25` with a later `today`. AC 1–8.

### 4. `srpe-load: document the load output, close out` (Opus)
- `docs/plugins.md` `srpe` section: `ox> srpe -o load` and `srpe -o load --since 2026-09-01` in the examples;
  `load` in the param table; a **load** entry under output modes (the five rows, how the projection works and
  when it's blank, what `--since` and `--until` do to it); a line that weeks run Sunday–Saturday; one that planned
  sessions don't count and warn.
- `CHANGELOG.md` Unreleased: the entries listed under spec "Changes".
- `STATUS.md`: Next becomes `progress`; the Done "Data and analysis" bullet mentions `srpe`'s load output.
- Test step: run `srpe -o load` on the author's log by script (CLAUDE.md: `ox.cli.load_log`, then the plugin
  function) and show it to the user rendered at about a third of a terminal width, to settle spec decision 6
  (AC 13). A change to rows or notes goes in this commit, with the spec and tests updated to match.
- Report each acceptance criterion as met or not.

### Notes for the build
- The shared SQL bins in `ox.sql_utils.TIME_BINS` already put `weekly` on Sunday (`%w`), which `volume` and
  `e1rm` use, so this unit makes `srpe` agree with them. Their `weekly-num` is still Monday-based (`%W`); that is
  outside this unit and isn't changed here; it is in TODO #19.

### Notes from the build
- Step 2: `tests/test_time_windows.py::test_srpe_plot_window` also names weekly labels; they moved from
  `2025-02-10`/`2025-02-17` to `2025-02-09`/`2025-02-16`. `advanced.ox` has no Sunday sessions, so no group changed.
- Step 3: with a single full week, the notes say `1 week` rather than `1 weeks` (spec decision 6's `<n> weeks`).
  Two tests beyond the golden cases: full weeks that hold no AU (`nothing to compare`, average and median
  0), and one full week with `--bin` ignored.
- Test step: on the author's log, the spec's notes made the table about 61 columns wide, and two of them wrapped
  at a third of a terminal. The author chose shorter notes; spec decision 6, the golden values and AC 5 now give
  them. `none since <S>` and a Sunday's `too early` note still wrap at exactly 53 columns.
