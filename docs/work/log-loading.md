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

## Spec

### Changes
- **SPEC:** a new section "Loading", and in "CLI" what `lint` shows and when the TUI reloads. Text in this commit.
- **`src/ox/load.py` (new):** reading files, the unclosed-block check, includes, what's left out, repeated names,
  plugins and the database.
- **`src/ox/plugins.py`:** loading builds and returns a registry; `run_command` reads it from the context.
- **`src/ox/cli.py`, `src/ox/tui.py`:** hold a `LoadedLog`. The loading code, the globals' readers and
  `restore_plugins` go.
- **`src/ox/data.py`, `src/ox/lint.py`:** `Diagnostic` becomes `Issue`, with a file and the lines left out.
- **At close:** the docs the intent lists; TODO #28 and #31 deleted.

### Decisions
Numbered on from the intent's. Approved in the spec review, 2026-12-25; 🟡 marks a detail that was first proposed here.

13. **What a `LoadedLog` holds:** the main file, the parsed log, the database, the plugin registry, every issue, and the
    paths to watch. It hands out the `PluginContext`, which gains the registry. There is one list of issues, and the
    parsed log's is the same one.
14. **Errors and warnings:**

    | Issue | Kind | What's left out |
    |---|---|---|
    | Syntax error, or an unclosed block | error | the entry |
    | A date, time or duration that doesn't exist | error | the entry |
    | A repeated stored query or movement definition | error | the later one |
    | An include that's missing, a folder, unreadable or not UTF-8 | error | that file |
    | An include of a file already loaded 🟡 | warning | nothing: `<path> is already loaded; this include is ignored` |
    | A plugin file that's missing, raises, or doesn't register exactly one valid plugin | error | that plugin |
    | A plugin config that doesn't parse | error | that config |
    | A plugin config repeated, or for an unknown plugin 🟡 | error | that config |
    | Today's other lint warnings (repeated header, sRPE out of range, list lengths) | warning | nothing |

    - A repeated config was a warning in `lint`. It's an error now because something is left out, which is what makes an
      issue an error.
    - A tag repeated within one definition is dropped with no issue.
    - A user plugin may still replace a builtin, with no issue. When two plugin files register the same name, the first
      wins and the second is an error. 🟡 Today the second wins.
    - `summary`'s config warnings aren't issues: the plugin raises them when it runs, and they show where they do now.
15. **The lines left out** are the entry's own, `(line 3 left out)` or `(lines 41–43 left out)`. An entry with several
    errors gives an issue for each, with the same lines. Issues about an include or a plugin name no lines.
16. **An unclosed block:**
    - "Blank" includes lines of only spaces and tabs. The rule holds for `@session`, `@movement` and `@template`.
    - The issue is at the block's first line. It says `` `@session` block is missing `@end` ``, or
      `` Blank line inside a `@session` block `` when an `@end` comes before the next entry.
    - The lines left out run from the block's first line to the last non-blank one before the next entry, which is a
      line starting with a date or `@session`, `@movement`, `@template`, `@include` or `@plugin`. Stray lines after the
      blank one are therefore part of the same issue, not one each.
17. **Load order** is a file's own entries, then each of its includes in turn, as now. Issues are listed in the same
    order, by line within a file.
18. **`lint` prints one line per issue:** `<path>:<line>:<column>: <message>`, with `warning: ` before a warning's
    message, never wrapped.
    - 🟡 The column counts characters from 1, as editors do. Today's starts at 0.
    - With none it prints `No issues found.` Exit codes stay: 1 if any issue is an error, else 0.
19. **What other commands say,** on stderr, or on the TUI's status line:
    - `2 errors: parts of the log are left out. Run 'ox <file> lint'.` 🟡 "Parts of the log", not "some entries",
      because it may be a plugin or an include. The command is written as `log_argument` writes it, as now. In the REPL
      it is `Run 'lint'.`
    - With only warnings: `1 warning. Run 'ox <file> lint'.` With both: `2 errors, 1 warning: parts of …`.
    - The command still runs, and its exit code doesn't change.
20. **When the main file can't be read,** `load_log` and `parse_file` raise one error type whose message names the path
    and the reason. One-shot commands and `tui` print it and exit 1; a reload shows it and keeps the old log. Any other
    exception is a bug in ox, and also leaves the old log as it was.
21. **The TUI watches** the files read, the includes it couldn't read and the plugin files, and reloads when any of them
    changes, appears or goes missing. Modules that a plugin file imports aren't watched.
