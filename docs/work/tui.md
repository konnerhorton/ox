# tui: a full-screen interface for browsing sessions and the summary

## Intent

### Goal
`ox <file> tui` opens a full-screen interface in the style of lazygit: a list of sessions on the left, and a main
pane that shows the summary panels until a session is selected, then that session's detail. `e` opens `$EDITOR` at
the selected session, and the interface reloads the log when the file changes. It ships beside the REPL, so the
author can use it for a while before the REPL is retired.

### Why
- The end state is two interfaces: the one-shot CLI (`ox <file> <command>`) and a full-screen TUI. The REPL goes away
  (decision 1). The one-shot CLI already covers running a plugin with arguments, `query`, `lint` and `add`, so the TUI
  only has to cover what the REPL is left doing: showing where training stands and letting you look around the log.
- `repl-summary` prints the panels once at startup and called that "the case for a full-screen version later, if it
  keeps feeling like it should stay on screen". Its decision 18 put a full-screen interface in a unit of its own,
  with the choice of prompt_toolkit full-screen or Textual left open.
- Browsing sessions and reading panels are what the author does at the REPL. Sessions are added through the CLI
  (`ox <file> add`) or by editing the file.
- The first unit is kept small on purpose, so that using it shows what the TUI needs next.

### What it shows
- **Sessions list:** every session in the log, newest first. One line each: date, name, and whether it's planned.
- **Main pane, home:** the `summary` builtin's panels, as configured in the log (`repl-summary`). The panels are a
  fixed home view and don't follow the selected session (decision 5).
- **Main pane, a session selected:** the session as `to_ox()` writes it, plus what changed since the previous session
  of the same name, worked out as `progress` does (decision 3).
- **Keys:** moving through the list, `e` to edit, a key back to home, quit, and a footer listing the keys.

### Constraints
- **Plain text is the source of truth** (SPEC "Core Principles"). The TUI reads the log and never writes it. Editing
  happens in `$EDITOR`, so ox keeps no second editor (decision 4).
- **Panels are plugin results, rendered as they are now.** The main pane shows `result_renderable()`'s `rich`
  output and the `summary` builtin's `PanelsResult`. No plugin changes, and the panels look the same as at the REPL.
- **One new dependency, Textual** (decision 2).
- **Testable headless.** Textual's `App.run_test()` drives the app in pytest: keys in, what's on screen checked.
- **A panel that fails, or a log that won't parse, doesn't crash the TUI.** A failing panel shows its one-line error,
  as at startup (`repl-summary` decision 21). A reload that fails keeps the last good log on screen and says why.
- **Records, never prescribes** (SPEC non-goal "Not a workout planner or coach"). The detail pane shows changes, with
  no verdict, as `progress` does.

### Out of scope
- **Retiring the REPL:** a later unit, `retire-repl`. It makes `ox <file>` open the TUI when there's a terminal,
  deletes the REPL code (loop, `help`, `reload`, `exit`, `quit`, the command completer) and updates SPEC "CLI". Until
  then `ox <file>` opens the REPL as it does now.
- **A command bar.** Running commands, with or without arguments, stays with the one-shot CLI.
- **More lists** (movements, plugins), and a movement's history in the main pane. Add them if using the TUI shows
  they're needed.
- **Panels that follow the selection** (for example `progress` around the selected session).
- **Changing a plugin's options in the TUI** (for example switching `srpe -o load` to `-o plot` with a key).
- **`add` from the TUI** (decision 10), a form for it, or editing inside the TUI.
- **Mouse support beyond what Textual gives by default; themes.**

### SPEC sections touched
- **"CLI":** the end state (one-shot CLI and TUI; the REPL is retired in a later unit), and the `tui` command. Which
  commands stay REPL-only doesn't change.
- **"Core Principles", "Non-Goals":** unchanged. A full-screen terminal interface is still a "CLI tool" (not a web
  app), and `$EDITOR` keeps the file the only place data is written.
- **Data model:** sessions gain the source file and line they were parsed from (`data.py`, `parse.py`), so `e` can
  open the right place. Includes make the file part of it: a session may come from an `@include`d file.
