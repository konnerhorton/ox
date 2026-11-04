# repl-summary: show a summary of the log when the REPL starts

First step of the REPL overhaul; TODO #10 (`add`) follows as its own unit.

## Intent

### Goal
When `ox <file>` loads a log, it prints a summary made of a few `rich` panels laid out side by
side, then shows the usual `ox>` prompt. Each panel is the output of a plugin. A config file
chooses the panels, lists the movements to track, and can turn the summary off.

### Why
- Today, opening the log shows only a load count. Seeing where training stands (recent sessions,
  when a key lift was last trained, training load, weight trend, e1RM) means running several
  plugins by hand every time.
- We considered a full-screen dashboard (persistent panes, a form for `add`, live reload) and
  set it aside for now. It is several times the code, harder to test, and needs layouts for
  narrow terminals. A summary printed once with `rich` (already a dependency) gives most of the
  value. If it keeps feeling like it should stay on screen, that is the case for a full-screen
  version later, and the panels carry over because they are plugins.

### Constraints
- **Every panel is a plugin.** This keeps to the convention that all analysis features are
  plugins: a panel is a plugin name plus an argument string, parsed by the existing
  `parse_plugin_args`, the same as typing it at the prompt. User plugins can be panels too.
- **Config lives outside the `.ox` file.** Tracked movements and panel choices go in a config
  file, not new `.ox` syntax. Adding syntax to the format is a decision we're putting off for now.
- **No new dependencies.** Read the config as TOML with `tomllib` (standard library in 3.12),
  and lay out the panels with `rich`.
- **Records, never prescribes** (SPEC non-goal "Not a workout planner or coach"). A panel may say
  "deadlift last trained 12 days ago", never "train deadlift today".
- **One panel can't break startup.** A panel whose plugin fails, or has no data (no weigh-ins,
  no sRPE), shows a short message in its place, and the REPL still starts.
- Fast enough to go unnoticed: the panels query the in-memory DB that is already built.

### Panels (initial set, not all required)
Two new builtins, grouped by what one row is, so each is also worth running by hand at the
prompt rather than existing only for the summary:
- **`movements`** (new): one row per movement with sessions, total reps and last-trained date;
  sortable (`--sort reps`, `--sort last`), limited (`-n`), and filtered to named movements. This
  covers "most reps", "last trained" and the tracked-movement view in one plugin.
- **`sessions`** (new): one row per session (date, name, movement count, sRPE), `-n` for the
  most recent. It could later filter by name or date range.

Existing plugins as panels:
- sRPE: recent load, ACWR (`srpe`, possibly a new compact output mode)
- Weight: latest weigh-in and trend (`weighin -o stats`)
- e1RM for the tracked movements (`e1rm`)

The spec decides which existing-plugin panels ship in this unit and in what shape.

