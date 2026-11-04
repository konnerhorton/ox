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
