# Status

**In progress:** `log-loading` (TODO #31), on the branch of that name. Its intent, spec and plan are approved and
committed; no code has changed. First: write the comparison script described above the plan's step 1 and save its output,
then build steps 1–3 (Sonnet). Steps 4–8 are for Opus, in a new session. See `docs/work/log-loading.md`.

**Next,** in this order (agreed 2026-12-23):

1. Log loading in its own module (TODO #31).
2. `quick-add`: one-line `ox add` and `ox last` (TODO #30).
3. `retire-repl`: bare `ox` and `ox <file>` open the TUI when there's a terminal, the REPL code goes, SPEC "CLI"
   updated. Start it once the new TUI has been used for a while.

Last checkpoint: 3, after repl-summary, 2026-11-25, `acb4910`.

## Open

- **Planned sessions** (`completed: false`): parsed and queryable; `srpe` leaves them out and warns about their
  `srpe:` lines (an `X` rating for them is TODO #20); no other analysis treats them specially.
- **Session formats** (`format:`): a first vocabulary, checked by `formats`, lives in `ox.formats`; the grammar,
  LSP and `lint` don't know it yet, and the parsed fields aren't in SQL.
- **Template blocks** (`@template`): the grammar parses them, nothing processes them, and `format:` has no
  link to them (TODO #6).

## Done

- **Format and parser:** tree-sitter grammar compiled into ox as `ox._grammar`; sessions, single-line
  entries, weigh-ins, notes, stored queries, `@include`, `@movement`, `@plugin`; weight, duration and
  distance as per-set fields; first-class `srpe:`; `to_ox()` round-trip.
- **Data and analysis:** in-memory SQLite layer; plugin system with builtins `volume`, `e1rm`, `weighin`, `srpe` (with
  `-o load`: this week's load against recent full weeks; Sunday–Saturday weeks; planned sessions not counted),
  `wendler531`, `formats` (checks `format:` against its vocabulary), `movements` (training frequency, short-term
  against long-term, per movement or configured group; `-o overdue`: what has lapsed), `mix` (days, sessions and sRPE
  load per configured category over a window; `-o waffle`: as 100 squares), `progress` (what changed in each recent
  session since the last of its name), `summary` (other plugins' results as panels side by side); table results may
  carry warnings; a plugin may return panels (`PanelsResult`); plots through `ox.plot`.
- **Plugin config:** `@plugin "<name>" "<config>"` (or a config after a `.py` path), a Python literal read by
  `ctx.log.plugin_config(name)`; one plugin per file; lint, LSP and highlighting.
- **Time windows:** `-s/--since`, `--until` and `--latest` (back from the newest data) on `volume`, `e1rm`, `srpe`,
  `weighin`, `mix`, `progress`, parsed by `time_window` in `ox.sql_utils` for user plugins too.
- **CLI:** REPL that opens on the `summary` panels (configured in the log), with `add`, `plugins`, `query`,
  `tables`, `lint`, `reload`, plugins by name, and context-aware tab completion (movement and session names); the
  same commands one-shot from the shell, `ox [FILE] <command> [args...]`, with results on stdout and exit codes
  (SPEC "CLI"). With no file, the default log from `~/.config/ox/config.toml`; `ox edit` opens it in `$EDITOR`.
- **TUI:** `ox <file> tui`, beside the REPL, arranged like lazygit: a left column of panels, each with a brief, above
  the sessions list; the main pane shows the selected panel in full with its second command below, or a session beside
  the last of its name with its notes below. `e` opens `$VISUAL`/`$EDITOR` at the session; reloads when the log or an
  include changes. Read-only.
- **Editors:** LSP (diagnostics, completion, folding); VSCode extension on the Marketplace
  (`konnerhorton.ox-training-log`); micro plugin, installed by hand.
- **Distribution:** on PyPI as `ox-train` (v0.6.1); a `v*` tag releases through
  `.github/workflows/release.yml`. MkDocs site at konnerhorton.github.io/ox.