- **Other files:** `pyproject.toml` (the dependency), `docs/cli-reference.md`, `CHANGELOG.md`, `STATUS.md`.

### Decisions (intent review, 2026-11-25)
1. **The interfaces end as two: the one-shot CLI and a full-screen TUI.** The REPL is retired in its own unit once
   the TUI has been used. The author's direction, stated before this unit but not yet written in SPEC; this unit
   records it in SPEC "CLI".
2. **Textual, not prompt_toolkit's full-screen mode.** Textual widgets take `rich` renderables directly, so every
   plugin result and the panel layout carry over. prompt_toolkit would need them pre-rendered to ANSI, with
   scrolling, resizing and focus handled by hand. Textual also has a headless test driver, which answers
   `repl-summary`'s worry that a full-screen interface is "harder to test". The cost is the dependency, from the
   makers of `rich`. prompt_toolkit stays, for `add`.
3. **The session detail is the session as `to_ox()` writes it, plus the changes since the previous session of the
   same name.** That says more than the text alone, and `progress` already works the changes out. It is `to_ox()`
   output, not the source lines, so comments inside a session block don't show; `e` shows the source.
4. **Editing goes through `$EDITOR`.** `e` gives the terminal to the editor at the selected session's line, then
   takes it back and reloads. Chosen over an edit form: the file stays the one place data is edited, and there is no
   second editor to build and maintain.
5. **The panels are a fixed home view.** They don't follow the selected session. None of the plugins take a session,
   and a fixed view is simpler to build and to test.
6. **Only a sessions list in the first unit.** No movements list. Keep the first unit simple, then see what using it
   asks for.
7. **No command bar.** The one-shot CLI runs commands.
8. **Started as `ox <file> tui`,** a command that exists only in the one-shot form, while the REPL is still the
   default. Chosen over a flag, `ox --tui <file>`: a command needs no new CLI syntax, and `retire-repl` can drop it or
   keep it as an alias.
9. **Reload when the file changes,** by checking the modification times of the log and its includes on a timer,
   which needs no file-watching dependency. Edits made in another window, or with `ox <file> add` in another
   terminal, then show up without a key.
10. **No `add` in the TUI.** Sessions are added from the CLI (`ox <file> add`) or the editor, and decision 9 shows
    them. Handing the terminal to `add`'s prompts, as `e` does to the editor, was considered and left out for now.

### Notes for the spec (2026-11-25)
Facts checked in the code at checkpoint 3, for the spec and plan to start from:
- **Refactors the plan starts with** (also in `STATUS.md`): `progress`'s `_changes(prev, cur)`
  (`src/ox/builtins/progress.py:49`) is private and the detail pane needs it; `result_renderable`
  (`src/ox/cli.py:360`) renders every result as `rich` and belongs in a module of its own, since `cli.py` loses
  the REPL in `retire-repl`; `completion._session_name_index` (`src/ox/completion.py:134`) is already imported
  privately by `cli.py`, and the sessions list is close to it.
