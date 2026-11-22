# progress: what changed since the last session of the same name

## Intent

### Goal
A new builtin, `progress`, lists the most recent sessions. Each one shows what changed since the previous session
with the same name: the movements whose sets changed, movements added or dropped, and the sRPE. The changes are
written in the log's own notation, before and after. It is small enough to be a `repl-summary` panel.

```
ox> progress
ox> progress --session upper-gymnastics --since 6m
```

### Why
- It is the recent-sessions panel of `repl-summary` (decision 9) and the last unit that unit waits on
  (decision 13). It is also worth running by hand. "What did I do last time?" today means scrolling the log to the
  previous session with that name, and "how has this session gone over time?" (`docs/drafts/future.md`, "Named
  sessions") has no answer short of `query`.
- Evidence from the author's log (1180 completed sessions, 2024-08-21 to 2026-11-20; 638 named, 26 names used
  twice or more):
  - **Named sessions repeat almost unchanged.** Since 2026-08-01, 105 of 120 sessions had the same movements as
    the previous session with that name. Of their 388 movement lines, 103 changed, under one per session, so
    listing only what changed keeps a session to a row or two. The median gap between them is 5 days, the
    longest 98.
  - **A change has no single direction.** `pullup-ring: 60lb 3x5` became `BW 3x10`: more reps, less load. A change
    shown as before and after, in the log's notation, needs no volume formula and no verdict.
  - **Some movements have no sets.** The BJJ sessions hold a `bjj-rolls` line with sets (`PT5M 1x5` to `1x4`) and
    a `bjj-skill` line with only a note (38 since August). The rolls compare like any movement. The skill line has
    nothing to compare; `repl-summary` decision 12 gives skills their own panel.
  - **Some sessions are unnamed.** In the last 90 days, 41 of about 150 sessions had no name (mostly single-line
    entries), so they have no previous session to compare with.
  - **Change text can be wide.** The median before-and-after is 21 characters. 41 of the 103 run past 30, up to 50
    (`235lb/270lb/305lb 5/5/8 → 240lb/280lb/315lb 5/5/7`).

### Constraints
- **Records, never prescribes** (SPEC "Non-Goals"). It shows before and after, with no "improved", no arrow
  colors and no target.
- **The tooling assumes no naming convention** (`repl-summary` decision 14). A session's name is matched exactly,
  never by prefix, and no movement is treated specially (BJJ included). A rule like "a movement without sets has
  nothing to compare" applies to everyone.
- **Time windows** (SPEC "Plugins"): `--since` and `--until` limit which sessions are listed. The previous session
  each one is compared with may fall before the window ("the window limits what's shown, not what's computed").
