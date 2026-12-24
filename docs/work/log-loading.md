# log-loading: one module that loads a log

## Intent

### Goal
Loading a log is one job in one place, `ox.load`: a path goes in, and a complete loaded log with every issue in it comes
out, or an error and nothing changed. What ox can't read is left out and reported with its file and line, never guessed
at.

```
$ ox lint
/home/me/logs/training.ox:3:12: Syntax error (line 3 left out)
/home/me/logs/training.ox:41:1: `@session` block is missing `@end` (lines 41–43 left out)
/home/me/logs/movements.ox:9:1: movement 'squat' is already defined at /home/me/logs/movements.ox:2 (lines 9–12 left out)
```

### Why
- TODO #31: loading lives in `cli.py` as functions returning 8-tuples, and fills the globals `PLUGINS`, `USER_PLUGINS`
  and `LOAD_WARNINGS`. Every way into ox (REPL, one-shot, TUI) goes through it, and `quick-add` and `retire-repl` both
  build on it.
- Checking real cases found that it loses logs and invents data (Findings).

### Constraints
- **A log with no issues loads exactly as it does now.** The author's has none: 1,212 sessions in 4 files.
- **Breaking changes are fine:** the author is the only user. No re-exports or deprecations.
- **Plugins keep working unchanged:** `ctx.db`, `ctx.log` and `ctx.log.plugin_config(name)` stay as they are.
- **No grammar change** and no new dependencies.

### Out of scope
- **The LSP.** It only has to keep running. It doesn't get the new checks (unclosed blocks, impossible dates, repeated
  names, plugin files), so the editor can show no issue where `ox lint` shows one.
- What counts as training: `volume` counting planned sessions, and weights in units other than kg and lb. Both were
  found in the same review, and neither is about loading.
- `quick-add` (TODO #30), `retire-repl`, and faster startup (TODO #34).

### SPEC sections touched
- New section "Loading".
- "CLI": what `lint` shows, and when the TUI reloads.
- Other files: `src/ox/load.py` (new), `cli.py`, `tui.py`, `plugins.py`, `lint.py`, `parse.py`, `data.py`, `add.py`,
  `lsp.py` (the rename), `docs/api-reference.md`, `docs/cli-reference.md`, `docs/plugins.md`, `CHANGELOG.md`,
  `CLAUDE.md`, `STATUS.md`. TODO #28 and #31 are resolved and deleted.

### Decisions (intent review, 2026-12-24)
1. **`ox.load` has `load_log(path)` and `parse_file(path)`.** `load_log` returns one `LoadedLog`, which the CLI and the
   TUI keep and replace whole on reload. `parse_file` gives only the parsed log, for scripts. `ox.cli` keeps neither.
2. **A load fails only when the main file can't be read,** and then nothing changes: a reload keeps the old log. Every
   mistake in the text is an issue, so one mistyped date no longer hides the whole log.
3. **An entry with an error is left out whole:** the line, or the whole block. A missing session with an error pointing
   at it is better than wrong numbers, and the parser can't tell reliably where in a block the damage ends.
4. **A block must reach its `@end` before a blank line, another block or a line starting with a date.** Otherwise that
   block alone is left out, and what follows loads. The grammar already forbids blank lines in blocks, but its error
   recovery reads past them, so the check runs before parsing.
5. **When a stored query or a movement definition is repeated, the first in load order wins,** as for plugin configs.
   Each later one is an error naming the first. A movement repeated within a session (a circuit) isn't affected.
6. **The plugin registry belongs to the loaded log.** No globals. `run_command` already takes the `PluginContext`, so
   the registry travels there and the plugins don't change. The alternative, swapping globals on success, would keep
   shared state only to remove it later.
7. **Plugin problems are issues like any other,** at their `@plugin` line, and `lint` shows them. A plugin file that
   won't load gives a one-line reason instead of a traceback.
8. **An include that can't be read is an error,** where a missing one was a warning: part of the log is absent.
9. **Issues show the file's full path,** the main log's too, then the line and column, and the lines left out.
10. **The word is issue** (`GLOSSARY.md`), either an error or a warning. `Diagnostic` becomes `Issue`.
11. **`add` works whatever errors the log has.** It writes a blank line first, so by decision 4 an unclosed block above
    can't swallow the new session.
12. **The TUI also watches missing includes and plugin files** (TODO #28).

### Findings (2026-12-24)
- These lose the whole log today, for `ox lint` too: an impossible date (`2025-02-30`), two stored queries or two
  `@movement` blocks with one name, a repeated tag (`tags: a, a`), and `run: PT` on a single line (an `AttributeError`).
- A syntax error inside a session block that has `bench: 90lb 5x5` on the next line loads wrong data:

  | Line with the error | What loads |
  |---|---|
  | `dip: 100lb 5xx` | `dip` as 1 set of 1 rep at 100 lb |
  | `dip: 100zz 5x5` | `dip` 5x5 at bodyweight |
  | `run: PT` | `run` with bench's 90 lb 5x5; `bench` is gone |
  | `srpe: 5 PT` | `bench` is gone |

- A session with no `@end` takes in the next block, and any single-line entries before it. The only sign is
  `Syntax error` on the line after its `@session`.
- After a failed reload whose edit removed an `@plugin` line, the REPL keeps the old log but not its plugin. The TUI
  works around it (`restore_plugins`).
- No block has a blank line inside in the author's log (807 blocks), `examples/` or the docs.
- A file included twice, not in a circle, also reports `Circular include detected`.
- Issue columns are characters for some messages and bytes for others.