- **Source locations:** `TrainingSession` (`src/ox/data.py:313`) carries no file or line. `PluginDirective`
  already does (`file`, `line`, built in `parse.py`'s plugin directive processing from `node.start_point`), which
  is the pattern to follow, including for sessions from an `@include`d file.
- **Textual** is not yet a dependency.

Questions the spec has to settle:
- Whether single-line entries count as sessions in the list (they parse to `TrainingSession`), and how a planned
  one is marked.
- The key bindings, the key back to home, and the footer.
- How `e` passes the line to `$EDITOR` (`+N` works for vi, nano and micro, not every editor), and what happens
  when `$EDITOR` is unset.
- The reload timer's interval, and what the screen shows while a reload fails.
- The acceptance criteria, as `run_test()` checks.

## Spec

### Changes
- **SPEC "CLI":** the first bullet gains the end state: two interfaces, the one-shot CLI and the TUI, with the REPL
  retired in a later unit. A new bullet for `tui`: one-shot only, needs a terminal, reads the log and never writes it.
  Text in this commit.
- **`src/ox/render.py` (new):** `result_renderable`, `panel_body`, `_PanelRows` and `panels_renderable` move here from
  `cli.py` unchanged. `cli.py` imports them, so the REPL and the TUI render results the same way.
- **`src/ox/builtins/progress.py`:** `_changes` and its helpers move to a public `session_changes(prev, cur)` that
  `progress` and the TUI both call. `progress`'s output doesn't change.
- **`src/ox/data.py`, `src/ox/parse.py`, `src/ox/cli.py` (`_parse_single_file`, `_load_recursive`, `parse_file`):**
  - `TrainingSession` gains `file: Path | None` and `line: int | None`. Both are `None` by default and
    `compare=False`, so equality, `to_ox()` and the sessions that `add` builds don't change.
  - `TrainingLog` gains `files: tuple[Path, ...]`, the absolute path of every file read: the log first, then its
    includes in load order.
- **`src/ox/tui.py` (new):** the Textual app. `cli.py` imports it only when `tui` runs, so other commands don't pay
  for importing Textual.
- **`src/ox/cli.py`:** `tui` is a command, handled before `run_once`. Typed at the REPL prompt, it prints
  `tui works only from the shell: ox <file> tui` and returns 2.
- **`pyproject.toml`:** `textual` is added to `dependencies`, with a lower bound on a version that has `App.suspend()`
  and `App.run_test()`. The plan picks the exact version.
- **At close:** `docs/cli-reference.md` (a `tui` section), `CHANGELOG.md` Unreleased, `STATUS.md`.

### Decisions
1. **Every `TrainingSession` is in the list, single-line entries included.** They are sessions in the data model, and
   leaving them out would hide training from a list meant for looking around the log. Each line shows the date, the
   name or, with no name, the movement names joined by `, ` (dim), and `planned` (yellow) when `completed: false`.
   Lines are cut to the list's width with `…`.
2. **Newest first, by date.** Sessions on the same date show in reverse load order, so the one later in the file (or
   in a later include) comes first. Planned sessions dated in the future therefore sit at the top.
3. **The main pane follows the highlight, and `Esc` goes home.** The app opens on home with nothing highlighted. The
   first `↓`/`j` (or `↑`/`k`) highlights the newest session. Each move shows the newly highlighted session, with no
   `Enter` needed, as lazygit does. `Esc` clears the highlight and shows the panels again.
4. **Keys:** `↑`/`k` and `↓`/`j` move, `Home`/`End` and `PgUp`/`PgDn` jump, `e` edits, `Esc` goes home, `q` quits.
   `Tab` moves focus between the list and the main pane, and arrows scroll the main pane while it has focus. Textual's
   `Footer` lists `e edit`, `esc home` and `q quit`. Movement keys aren't listed in the footer.
5. **The detail pane:** a header line (the name, or `(no name)`, then the date, `planned` when it applies, and
   `file:line` with the path relative to the log's directory), then the `to_ox()` text, then the changes.
   - The previous session is the last completed session with the same name that sorts before this one, by date and
     then load order. For a completed session that is the session `progress` compares against.
   - A planned session is compared the same way, against the last completed one, so you see how the plan differs
     from what was last done. No verdict either way.
   - The changes are headed `Since <date>` and shown as a `movement | change` table from `session_changes`, with no
     colour for which way a change went. Instead of a table, the pane says `No changes.`, `First session named
     <name>.` or `No name, so nothing to compare.`
6. **Home shows the `summary` plugin's result, as the `summary` command would.** The app runs the registered
   `summary` with no arguments, so a user plugin named `summary` replaces it, as at the REPL. A `PanelsResult` shows
   through `panels_renderable` with its warnings above it in yellow, and a result with no panels says `No panels.`.
   Any other result type shows through `result_renderable`. If `summary` raises, the pane shows the error on one red
   line. 🟡 The config's `'enabled': False` doesn't hide home in the TUI: it says only whether the REPL prints the
   summary at startup. `retire-repl` decides what it means after that.
7. **`e` runs `$VISUAL`, else `$EDITOR`, as `<editor words> +<line> <file>`.** The editor value is split with
   `shlex`, so `EDITOR="code -w"` works as a command. The file and line are the highlighted session's (its `@session`
   line, or the single-line entry's line). On home, `e` opens the log itself at line 1. The app suspends with
   `App.suspend()`, runs the editor, and reloads as soon as it exits.
   - 🟡 `+N` is the only form the app passes. vi, vim, nvim, nano, micro, emacs and kak take it. Editors that don't
     (VS Code wants `-g file:line`) open the file but not the line. `docs/cli-reference.md` says so. A table of
     per-editor forms waits until someone needs it.
   - 🟡 With neither variable set, the status line says `set $EDITOR (or $VISUAL) to edit` and nothing runs. There is
     no fallback to `vi`, because choosing an editor for the user is worse than asking them to set one.
   - If the editor can't be started, the status line shows `couldn't run <editor>: <error>`. If it exits non-zero, the
     status line says `<editor> exited with <code>`, and the app reloads anyway.
8. **Reload polls `st_mtime_ns` once a second.** The app checks every path in `log.files`. A changed time, or a file
   that has gone missing, reloads the log through `load_log`, the same path the REPL's `reload` takes. Each reload
   records the new times, so the reload after `e` doesn't fire a second one on the next tick. 🟡 One second is quick
   enough that an edit in another window shows up while you're still looking, and costs a few `stat` calls. An
   include that was missing at load isn't watched, so creating it needs another change to the log, or `e`, before it
   shows. The interval is an attribute of the app, so tests can set it.
9. **Keeping the place across a reload.** If a session was highlighted, the highlight moves to the first session with
   the same file, date and name. With none, it moves to the same position in the list, kept within the list's bounds.
   If home was showing, home stays. The panels are recomputed on each reload.
10. **The status line, one line above the footer, shows the most urgent of these:**
    - after a failed reload: `reload failed: <error> (showing the log as of HH:MM:SS)` in red, until a reload
      succeeds;
    - a message from `e` (decision 7), until the next key;
    - the log's parse errors: `<n> parse error(s): run 'ox <file> lint'` in yellow;
    - otherwise nothing.

    A log with parse errors still loads, as at the REPL, so parse errors don't count as a failed reload.
11. **Starting:** `ox <file> tui` takes no arguments. Extra arguments print `Usage: ox <file> tui` and exit 2. Without
    a terminal on stdin and stdout, it prints `tui needs a terminal` and exits 1. A log that fails to load at start
    prints the error and exits 1 before the screen opens, since there's no earlier log to keep. Quitting exits 0.
12. **Layout:** the sessions list on the left, 36 columns wide (🟡), and the main pane in the rest. Both have a border
    and a title (`Sessions`, then `Summary` or the session's date and name). An empty log's list says `No sessions.`
13. **`_session_name_index` stays as it is.** The sessions list needs sessions, not names, so it doesn't use the index.
    `cli.py`'s private import of it goes away in `retire-repl`, along with `build_completer`. This drops the third
    refactor `STATUS.md` names.

### Acceptance criteria
Unless one says otherwise, each is checked with `App.run_test()` against a log written to `tmp_path`. That log has a
named session block, a second session of the same name with one changed movement, a planned session, a single-line
entry and an `@include`d file holding one session. Tests that edit use a fake editor runner in place of `App.suspend()`,
which the headless driver doesn't support.

1. **List:** every session shows, one line each. Order is newest first, with same-date ties in reverse load order.
   Unnamed sessions show their movement names, and planned ones show `planned`. The included file's session is there.
2. **Home at start:** the main pane shows each configured panel's title, with nothing highlighted. A log whose
   `summary` config names an unknown plugin shows that panel's one-line error, and the app keeps running.
3. **Detail:** `↓` highlights the newest session and the pane shows its header, its `to_ox()` text, and `Since
   <date>` with the changed movement's `before → after` row. A first session shows `First session named <name>.`, an
   unchanged one `No changes.`, an unnamed one `No name, so nothing to compare.`, and a planned one its changes
   against the last completed session of its name.
4. **Home again:** `Esc` clears the highlight and shows the panels.
5. **Edit command:** with `EDITOR="vim -u NONE"`, `e` on the included session runs
   `["vim", "-u", "NONE", "+<line>", "<abs path of the include>"]`, where `<line>` is the session's `@session` line.
   `$VISUAL` wins over `$EDITOR`. On home, `e` runs the editor on the log at `+1`.
6. **No editor:** with neither variable set, `e` runs nothing and the status line says
   `set $EDITOR (or $VISUAL) to edit`.
7. **Reload after edit:** a fake editor that appends a session to the log makes that session appear in the list once
   `e` returns. The next poll doesn't reload again: the load count goes up by exactly one.
8. **Reload on change:** appending a session to the included file and bumping its mtime with `os.utime`, then calling
   the app's poll method, makes the session appear without a key.
9. **Failed reload:** making `load_log` raise on the next reload, then triggering one, keeps the old list and pane and
   shows `reload failed: …`. Removing the fault and reloading again clears the message.
10. **Place kept:** with a session highlighted, a reload that adds an older session keeps the highlight on the same
    session. A reload from home stays on home.
11. **Parse errors:** a log with a syntax error opens, and the status line shows `1 parse error(s): run 'ox <file>
    lint'`.
12. **Quit:** `q` exits the app with return code 0.
13. **CLI (checked with click's `CliRunner`, not `run_test`):** `ox <file> tui extra` exits 2 with the usage line;
    `ox <file> tui` without a terminal exits 1 with `tui needs a terminal`; `tui` typed in the REPL's dispatch returns
    2 with `tui works only from the shell: ox <file> tui`.
14. **Source locations (checked in `test_parse`):** parsed sessions carry their absolute file and 1-based first line,
    including sessions from an include. `log.files` lists the log, then its includes. Two sessions differing only in
    `file`/`line` compare equal.
15. **No regressions:** `progress`'s and the REPL's output is unchanged. The existing `test_progress`,
    `test_summary_cli` and `test_panels` pass without edits beyond imports.
16. **Read-only:** after a session that moves, opens home, reloads and quits, with no editor run, the log's bytes and
    mtime are unchanged.

## Plan

Seven build commits, each with `uv run pytest` and `uv run ruff check src/ tests/` green. Steps 1–3 are refactors and
data changes that the TUI needs, with no visible change (Sonnet, one session). Steps 4–7 build the TUI (Opus, a new
session). AC numbers refer to `## Spec`'s acceptance criteria.

Facts for the build:
- **Textual is 8.2.8** (PyPI, 2026-06-30). Pin `textual>=8.2,<9`.
- **No async test plugin.** `App.run_test()` is async, and the dev group has no `pytest-asyncio`. The TUI tests stay
  sync and call `asyncio.run()` on an async helper, so the plan adds no dev dependency.
- **The headless driver can't suspend.** `App.suspend()` raises `SuspendNotSupported` there. The app runs the editor
  through one method, `run_editor(argv) -> int`, which wraps `self.suspend()` and `subprocess.run`. Tests replace that
  method with a fake.
- **Other callers of `process_node`:** `add.py:37` calls it too, so its new `file` argument defaults to `None`.

### 1. `tui: move result rendering into ox.render` (Sonnet)
- `src/ox/render.py` (new): `result_renderable`, `panel_body`, `_PanelRows`, `panels_renderable` and their imports,
  moved from `src/ox/cli.py:360-441` unchanged.
- `src/ox/cli.py`: imports them from `ox.render`. `render_result` stays, since it prints to the console.
- `tests/test_panels.py`: imports `panels_renderable` from `ox.render`.
- Tests: the existing suite, unchanged otherwise (AC 15).

### 2. `tui: make progress's change rows a public helper` (Sonnet)
- `src/ox/builtins/progress.py`: `_changes` is renamed to `session_changes`, and its docstring says the TUI uses it
  too. `_sets`, `_notation` and `_srpe` stay private helpers in the same module.
- Tests: `tests/test_progress.py` passes unchanged (AC 15). One direct test of `session_changes` covers a changed,
  an added and a dropped movement, and the `no changes` row.

### 3. `tui: record each session's source file and line` (Sonnet)
- `src/ox/data.py`: `TrainingSession` gains `file: Path | None = field(default=None, compare=False)` and
  `line: int | None = field(default=None, compare=False)`, documented in the docstring. `TrainingLog` gains
  `files: tuple[Path, ...] = ()`.
- `src/ox/parse.py`: `process_node(node, file=None)` passes `file` to `process_singleline_entry` and
  `process_session_block`. They set `file` and `line=node.start_point[0] + 1`, the pattern
  `process_plugin_directive` already uses.
- `src/ox/cli.py`: `_parse_single_file` passes `abs_path`. `_load_recursive` also returns the files it read, the log
  first and then includes in load order (missing and circular includes aren't added). `parse_file` sets
  `TrainingLog.files`.
- Tests: `tests/test_parse.py` checks that a block session and a single-line entry carry their file and 1-based
  line, and that two sessions differing only in `file` and `line` compare equal. `tests/test_integration.py` (the
  include tests) checks that an included session carries the include's path and that `log.files` lists the log, then
  the include (AC 14).

### 4. `tui: add ox <file> tui with the sessions list and home` (Opus)
- `pyproject.toml`: adds `textual>=8.2,<9` to `dependencies`, then `uv lock`.
- `src/ox/tui.py` (new):
  - `OxApp(App)` takes the file and the loaded `(log, db, ctx)`, with the layout in decision 12 and a `ListView` of
    sessions ordered and labelled as in decisions 1 and 2. The list helpers are pure functions, so tests can reach
    them without the app: `ordered_sessions(log)` and `session_label(s)`.
  - Home is a `VerticalScroll` holding a `Static`. It shows the registered `summary`'s result, run the way
    `run_plugin` does but returning the result instead of printing it (decision 6). The rendering comes from
    `ox.render`.
  - Bindings: `q` quits and `Tab` moves focus. The `Footer` goes in now, and a status-line `Static` sits above it,
    empty for now.
  - `run(file) -> int` loads the log and runs the app.
- `src/ox/cli.py`, in `cli()` before `run_once`, handles `command == "tui"`: extra arguments print the usage and exit
  2; without a terminal (`sys.stdin.isatty() and sys.stdout.isatty()`) it prints `tui needs a terminal` and exits 1;
  a load error exits 1. `ox.tui` is imported only here. `run_command` handles `tui` with the "works only from the
  shell" message and returns `USAGE`, and the REPL loop doesn't print its `Type 'help'` hint after it. The click
  docstring lists `tui`.
- `tests/test_tui.py` (new): a `tui_log(tmp_path)` fixture with the log the spec describes (two sessions of one name
  with one movement changed, a planned session, a single-line entry, an include holding one session, a `summary`
  config with an unknown plugin's panel). The sync tests wrap `asyncio.run(...)` around `run_test()`.
- Tests: AC 1 (list order and labels, through the `ListView`'s items), AC 2 (panel titles and the unknown plugin's
  error on home), AC 12 (`q`, then `app.return_code == 0`), AC 13 (in `tests/test_cli_oneshot.py` with
  `CliRunner`).

### 5. `tui: show the highlighted session's detail` (Opus)
- `src/ox/tui.py`:
  - The list starts with no highlight. The first move highlights the newest session (decision 3), and
    `on_list_view_highlighted` swaps the main pane to the detail. `Esc` clears the highlight and shows home.
  - `previous_session(log, s)` finds the session to compare against (decision 5), and `detail_renderable(log, s,
    root)` builds the pane from it: header, `to_ox()` text, then `Since <date>` with a table from
    `progress.session_changes` through `result_renderable(..., footer=False)`, or one of the three sentences.
  - The pane title changes between `Summary` and `<date> <name>`. Bindings for `j`/`k`, `Home`/`End`, `PgUp`/`PgDn`.
- Tests: AC 3 (each case: changed, first, no changes, unnamed, planned) and AC 4. `previous_session` gets unit tests
  for date ties and planned sessions.

### 6. `tui: reload when the log or an include changes` (Opus)
- `src/ox/tui.py`:
  - `poll_interval = 1.0`, with `set_interval` started in `on_mount`. `check_for_changes()` compares `st_mtime_ns`
    for each path in `log.files` against the times recorded at the last load. A missing file counts as a change.
  - `reload()` calls `load_log`, then closes the old db. On an exception it keeps everything and sets the red status
    (decision 10). On success it records the new times, rebuilds the list, keeps the place (decision 9) and
    recomputes home.
  - The status line shows the reload failure, else the parse-error count, else nothing.
- Tests: AC 8 (append to the include, `os.utime`, call `check_for_changes()`), AC 9 (monkeypatch `ox.tui.load_log`
  to raise, then restore it), AC 10, AC 11, AC 16 (bytes and `st_mtime_ns` unchanged after moves, home, a reload and
  `q`).

### 7. `tui: open $EDITOR at the highlighted session` (Opus)
- `src/ox/tui.py`:
  - `editor_command(env, file, line) -> list[str] | None` is a pure function that applies `$VISUAL` then `$EDITOR`,
    `shlex.split` and `+<line>`.
  - The `e` binding builds the command from the highlighted session (or the log at line 1 on home) and calls
    `run_editor`. It sets the status messages in decision 7 for a missing editor, an `OSError` and a non-zero exit,
    then calls `reload()`. A transient message clears on the next key.
- Tests: AC 5 (a fake `run_editor` records argv; `editor_command` gets unit tests for `$VISUAL` winning and a
  multi-word editor), AC 6, AC 7 (a fake editor that appends a session, with a reload counter that goes up by one
  after a following `check_for_changes()`).
- Close-out:
  - `docs/cli-reference.md`: a `tui` section with its keys, the `+N` editor note and reloading.
  - `CHANGELOG.md` Unreleased: `ox <file> tui`.
  - `STATUS.md`: `tui` under Done, and Next set to `retire-repl`, to start once the TUI has been used for a while.
  - `CLAUDE.md`: `tui.py` and `render.py` in the project structure. A convention that TUI tests replace `run_editor`
    because the headless driver can't suspend, and wrap `run_test()` in `asyncio.run`.
  - `docs/work/TODO.md`: anything this unit deferred with a trigger: per-editor line forms, watching missing
    includes, what `'enabled'` means after `retire-repl`.
  - Check whether a checkpoint is due (the last one was 3, one unit back).

### Verification
After step 7, run `uv run pytest` and `uv run ruff check src/ tests/`. Then open `uv run ox examples/advanced.ox tui`
in a real terminal and look at the result: the list, home panels at a normal and a narrow width, a session's detail,
`e` with `$EDITOR=micro`, and an edit made in another window that shows up within a second.

### Notes from the build
- **A failed reload records the files' times too,** so it isn't retried every second until a file changes again.
  Decision 8 said only that each reload records them.
- **`OxApp` keeps the log as `ox_log`:** `App.log` is Textual's logger and has no setter.
- **`ListView` moves to the last item on `↑` with nothing highlighted;** `SessionList` overrides it so either first
  move highlights the newest (decision 3). `Home`/`End`/`PgUp`/`PgDn` scroll a `ListView` without moving the
  highlight, so `SessionList` binds them to move it.
- **Textual's command palette is off** (`ENABLE_COMMAND_PALETTE = False`), or the footer also lists `^p palette`.
- **The status line and the REPL hint print the real file,** `run 'ox <path> lint'` and `ox <path> tui`, where the
  spec wrote `<file>`. The usage line stays `Usage: ox <file> tui`.
- **A `$EDITOR` whose quoting doesn't parse** shows `couldn't read $VISUAL or $EDITOR: <error>` and runs nothing.
- **Single-line entries hold one movement,** so the test fixture's entry is `2026-11-08 T squat: 100kg 5x5`.