22. **`add` checks what's typed with the function the loader uses to read a file's text,** 🟡 so a line `add` accepts
    always loads. It takes text and gives entries and issues, running `ox.lint`'s checks inside; it opens no files,
    loads no plugins and builds no database. It replaces `add.py`'s own copy of that step (`_parse`). The linter alone
    isn't enough: it passes `2025-02-30`, and `add` needs the parsed session to preview and write.

### Acceptance criteria
"Loads" means through `load_log`. Logs are written to `tmp_path`.

1. **No issues, no change:** for `examples/example.ox` and `examples/advanced.ox`, the parsed sessions, notes,
   weigh-ins, queries and definitions, and every database table's rows, equal those from before this unit. (Checked by
   hand on the author's log as well; nothing from it is committed.)
2. **One bad entry:** each case that loses the whole log in Findings now loads, with one error at the right line and
   every other entry present. A repeated tag gives no issue.
3. **No guesses:** each row of the Findings table, in a block and as a single line where it can be one, leaves out the
   whole entry and loads the entries before and after it.
4. **Unclosed block:** a session with no `@end`, followed by (a) a blank line and a session, (b) a session directly,
   (c) a single-line entry directly, (d) the end of the file, gives one error whose lines are its own, and everything
   after it loads. The same holds for `@movement` and `@template`.
5. **Blank line inside:** a session with a blank line before its last movement gives one error, `Blank line inside …`,
   covering all of it through `@end`. The next entry loads.
6. **Circuit:** a session with `squat`, `dip`, `squat` loads three entries in that order.
7. **Repeated names:** with two queries of one name, `query <name>` runs the first; with two definitions, the first's
   tags are used. The error names the first's file and line, in one file and across an include.
8. **Includes:** a missing file, a folder and a file that isn't UTF-8 each give one error at the `@include` line, and
   the rest loads. A circle, and a file included twice, each give one warning, and its entries load once.
9. **Issue in an include:** the issue has the include's path and its line there.
10. **Plugins:** a plugin file that is missing, raises on import, raises in `register()`, has no `register`, or
    registers two gives one error at its `@plugin` line, nothing on stderr from Python, and the rest loads. So does each
    config error in decision 14.
11. **Separate registries:** with two logs loaded, one with a user plugin, the plugin runs in the first's context and is
    unknown in the second's, whichever loaded last.
12. **Failed load:** `load_log` on a missing file, a folder and a file that isn't UTF-8 raises the one error type, and
    the message has the path. After a failed reload, in the REPL and in the TUI, the old log's user plugin still runs.
13. **`lint` output:** matches decision 18 exactly for an error, a warning and an issue in an include, with `é` earlier
    on the line and with a path longer than the terminal is wide. Exit codes are 1, 0, and 0 with no issues.
14. **Other commands:** decision 19's three messages, on stderr, with stdout and the exit code those of the command. The
    TUI's status line says the same.
15. **`add`:** on a log ending in a session with no `@end`, the new session is written and loads.
16. **TUI watching:** creating a missing include, and editing, removing and creating a plugin file, each reload it.
17. **No globals:** `ox.plugins` has no `PLUGINS`, `USER_PLUGINS` or `LOAD_WARNINGS`, and no test clears or restores a
    registry.
18. **Imports:** importing `ox.load` or `ox.tui` imports neither `ox.cli` nor `prompt_toolkit`, and importing `ox.load`
    doesn't import Textual.
19. **Docs:** the API reference's first example runs as written.
20. **LSP:** its tests pass with only the rename.
21. **Damage costs one entry:** for lines throughout the example logs, cutting a line in half, adding text to it,
    opening a quote, dropping its colon, deleting it or blanking it leaves every other entry loaded as before. (Added
    with the plan.)
22. **No regressions:** other existing tests pass, changed only for imports, the registry, and the messages and rules
    above. Ruff passes.

## Plan

Eight build commits, each with every test file and `uv run ruff check src/ tests/` green. Steps 1–3 move and rename
code, and the existing tests decide them (Sonnet, one session). Steps 4–8 change what loads and what's said (Opus, a new
session). AC numbers refer to `## Spec`'s acceptance criteria.

Facts for the build (checked 2026-12-25):
- **Skipping bad top-level nodes isn't enough.** `node.has_error` picks out the damaged entry, and single-line entries
  never harm their neighbours. But cutting a line short or dropping its colon made the parser take in the next session
  as well in 91 of 395 cases, each inside a block that has its `@end`.
- **Checking blocks one at a time fixes that.** After the unclosed blocks are blanked out, parse the file. If anything
  has an error, parse each closed block by itself, blank out the bad ones and parse the file again. A prototype lost no
  other entry in 1,652 damaged versions of the example logs. On the author's log it gives the same nodes as today, in
  18 ms, or 43 ms with an error.
