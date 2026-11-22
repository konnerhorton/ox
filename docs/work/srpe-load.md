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