- **Planned sessions don't count**, as in `srpe`: a planned session is neither listed nor compared with.
- **Notes aren't compared.** A movement's note (an `^rm` marker, a training partner's name) is
  free text. Showing it would make a change of note look like a change of training.
- **Fits a panel.** At most three or four columns, readable in a third of a terminal width, given the wide change
  text above.
- No new dependencies; built from `ctx.log` (or the database), as the other plugins are.

### Out of scope
- The other `repl-summary` panels and the summary itself.
- A volume or tonnage figure per session (the draft's "total volume"). It needs a rule for bodyweight, duration
  and distance work that the log doesn't settle.
- Matching by `format:` or by movements instead of by name. Sessions with the same movements under different names
  aren't compared.
- Progress per movement across sessions (`e1rm` covers `^rm` lifts; `movements` covers frequency).
- Showing `bjj-skill`-style note-only lines (`repl-summary` decision 12).

### SPEC sections touched
- "Plugins": none changed. `--since`/`--until` follow "the window limits what's shown, not what's computed".
- "Non-Goals": "Not a workout planner or coach" binds the output (no verdict).
- `docs/plugins.md`: a `progress` section. `CHANGELOG.md` Unreleased. `STATUS.md`: Next becomes `repl-summary`;
  `progress` joins the Done builtins.

### Decisions (intent review, 2026-11-22)
1. **Unnamed sessions are left out.** They have no previous session to compare with. Listing them with an empty
   comparison would fill the panel with rows that say nothing (41 of about 150 lately). Comparing each of their
   movements with that movement's last entry anywhere was rejected: that is per-movement progress, which is out of
   scope.
2. **`--session <name>` lists one name's history**: every session with that name in the window, each against the
   one before. It answers the draft's "how has this session gone over time" with the same table. It takes an
   exact name, with completion from the log's session names.
3. **What counts as changed:** a movement whose sets differ in reps, weight, duration or distance (notes
   ignored); a movement added or dropped; the sRPE rating or duration. A session with nothing changed still gets
   one row (`no changes`), so the list shows it happened.
4. **`-n` sessions, newest first,** with a small default (3 to 5), settled against real output in the spec.
5. **The first session with a name** has nothing to compare with. It is shown as `first session` rather than left
   out, so `--session` histories start where the name does.
6. **Width is settled in the spec,** against real output: the change text runs up to 50 characters, past a third
   of a terminal.

## Spec

### Changes
- **`src/ox/builtins/progress.py` (new):** the `progress` builtin. Its function takes
  `ctx, session=None, limit=None, since=None, until=None, today=None`; `today` is not a param (tests pass it, as with
  `movements`). It reads `ctx.log.sessions`, so sets keep their `Movement.to_ox()` notation.
- **`src/ox/plugins.py`:** `_load_builtins` imports `progress`.
- **`src/ox/completion.py`, `src/ox/cli.py`:** a plugin param named `session` completes session names, as `movement`
  and `movements` complete movement names. `ReplCompleter` takes the session names; `cli.py` passes them from
  `_session_name_index`, completed names only.
- **`docs/plugins.md`:** a `progress` section after `mix` (flags, columns, what counts as a change, real-looking
  example output). **`docs/cli-reference.md`**, "Tab completion": a bullet for `--session`.
- **`CLAUDE.md`** Conventions: the `session` param name gets session-name completion.
- **`CHANGELOG.md`** Unreleased: the `progress` plugin. **`STATUS.md`**: Next becomes `repl-summary`; `progress` joins
  the Done builtins; the `repl-summary` line's prerequisites are all done.
- **`SPEC.md`:** unchanged.

### Decisions
Intent decisions 1–6 hold; these make them exact. Evidence is from a prototype run on the author's log
(129 named sessions since 2026-08-01).

1. **Which sessions.** Completed sessions with a name, matched exactly (case-sensitive). Unnamed and planned sessions
   are never listed and never a previous session. Sessions are ordered by date, then by their order in the log
   (after `@include`s are resolved); the previous session of a name is the one just before it in that order, so of
   two sessions with the same name on one day, the later in the log is compared with the earlier.
2. **Comparing movements.** Movement entries with no sets (a note only, such as `bjj-skill`) are left out of both
   sessions before comparing, so their coming and going is never reported. The remaining entries pair by name, in
   order: the first `squat` with the first `squat`, the second with the second. A pair is changed when its sets differ
   as lists of (reps, weight, duration, distance); notes are ignored, and so are differences of spelling only
   (`5x5` and `5/5/5/5/5` are the same sets). An entry with no partner is added (in the current session) or dropped
   (from the previous one).
3. **Comparing sRPE.** The rating and duration are compared as a pair; the `srpe:` note is ignored. A session-level
   `note:` and `format:` are not compared.
4. **Table: `date`, `session`, `movement`, `change`,** one row per change. `date` and `session` are filled on a
   session's first row and blank on the rest, so each session reads as a group. Within a session: changed and added
   movements in the current session's order, then dropped ones in the previous session's order, then sRPE.
   - changed: `movement` is the name, `change` is `<before> → <after>`, each side the part of `Movement.to_ox()`
     after `name: `, without the note (`60lb 3x5 → BW 3x10`).
   - added: `added: <after>`; dropped: `dropped: <before>`.
   - sRPE: `movement` is `(srpe)`, in parentheses so it can't be read as a movement (as `mix`'s `(uncategorized)`);
     `change` is `<rating> <duration>` on each side, the log's `srpe:` notation (`3 PT41M → 3 PT45M`), or
     `added: …`/`dropped: …` when only one session has an `srpe:` line.
   - no change: one row, `movement` blank, `change` `no changes`. First session of a name: `movement` blank,
     `change` `first session`.
   No column says which way a change went, and nothing is colored (SPEC "Non-Goals").
5. **Newest first.** Sessions are listed in reverse of decision 1's order.
6. **`-n/--limit`** keeps the newest N sessions (not rows). It defaults to 5 when none of `--session`, `--since` and
   `--until` is given, and to no limit when any is: a name or a window already says what to show, and
   `--session` lists a name's whole history (intent decision 2). 5 sessions is about the last 4 days of the author's
   training: since August a run of 5 gave a median of 9 rows (most 17); 3 gave 5 (most 13). The summary panel can
   pass its own `-n`. Below 1: `ValueError("-n/--limit must be at least 1")`, as in `movements`.
7. **`--session <name>`** limits the list to that name. No completed session with that name in the whole log:
   warning `no completed session named '<name>'` and no rows. A name with sessions only outside the window: no rows
   and no warning. Names with spaces are quoted on the command line (`--session "upper day"`, `shlex` as for every
   plugin); completion quotes them.
8. **Window:** `-s/--since` and `--until` through `time_window(since, until, today)`, its errors as they are. They
   limit which sessions are listed; the previous session may fall before `--since` (SPEC "Plugins").
9. **Width** (intent decision 6). At its natural width, the last 5 sessions of the author's log take about 85
   columns (name up to 24 characters, movement up to 37, change up to 50, median 19). At 70 columns (a third of a
   wide terminal) `rich` wraps the `change` cell inside a value (`3 PT31M → 3` / `PT1H6M3S`). The table is not
   abbreviated to avoid that; a narrower panel, if the summary needs one, is `repl-summary`'s call. Layout changes
   (`before`/`after` columns, the date in the session cell, the previous session's date) wait for use testing.

### Acceptance criteria
Golden values use `today = 2026-11-22`. Fixture, worked by hand (all completed unless marked):

| | date | name | sRPE | movements |
|---|---|---|---|---|
| A | 11-01 | `upper` | 6 PT45M | `pullup: 60lb 3x5`, `dip: BW 3x8 "x"`, `plank: PT30S 3x1` |
| B | 11-03 | `bjj` | 7 PT60M | `bjj-rolls: PT5M 1x5`, `bjj-skill: "armbar"` |
| C | 11-05 | `upper` | 6 PT45M | `pullup: BW 3x10`, `dip: BW 3x8 "y"`, `plank: PT30S 3x1`, `row: 24kg 3x10` |
| D | 11-06 | (single-line) | | `squat: 100kg 5x5` |
| E | 11-08 | `bjj` | 7 PT75M | `bjj-rolls: PT5M 1x5`, `bjj-skill: "triangle"` |
| F | 11-10 | `upper`, `completed: false` | 8 PT45M | `pullup: BW 3x12` |
| G | 11-12 | `upper` | 7 PT45M | `pullup: BW 3x10`, `dip: BW 10/8/6`, `row: 24kg 3x10` |
| H | 11-13 | `bjj` | 7 PT75M | `bjj-rolls: PT5M 1x5` |
| I | 11-14 | `lower` | 5 PT30M | `squat: 100kg 5x5` |
| J | 11-15 | `bjj` | (none) | `bjj-rolls: PT5M 1x5` |

1. **Default (`progress`):** J, I, H, G, E (5 sessions, newest first):

   | date | session | movement | change |
   |---|---|---|---|
   | 2026-11-15 | bjj | (srpe) | dropped: 7 PT1H15M |
   | 2026-11-14 | lower | | first session |
   | 2026-11-13 | bjj | | no changes |
   | 2026-11-12 | upper | dip | BW 3x8 → BW 10/8/6 |
   | | | plank | dropped: PT30S 3x1 |
   | | | (srpe) | 6 PT45M → 7 PT45M |
   | 2026-11-08 | bjj | (srpe) | 7 PT1H → 7 PT1H15M |

   G is compared with C, not with the planned F. H's missing `bjj-skill` is not a change (decision 2). D is not
   listed and is no one's previous session. E's rolls and its skill note are unchanged.
2. **`--session upper`:** G (as above), then C: `pullup` `60lb 3x5 → BW 3x10`, `row` `added: 24kg 3x10` (the
   changed note on `dip` is not a change; sRPE is the same); then A, `first session`. F is not listed.
3. **`--session upper --since 2026-11-05`:** G and C as in 2; C is still compared with A, before the window.
4. **`--since 2w`:** starts 11-09 (14 days back is 11-08; `--since` starts the day after): J, I, H, G, with no
   limit of 5 applied; E is outside. **`--until 2026-11-08`:** E, C, B, A (E against B: the sRPE row; B and A
   `first session`).
5. **`-n 2`:** J, I. **`-n 0`:** `ValueError` `-n/--limit must be at least 1`.
6. **Unknown name:** `--session nope` gives the warning `no completed session named 'nope'` and no rows; so does
   `--session Upper` (exact match). `--session upper --until 2026-10-31` gives no rows and no warning.
7. **Pairing and spelling** (separate small logs): a session with `squat: 100kg 5x5` twice after one with it once
   gives `squat` `added: 100kg 5x5`, one row; `squat: 100kg 5x5` after `squat: 100kg 5/5/5/5/5` is `no changes`;
   two `upper` sessions on the same date compare the later in the log with the earlier; sRPE `added: 7 PT1H` when
   only the current session has one.
8. **Through the CLI:** `progress` is listed by `plugins`; `parse_plugin_args` accepts
   `--session "upper day" -n 3 -s 6m --until 2026-11-01`; `progress --since 8x` prints `time_window`'s red error
   and the REPL carries on. `progress --session ` completes completed session names, latest first, quoting a name
   with a space; a name used only in planned sessions isn't offered.
9. **`example.ox` and `advanced.ox`:** `progress` runs on each without error.
10. **Docs:** `docs/plugins.md` has a `progress` section; no published file shows `@plugin "summary"`.
11. Full test suite and ruff pass.

## Plan

All three steps on Opus in one session: step 1 is the comparison and its edge cases, and steps 2 and 3 are too small
to be worth a session boundary for Sonnet.

### 1. `progress: add the progress builtin` (Opus)
- `src/ox/builtins/progress.py` (new), following `movements.py`'s layout:
  - module docstring: what it shows, usage (`progress`, `progress --session upper-gymnastics --since 6m`), and that
    it records changes without judging them;
  - `_sets(m)`: the comparison key, a tuple of `(reps, weight, duration, distance)` per set (decision 2);
  - `_notation(m)`: `Movement(m.name, m.sets, None).to_ox()` after `name: ` (decision 4);
  - `_srpe(s)`: `f"{rating} {format_iso_duration(duration)}"`, or None;
  - `_changes(prev, cur) -> list[tuple[str, str]]`: drop entries with no sets from both sides; pair by name in order
    (a per-name queue of the previous entries); changed and added in the current order, then the unpaired previous
    entries as dropped, then the `(srpe)` row; `[("", "no changes")]` when empty (decisions 2–4);
  - `progress_report(ctx, session=None, limit=None, since=None, until=None, today=None)`: `limit < 1` raises; the
    window from `time_window`; completed named sessions in `(date, log order)` order (`sorted` is stable over
    `ctx.log.sessions`); walk them once, keeping the last session per name, to pair each with its previous; keep
    those matching `session` and inside the window; newest first; cut to `limit`, or 5 when `session`, `since` and
    `until` are all None; one row per change, `date` and `session` only on a session's first row; the
    unknown-name warning when `session` names no completed session in the whole log (decisions 1, 5–8);
  - `register()`: name `progress`, params `session` (str), `limit` (int, short `n`), `SINCE_PARAM`, `UNTIL_PARAM`.
- `src/ox/plugins.py`: `_load_builtins` imports and registers `progress`.
- `tests/test_progress.py` (new), in the style of `tests/test_mix.py` (an inline `FIXTURE` holding sessions A–J,
  `make_ctx`, `run` with `today=TODAY`):
  - AC 1: the default table, row for row;
  - AC 2, AC 3: `--session upper`, with and without `--since 2026-11-05`;
  - AC 4: `--since 2w` (four sessions, no limit of 5) and `--until 2026-11-08`;
  - AC 5: `-n 2`; `-n 0` raises;
  - AC 6: `nope` and `Upper` warn with no rows; `upper --until 2026-10-31` gives no rows and no warning;
  - AC 7: one small log per case (repeated movement, spelling only, same-day pair, sRPE added);
  - AC 8 (plugin part): listed by `plugins`; `parse_plugin_args` with `--session "upper day" -n 3 -s 6m --until
    2026-11-01`; `run_plugin` with `--since 8x` prints the error;
  - AC 9: `example.ox` and `advanced.ox` run without error.
- Full suite and ruff (AC 11).

### 2. `completion: complete session names after --session` (Opus)
- `src/ox/completion.py`: `SESSION_PARAMS = ("session",)`; `ReplCompleter` takes `session_names` as a keyword with
  default `()` (existing call sites and tests keep working), as `(name, note)` pairs; after a `session` param's flag,
  `_match` over them, the inserted text `shlex.quote(name)` so a name with a space arrives as one word.
- `src/ox/cli.py`: `build_completer` passes `_session_name_index(log)` without the `planned` entries.
- `tests/test_completion.py`: AC 8 (completion part): `progress --session ` offers completed names latest first
  with their dates, quotes `upper day`, and leaves out a name used only in a planned session.
- `docs/cli-reference.md`, "Tab completion": a bullet for `--session`.
- `CLAUDE.md` Conventions: a param named `session` gets session-name completion, next to the `movement` line.

### 3. `progress: document progress, close out` (Opus)
- `docs/plugins.md`: a `progress` section after `mix`: what it shows, flags table (`--session`, `-n/--limit`,
  `-s/--since`, `--until`, with the default-limit rule), columns, what counts as a change (no-set entries, notes,
  pairing by name), and an example output from `examples/advanced.ox` or a made-up log (not the author's).
- `tests/test_progress.py`: AC 10, `docs/plugins.md` has a `### \`progress\`` heading.
- Close-out:
  - `CHANGELOG.md` Unreleased: a `progress` entry in the user's words.
  - `STATUS.md`: `progress` into Done (the builtins list); Next becomes `repl-summary`, its line saying all its
    prerequisite units are merged.
  - `docs/work/TODO.md`: the deferred layout (spec decision 9: `before`/`after` columns, the date in the session
    cell, the previous session's date), triggered by use testing or `repl-summary`'s panel layout.
  - `SPEC.md`: unchanged.
- Look at the rendered table in the REPL once, on the author's log (locally) and at a narrow width, before closing.