- **Blank lines out, don't remove them,** so line numbers hold. A block parsed by itself needs its first row added back.
- **`process_node` raises `AttributeError` on a node with an error** (`run: PT`), so skip those before calling it. On a
  sound node it raises `ValueError` for values that don't exist.
- **The LSP shares `collect_diagnostics`,** and its tests expect a repeated plugin config to be a warning. So the
  `@plugin` checks in `lint.py` become a separate function: the LSP calls both, the loader only the text checks.
- **`run_command` already takes the context,** so `summary` and the other builtins need no change in step 3.
- **The unknown-command hint runs after the log is closed** (`cli()`, `src/ox/cli.py:745`) and reads `PLUGINS`. It has
  to move into `run_once`, where the loaded log still is.
- **`rich` wraps at the terminal's width.** Lines holding a path print with
  `markup=False, highlight=False, soft_wrap=True`, as `_print_message` does.
- **The suite takes about 25 seconds, nearly all of it `tests/test_tui.py`.** Run test files in a few `pytest` processes
  at the same time, and run every file.

Before step 1, write a script in the scratchpad that dumps the parsed entries and every database table for
`examples/example.ox`, `examples/advanced.ox` and the author's log, and keep its output from this commit. Compare after
each step (AC 1). Neither the script's output nor anything else from the author's log is committed.

### 1. `log-loading: call a diagnostic an issue` (Sonnet)
- `src/ox/data.py`: `Diagnostic` becomes `Issue`, and `TrainingLog.diagnostics` becomes `issues`.
- `src/ox/lint.py`: `collect_diagnostics` becomes `collect_issues`, and `_plugin_diagnostics` becomes `plugin_issues`.
- `src/ox/lsp.py` changes only its imports and uses: "diagnostic" is the LSP's own word for what it publishes.
- Callers and tests, `tests/smoke.py` included. No printed text changes yet.

### 2. `log-loading: move loading into ox.load` (Sonnet)
- `src/ox/load.py` (new): `parse_file` and `load_log`, moved from `src/ox/cli.py:95–272`. The 8-tuples become a private
  dataclass that a file's result is added to.
- `LoadedLog` (frozen): `file`, `log`, `db`, `ctx`, and `issues`, which is the log's. `load_log` returns it.
- `src/ox/cli.py`: `Session` holds a `LoadedLog` and its `add` prompt session. `src/ox/tui.py`: `OxApp` takes one too,
  and has its own error console, so it no longer imports `ox.cli`.
- Tests: imports in the test files that use `parse_file` or `load_log`; `tests/test_load.py` (new) with AC 18.

### 3. `log-loading: keep the plugin registry on the loaded log` (Sonnet)
- `src/ox/plugins.py`: `PLUGINS`, `USER_PLUGINS` and `LOAD_WARNINGS` go. `load_plugins(directives)` returns the plugins
  by name, which of them are the user's, the configs, and the warnings. `builtin_plugins()` returns only the builtins.
  `PluginContext` gains `plugins`, last and empty by default, and `run_command` reads it.
- `src/ox/load.py`: `LoadedLog` gains `user_plugins` and `plugin_warnings` (until step 6).
- `src/ox/cli.py`: `known_command`, `build_completer`, the load messages, `show_plugin_list`, `dispatch` and
  `print_startup_summary` read the loaded log. The unknown-command hint moves into `run_once`.
- `src/ox/tui.py`: `restore_plugins` and the code around it go.
- Tests: AC 11, AC 17, and AC 12's old plugin still running after a failed reload, in the REPL and the TUI.
  `tests/test_plugins.py` checks what `load_plugins` returns. Files that only look up a builtin use `builtin_plugins()`
  or their context's `plugins`.

### 4. `log-loading: leave out entries with errors` (Opus)
- `src/ox/data.py`: `Issue` gains `file` and `left_out`, the first and last line left out, or None.
- `src/ox/load.py`: `parse_text(text, file=None)` gives the entries, the include and plugin directives, and the issues:
  1. Find unclosed blocks by line (decision 16) and blank them out.
  2. Parse, and check the closed blocks one at a time if anything has an error (Facts).
  3. Report each bad node with its lines. A `ValueError` from `process_node` is an error at the entry's first line,
     `Can't read this entry: <reason>`.
- `parse_file` then drops repeated queries and definitions in load order. It knows where each one was, so the data
  structures don't gain a location.
- `src/ox/parse.py`: a tag repeated in one definition is dropped.
- `src/ox/lint.py`: every column counts characters.
- `src/ox/add.py`: `_parse` goes, and `parse_text` takes its place.
- Tests: AC 2–7 and AC 21 in `tests/test_load.py`, AC 15 in `tests/test_cli_add.py`, and `add` refusing a line whose
  value doesn't exist in `tests/test_add.py`. AC 21 takes a sample of lines, to stay within a few seconds. Existing
  tests that expected a guessed value change.

