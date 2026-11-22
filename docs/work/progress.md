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
