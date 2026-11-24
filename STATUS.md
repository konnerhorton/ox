# Status

**Next:** decide the direction for `repl-summary` (see "In progress").

Last checkpoint: 2, after time-windows, 2026-11-21, `70fa26c`.

## In progress

- **`repl-summary`** (branch, rebased onto `main` 2026-11-24; spec not yet rewritten). Blocked on a direction:
  the author is considering a full-screen panel interface as the main way to use ox, plus a one-shot CLI
  (`ox log.ox volume -m squat`, `ox log.ox add`) for quick edits and output. Options:
  - (a) Keep this unit as panels printed at startup, returned as a new `PanelsResult` (titled plugin results the
    CLI lays out; SPEC "Plugins" changes); add the one-shot CLI and the full-screen interface to TODO.
  - (b) Recommended: build the one-shot CLI as its own unit first (fills the "REPL reads no piped stdin" gap;
    ties to TODO #13's command group), then this unit as (a), then the full-screen interface as its own unit.
  - (c) Rewrite this intent for a full-screen interface now: several times the code, harder to test, needs
    narrow layouts, an `add` form and live reload, and prompt_toolkit full-screen vs Textual (a new dependency).
- Settled for the spec rewrite, whichever direction: the BJJ skills panel (decision 12) is deferred to a TODO item;
  the default panels are `srpe -o load`, `progress -n 3`, `movements -n 8`, `mix`, `weighin -o stats`, with any that
  have no data left out; a failing panel shows a red one-line error (`error: RuntimeError: boom`). Open questions
  3–4 were settled by `plugin-config`. Lint doesn't check config contents (TODO #17), so a bad panel must report
  itself. Builtins accept `today=`, which `summary` can pass on to its panels for tests.
- After this: run `project-checkpoint` (last one was before `movements`, `mix`, `srpe-load` and `progress`).

## Open

- **Planned sessions** (`completed: false`): parsed and queryable; `srpe` leaves them out and warns about their
  `srpe:` lines (an `X` rating for them is TODO #20); no other analysis treats them specially.
- **Session formats** (`format:`): a first vocabulary, checked by `formats`, lives in `ox.formats`; the grammar,
  LSP and `lint` don't know it yet, and the parsed fields aren't in SQL.
- **Template blocks** (`@template`): the grammar parses them, nothing processes them, and `format:` has no
  link to them (TODO #6).
- **`repl-summary`** (branch; intent rewritten, spec predates the rewrite): a summary of `rich` panels when
  the REPL starts. Its prerequisite units (decision 13: `plugin-config`, time windows, `movements`, `mix`, the
  `srpe` load output, `progress`) are all merged. The author's log is migrated to tagged `@movement` definitions.

## Done

- **Format and parser:** tree-sitter grammar compiled into ox as `ox._grammar`; sessions, single-line
  entries, weigh-ins, notes, stored queries, `@include`, `@movement`, `@plugin`; weight, duration and
  distance as per-set fields; first-class `srpe:`; `to_ox()` round-trip.
- **Data and analysis:** in-memory SQLite layer; plugin system with builtins `volume`, `e1rm`, `weighin`,
  `srpe` (with `-o load`: this week's load against recent full weeks; Sunday–Saturday weeks; planned sessions
  not counted), `wendler531`, `formats` (checks `format:` against its vocabulary), `movements` (training frequency,
  short-term against long-term, per movement or configured group), `mix` (days, sessions and sRPE load per
  configured category over a window), `progress` (what changed in each recent session since the last of its
  name); table results may carry warnings; plots through `ox.plot`.
- **Plugin config:** `@plugin "<name>" "<config>"` (or a config after a `.py` path), a Python literal read by
  `ctx.log.plugin_config(name)`; one plugin per file; lint, LSP and highlighting.
- **Time windows:** `-s/--since` and `--until` on `volume`, `e1rm`, `srpe`, `weighin`, parsed by `time_window`
  in `ox.sql_utils` for user plugins too.
- **CLI:** REPL with `add`, `plugins`, `query`, `tables`, `lint`, `reload`, plugins by name, and
  context-aware tab completion (movement and session names).
- **Editors:** LSP (diagnostics, completion, folding); VSCode extension on the Marketplace
  (`konnerhorton.ox-training-log`); micro plugin, installed by hand.
- **Distribution:** on PyPI as `ox-train` (v0.6.1); a `v*` tag releases through
  `.github/workflows/release.yml`. MkDocs site at konnerhorton.github.io/ox.
