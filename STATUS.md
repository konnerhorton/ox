# Status

**Next:** `repl-summary`: build step 1 of `## Plan`.

Last checkpoint: 2, after time-windows, 2026-11-21, `70fa26c`.

## In progress

- **`repl-summary`** (branch). Intent updated and `## Spec` rewritten (2026-11-24): `summary` builtin returning a
  new `PanelsResult`, printed at REPL startup. Spec accepted, `## Plan` committed (2026-11-25). Next step: build
  step 1.
- From `one-shot-cli`, to build on: `run_command(state, command, args) -> int` in `ox.cli` is the one dispatch for
  the REPL and `ox <file> <command>`; `run_plugin` turns any plugin exception into `error: <Type>: <message>`;
  `tests/repl_driver.py` drives the REPL through pipe input.
- After this: run `project-checkpoint` (last one was before `movements`, `mix`, `srpe-load`, `progress` and
  `one-shot-cli`).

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
  context-aware tab completion (movement and session names); the same commands one-shot from the shell,
  `ox <file> <command> [args...]`, with results on stdout and exit codes (SPEC "CLI").
- **Editors:** LSP (diagnostics, completion, folding); VSCode extension on the Marketplace
  (`konnerhorton.ox-training-log`); micro plugin, installed by hand.
- **Distribution:** on PyPI as `ox-train` (v0.6.1); a `v*` tag releases through
  `.github/workflows/release.yml`. MkDocs site at konnerhorton.github.io/ox.