### Out of scope
- A full-screen dashboard, persistent panes, live reload on file change.
- The `add` command (TODO #10).
- Any `.ox` syntax for configuration.
- Recommendations or planning output.

### SPEC sections touched
- "What works today": the CLI bullet gains the startup summary and the config file.
- New cross-cutting decision: ox gains its first config file. Where it lives and its format belong
  in `SPEC.md`, since later features (e.g. #10's append target) will use it.

### Open questions (🟡 Proposed)
1. 🟡 **Config location.** `ox.toml` next to the root `.ox` file, so tracked movements travel with
   the log they describe. The alternative, a user-level `~/.config/ox/config.toml` (XDG), suits
   preferences like turning the summary off but splits settings from the log. Proposed: per-log
   `ox.toml` only, for now.
2. 🟡 **No config file.** The summary shows a default panel set. Tracked movements default to the
   most-trained movements.
3. 🟡 **Config shape.** `summary.enabled`, `summary.panels` as a list of `{plugin, args}`, and
   top-level `tracked_movements`. How tracked movements reach a plugin is open: written into a
   panel's `args` (`movements --only squat,deadlift`), or plugins receive the config through
   `PluginContext`. The spec settles which.
4. 🟡 **A `summary` command** in the REPL prints the summary again (e.g. after `reload`).
5. 🟡 **Config errors** (bad TOML, an unknown plugin name) are reported once at startup and the
   REPL still starts.

## Spec

### Changes
- **`src/ox/config.py` (new):** finds and reads `ox.toml`, returns a typed config plus a list of
  warnings. Holds only the `summary` table for now; later units (#10) add their own tables.
- **`src/ox/summary.py` (new):** turns the summary config into one `rich` renderable: each panel
  runs its plugin and becomes a `rich.panel.Panel`, laid out with `rich.columns.Columns`.
- **`src/ox/builtins/movements.py`, `src/ox/builtins/sessions.py` (new):** the two new builtins.
- **`src/ox/builtins/srpe.py`:** gains `-n/--last`, keeping the N most recent rows of any table output.
- **`src/ox/cli.py`:** `render_result` splits into `result_renderable(result)` (returns a
  renderable) and printing, so the REPL and panels render results the same way. Startup prints the
  summary after the load messages; new `summary` REPL command; `reload` re-reads `ox.toml`.
- **`SPEC.md`:** "What works today" gains the summary, the two builtins and `ox.toml`; a new
  "Configuration" section records the config decisions (D1–D4) as cross-cutting.
- **`docs/cli-reference.md`, `docs/plugins.md`:** document `ox.toml`, `summary`, `movements`, `sessions`, `srpe -n`.

### Decisions
1. 🟡 **Config is `ox.toml` beside the root `.ox` file, and only there.** The file passed to `ox`
   decides; files pulled in by `@include` don't have their own. No user-level config yet: the only
   per-user preference so far is "summary off", and one line in each log's `ox.toml` covers it. A
   user-level file can be added later as a lower-priority layer without changing this one.
2. 🟡 **Shape.** Every key is optional.
   ```toml
   [summary]
   enabled = true            # false: no summary at startup; `summary` still works

   [[summary.panels]]
   plugin = "movements"
   args = "-m squat,bench-press,deadlift --sort last"
   title = "Main lifts"      # optional; default is the command, e.g. "movements -m squat,..."
   ```
   No top-level `tracked_movements`: tracked movements are written into a panel's `args`. A
   panel is then exactly a command you could type at the prompt, `PluginContext` stays
   `(db, log)`, and user plugins get no second way to read config. A shared list only pays off
   once several panels need the same movements, and with the e1rm panel deferred (D8) none do.
3. 🟡 **Defaults.** With no `ox.toml`, or no `panels` key, the summary shows:
   `sessions -n 5`, `movements --sort sessions -n 8`, `srpe -o acwr -n 1`, `weighin -o stats`.
   "Tracked movements default to the most-trained" falls out of the second panel. `panels = []`
   means no panels, the same as `enabled = false`.
4. 🟡 **Errors never stop startup, and each is reported once.**
   - Unreadable or invalid TOML: one warning line naming the file and the `tomllib` message; the
     summary is skipped (not defaulted, since the file may have meant to turn it off).
   - Unknown keys, or a key of the wrong type: one warning each; that key is ignored.
   - A panel naming an unknown plugin, with bad args, or whose plugin raises any exception: that
     panel shows a one-line message in red (`unknown plugin: foo`, the `ValueError` text, or
     `error: <ExceptionType>: <message>`). The other panels render.
5. 🟡 **Empty panels.** A `TableResult` with no rows shows `no data` dim in its panel. Exception:
   panels from the default set (D3) that have no data are left out, so a log with no weigh-ins or
   sRPE doesn't open with two empty boxes it never asked for. A panel the user configured always shows.
6. **Layout.** Panels go left to right in config order and wrap to the next row when the terminal
   is too narrow (`Columns` does this). Each panel is as wide as its content; tables drop the row
   count footer the REPL prints. Plot panels are allowed but none is in the defaults (a 60-column
   plot only fits alone).
7. 🟡 **`summary` command** reprints the summary from the current DB and config. `reload` re-reads
   `ox.toml` but does not reprint; type `summary` after it. Tab completion includes `summary`.
8. 🟡 **e1rm is not a panel in this unit.** `e1rm` takes one movement and lists every `^rm` day,
   so a "latest e1RM per tracked lift" panel needs a multi-movement latest mode. That is its own
   change to an existing plugin; it gets a TODO item, not scope here.
9. **`movements` builtin.** One row per movement name over completed sessions:
   `movement, sessions, sets, reps, last, days_ago`. `sessions` counts distinct sessions,
   `reps` sums set reps, `last` is the most recent date, `days_ago` is days from `--as-of` to `last`.
   - `-m/--movement`: comma-separated names; only those rows, in the order given. A named
     movement never trained still gets a row (`0, 0, 0`, blank `last`/`days_ago`), so tracking a
     lift shows its absence.
   - `-s/--sort`: `last` (most recent first, default), `sessions`, `reps` (both descending),
     `name`. Ties break by name. Ignored when `-m` is given. Any other value is a `ValueError`.
   - `-n/--limit`: keep the first N rows after sorting. Must be ≥ 1.
   - `--as-of`: ISO date, default today. Exists so `days_ago` is testable and so you can look back.
10. **`sessions` builtin.** One row per completed session, most recent first:
    `date, name, movements, sets, srpe_AU`. `name` is blank for ad hoc sessions; `srpe_AU` is
    rating × minutes as in `srpe` (blank without sRPE). `-n/--limit` keeps the N most recent.
    Same-date sessions keep log order. Planned sessions are excluded.
11. **`srpe -n/--last`:** applies to the `table`, `acwr`, `monotony` and `strain` outputs, keeping
    the last N rows (all are chronological). Ignored for `plot`. Must be ≥ 1. Default: all rows.
12. **Records, never prescribes.** The new columns are counts and dates. The ACWR panel shows
    `srpe`'s existing zone labels unchanged; this unit adds no new wording that tells you what to do.

### Acceptance criteria
1. **Startup summary:** `ox examples/advanced.ox` with no `ox.toml` prints the load lines, then the
   default panels with titles `sessions -n 5`, `movements --sort sessions -n 8`, `srpe -o acwr -n 1`,
   then the `Type 'help'` line.
2. **Default panels without data:** a log with no weigh-ins and no sRPE shows only the `sessions`
   and `movements` panels, and no warning.
3. **Configured panels:** an `ox.toml` with two panels renders exactly those two, in order, with
   their `title`s (or the command as title when `title` is absent).
4. **Disabled:** `enabled = false` prints no panels at startup; `summary` then prints them.
5. **Bad TOML:** a syntax error in `ox.toml` prints one warning naming the file, no panels, and
   the prompt still appears; `query` works.
6. **Unknown key / wrong type:** `[summary] enabeld = false` prints one warning naming `enabeld`
   and the defaults render; `enabled = "no"` warns and is ignored.
7. **Failing panel:** panels for an unknown plugin, for `movements --sort bogus`, and for a user
   plugin that raises `RuntimeError("boom")` each show their message in place; a valid panel
   alongside them renders normally.
8. **Empty configured panel:** a configured `weighin -o stats` panel on a log with no weigh-ins
   shows `no data`.
9. **Narrow terminal:** rendered at width 40, the default panels stack one per row instead of
   overflowing side by side.
10. **`movements` golden values:** on a fixture with squat on 2025-01-01 (3x5) and 2025-01-08
    (5x5, 1x3), and bench-press on 2025-01-03 (5x5): `movements --as-of 2025-01-10` returns
    `squat, 2, 9, 43, 2025-01-08, 2` then `bench-press, 1, 5, 25, 2025-01-03, 7`.
    `--sort reps -n 1` returns only squat; `-m deadlift,bench-press` returns deadlift
    (`0, 0, 0`, blank, blank) then bench-press. A planned session's movements are not counted.
11. **`sessions` golden values:** on a fixture with three completed sessions and one planned,
    `sessions -n 2` returns the two most recent completed ones, newest first; a session with
    `srpe: 7 PT45M` shows `srpe_AU` 315.0.
12. **`srpe -n`:** on `examples/advanced.ox`, `srpe -o acwr -n 1` equals the last row of
    `srpe -o acwr`; `srpe -n 0` is a `ValueError`.
13. **`reload` re-reads config:** editing `ox.toml` then `reload` then `summary` shows the new panels.
14. **No regressions:** existing REPL commands and plugin output are unchanged; full test suite and
    ruff pass.
