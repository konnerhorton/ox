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