### 5. `log-loading: report files that can't be read` (Opus)
- `src/ox/load.py`: `LoadError`, raised for the main file: `can't read <path>: <reason>`. For an include the same reason
  is an error at its `@include` line, and a file already loaded is a warning there.
- `src/ox/cli.py`, `src/ox/tui.py`: at the start they catch `LoadError` only, so a bug in ox shows its traceback. A
  reload catches everything, to keep the old log.
- Tests: AC 8, AC 9 and the rest of AC 12. `tests/test_integration.py`'s circular and missing include tests change.

### 6. `log-loading: report plugin problems as issues` (Opus)
- `src/ox/plugins.py`: `load_plugins` returns issues, at the directive's line, for each plugin row of decision 14. The
  first plugin file to register a name wins, and replacing a builtin says nothing. The `logging` calls go.
- `src/ox/load.py`: adds them to the log's issues and sorts the whole list by load order and line. `plugin_warnings`
  goes.
- `src/ox/lint.py`: the text checks and `plugin_issues` separate, and only the LSP calls both (AC 20).
- Tests: AC 10 in `tests/test_plugins.py`.

### 7. `log-loading: say what was left out` (Opus)
- `src/ox/render.py`: `issue_line(issue)` for `lint`, and `issue_counts(issues)` for decision 19's text without the
  command to run, which each caller adds.
- `src/ox/cli.py`: `run_lint`, the load messages and the one-shot warning. `src/ox/tui.py`: the status line shows the
  counts, then the first `summary` config warning.
- Tests: AC 13 and AC 14, in `tests/test_lint.py`, `tests/test_cli_oneshot.py` and `tests/test_tui.py`.

### 8. `log-loading: watch missing includes and plugin files` (Opus)
- `src/ox/load.py`: `LoadedLog.watched`, every file read or tried, plugin files included. `src/ox/tui.py` polls it in
  place of `log.files`; `file_times` already copes with a missing file.
- Tests: AC 16 in `tests/test_tui.py`.
- Close-out:
  - `docs/api-reference.md`: the import (AC 19), `issues`, `PluginContext.plugins`. `docs/cli-reference.md`: `lint`, the
    messages, exit codes, what the TUI watches. `docs/plugins.md`: which config or plugin file wins, and where problems
    show. `docs/editor-support.md`: what `ox lint` finds that the editor doesn't.
  - `CHANGELOG.md` Unreleased: entries with errors are left out, one mistake no longer stops the log loading, `lint`'s
    new format, and **Changed:** the `parse_file` import, the first of two plugin files with one name wins.
  - `STATUS.md`: loading under Done, Next starting at `quick-add`. Last checkpoint: 3, four units back, so suggest one.
  - `CLAUDE.md`: `load.py` in the project structure; the note that `PLUGINS` is a global registry goes.
  - `docs/work/TODO.md`: delete #28 and #31.
  - `SPEC.md` "Loading" and "CLI": check them against what was built. The spec commit already changed them.
  - Claude's memory: the note on loading the author's log from a script names `ox.cli.load_log`.

### Notes from the build
- All eight steps were built on Opus, at the author's request.
- **Step 4 checks every entry by itself, not only the blocks.** The text is cut into units by line: a block, an
  `@plugin` directive, a line starting with a date or `@include`, or a run of lines that belong to nothing. With an
  error anywhere, each is parsed alone. So one rule gives every issue its lines, and a session missing its `@session`
  line is one error, not one per line.
- **An `@plugin` config that reaches another entry is missing its closing quote,** and is left out like an unclosed
  block. Its config could otherwise run to the next `"` and take in the entries between.
- **`2025-01-10 T squat:` with nothing after it** passes the grammar and crashed the load. It's an error now, as is a
  number too large for the database.
- `lint.py`'s text checks and `plugin_issues` were separated in step 4, not step 6, because the text checks now run on
  one entry at a time.
- AC 21 on every line of both example logs, and a sample of the author's: 6,311 damaged versions, no other entry lost.
  Loading the author's log takes 0.3 s to parse, with or without an error.

### Verification
After step 8, run every test file and Ruff, and compare the dumps (AC 1). Then, on a scratch copy of
`examples/advanced.ox` with an include and a plugin file, make one mistake of each kind in decision 14 and read the
output in a real terminal: `ox <file> lint`, `ox <file> volume -m squat`, the REPL's load lines and `reload`, and `ox
<file> tui` at 80 columns, creating the missing include while it's open. Last, `ox lint` on the author's log should
print `No issues found.`
