# default-log: run ox from anywhere

## Intent

### Goal
`ox` finds the log by itself, so commands work from any folder without naming the file. A user-level config file holds
the log's path:

```toml
# ~/.config/ox/config.toml
log = "~/logs/training.ox"
```

```
ox mix --since 4w         run a command on the default log
ox edit                   open the default log in $EDITOR
ox other.ox mix           use another log this once
```

### Why
- The author has been using jrnl and topydo, and wants ox to feel like them: short commands, run from anywhere,
  against one known file. Naming the log every time is what stands in the way.
- It is small and helps every later unit, so it goes before `tui-panels`.

### Constraints
- **The config file is a pointer, not a second home for settings.** The test for a setting: would it still be true if
  the log moved to another computer? If so, it goes in the `.ox` file. Panels, their order, movement groups and plugin
  configs therefore stay in the log (SPEC "Plugins": settings travel with the log and lint can check them).
- **Naming a log still works** and wins over the config file.
- **Includes and `@plugin` files keep resolving relative to the file that names them,** so the current folder doesn't
  matter. This holds today.
- **ox never writes the config file** in this unit.
- **No new dependencies:** `tomllib` is in the standard library.

### Out of scope
- `quick-add`: one-line `ox add "<line>"` and `ox last` (TODO #30).
- Bare `ox` opening the TUI: that is the goal once the REPL goes (`retire-repl`). Until then bare `ox` opens the REPL.
- Named logs, as jrnl has. `@include` covers splitting one log over several files. Included sessions count in every
  analysis, so it isn't a way to keep a separate log.
- Other settings in the config file (editor, colours). The file can take them later.

### SPEC sections touched
- "CLI": "The log is always the first argument. There is no default log and no user-level config file." is reversed.
  The usage line and exit codes change to match.
- "Plugins": unchanged. What belongs in the config file and what in the log is stated in "CLI".
- Other files: `src/ox/cli.py`, `src/ox/tui.py`, `docs/cli-reference.md`, `docs/getting-started.md`, `README.md`,
  `CHANGELOG.md`, `STATUS.md`. TODO #23 is resolved and deleted.

### Decisions (intent review, 2026-12-23)
1. **A config file, with one log in it.** Not several named logs.
2. **`ox edit` opens the log in `$EDITOR`.**
3. **Bare `ox` will open the TUI,** in `retire-repl`.
4. **The first argument is a log if it ends in `.ox` or contains a path separator; otherwise it's a command.** The rule
   doesn't look at what files exist, so a file or folder named `mix` can't change what `ox mix` does. It breaks one
   thing that works today: a log with another extension in the current folder has to be written `./training.txt`. The
   unknown-command error says so when a file of that name exists.
5. **The path is `$XDG_CONFIG_HOME/ox/config.toml`, else `~/.config/ox/config.toml`,** on every platform. `~` expands,
   and a relative `log` path is relative to the config file.
6. **No environment variable for the log** (TODO #23's other option). One way to set it is enough until someone needs a
   second.
7. **Problems are errors that name the config file** and exit 2: no config file and no log named (the message shows
   the line to write), invalid TOML, no `log` key, a `log` that doesn't exist. An unknown key is a warning.
8. **`ox edit` opens at the end of the log,** where `add` appends.

### Findings for the spec (2026-12-23)
- `cli()` (`src/ox/cli.py`) declares `file` as a required click argument with `exists=True`, so click rejects
  `ox mix` before any ox code runs. The argument has to become optional and be sorted out by ox.
- `editor_command` (`$VISUAL`, else `$EDITOR`, then `+<line> <file>`) lives in `src/ox/tui.py`, which imports Textual.
  `ox edit` needs it too, so it moves to a module without that import.
- `edit` joins the command names a plugin of the same name would clash with, like `add` and `lint`.

## Spec

### Changes
- **SPEC "CLI":** the default log, the config file, the rule for telling a log from a command, `edit`, and what exits
  2. Text in this commit.
- **`src/ox/config.py` (new):** finds the config file, reads it, and returns the log's path and any warnings, or raises
  an error whose message names the config file.
- **`src/ox/editor.py` (new):** `editor_command` moves here from `src/ox/tui.py` unchanged, and the TUI imports it.
- **`src/ox/cli.py`:** `FILE` becomes optional, ox decides whether the first argument is a log, and `edit` is a command,
  handled before the log loads, as `tui` is.
- **`src/ox/tui.py`:** its usage line and its `ox <file> lint` hint (decisions 13 and 15).
- **`tests/conftest.py`:** every test gets an empty `XDG_CONFIG_HOME`, so the suite never reads the developer's own
  config or log.
- **At close:** the docs the intent lists, and TODO #23 deleted.

### Decisions
Numbered on from the intent's. Approved in the spec review, 2026-12-23.

9. **Only the first argument is tested** (decision 4). It is a log if it ends in `.ox`, exactly as written, or contains
   `/` (on Windows, `\` too). What follows a log is the command, and what follows a command is its arguments, so
   `ox mix other.ox` passes `other.ox` to `mix`. `ox --help` and `ox --version` need no log and no config file.
10. **The config file is read only when no log is named.** A broken config file can't get in the way of
    `ox other.ox mix`, and its warnings don't show there.
11. **Bare `ox` opens the REPL on the default log.** Every command that takes a log, `tui`, `add` and `lint` included,
    works on the default log as it does on a named one. In messages the default log shows as its full path, so `add`'s
    `Append to …?` says which file it will write.
12. **Reading the config file:**
    - An empty or relative `$XDG_CONFIG_HOME` counts as unset, as the XDG specification asks.
    - `~` expands in `log`; `$VARS` don't.
    - If the config file's `log` value is a relative path (`log = "training.ox"`), it starts from the folder the config
      file was found in. If the config file is a symlink (into a dotfiles repo, say), that is the symlink's folder, not
      its target's.
    - This is only about the `log` value. `@include` and `@plugin` paths inside a log still start from the folder of
      the file that names them, never from the config file's.
13. **`ox [FILE] edit` runs the editor and nothing else.** It doesn't parse the log, so it can open a log that fails to
    load.
    - The command is `editor_command`'s, with the log's resolved path. The line is the file's last line, or 1 if the
      file is empty. Included files aren't opened.
    - Exit 0 when the editor exits 0. Exit 1, with a message on stderr, when neither variable is set
      (`set $EDITOR (or $VISUAL) to edit`), the variable's quoting doesn't parse, the editor can't be started
      (`couldn't run <editor>: <error>`) or it exits non-zero (`<editor> exited with <code>`). These are the TUI's
      messages.
    - Extra arguments print `Usage: ox [FILE] edit` and exit 2. `tui`'s usage line becomes `Usage: ox [FILE] tui`.
    - No terminal check, unlike `tui`: `$EDITOR` may open its own window.
    - Only from the shell. At the REPL prompt it prints `edit works only from the shell: ox <file> edit`, as `tui`
      does, because the REPL is being retired. ox's `edit` wins over a plugin of that name.
14. **Errors, all on stderr with exit 2:**

    | Problem | Message |
    |---|---|
    | No log named, no config file | the three lines below |
    | Config file can't be read | `<config>: can't read it: <error>` |
    | Invalid TOML, or not UTF-8 | `<config>: not valid TOML: <error>` |
    | No `log` key | `<config>: no log set. Add a line like: log = "~/logs/training.ox"` |
    | `log` isn't a string, or is empty | `<config>: log must be a path in quotes` |
    | `log` doesn't exist, or is a folder | `<config>: log is <path>, which doesn't exist` (or `which is a folder`) |
    | A named log doesn't exist | click's message, as today |

    ```
    No log named, and no config file at /home/me/.config/ox/config.toml.
    Name a log: ox training.ox mix
    Or create the config file with this line: log = "~/logs/training.ox"
    ```

    - An unknown key warns, `<config>: unknown key: <key>`, one line each on stderr. The command still runs and the
      exit code doesn't change.
    - A named log that is a folder also exits 2 with click's message. Today it fails while loading, with exit 1.
15. **The hint for a log without `.ox`** (decision 4). When the first argument was taken as a command and a file of that
    name is in the current folder, `Unknown command` is followed by
    `To use the file training.txt as the log, write ./training.txt`. The same line follows any config file error, since
    someone who upgrades and types `ox training.txt mix` has no config file yet and would otherwise never see it.
    - Commands that ox prints for the user to run (`ox <file> tui`, `ox <file> lint`) must pass the same rule. Python's
      `Path` drops the `./`, so ox puts it back when the name needs it.

### Acceptance criteria
Tests run `cli` through click's `CliRunner` with `XDG_CONFIG_HOME` in `tmp_path`, from a current folder that holds
neither the log nor the config file unless the criterion says so. "Default log" means a config file that names a log.

1. **Default log:** `ox volume -m squat` exits 0 and its stdout equals `ox <log> volume -m squat`'s. The same holds for
   `lint`, `plugins`, `tables` and `query "SELECT 1 AS x"`.
2. **REPL:** bare `ox` opens the REPL on the default log.
3. **Writing:** `ox add`, through a prompt_toolkit pipe input, appends to the default log, and its prompt shows the
   log's full path.
4. **TUI:** `ox tui` calls the TUI's `run` (replaced by a fake) with the default log's path. `ox tui extra` exits 2
   with `Usage: ox [FILE] tui`.
5. **A named log wins:** with a default log set, `ox other.ox query …` reads `other.ox`. With a config file that is
   invalid TOML, or has an unknown key, it still exits 0 with nothing about the config file on stderr.
6. **Log or command:** `other.ox`, `./training.txt` and an absolute path without `.ox` are each taken as the log. With
   a file, then a folder, named `volume` in the current folder, `ox volume -m squat` still runs the plugin on the
   default log. `ox volume other.ox` treats `other.ox` as an argument of `volume`.
7. **Where the config file is:** with `XDG_CONFIG_HOME` unset, empty or relative, `~/.config/ox/config.toml` is read
   (`HOME` set to a temporary folder). When it is absolute, that folder's `ox/config.toml` is read.
8. **The log's path:** `~/x.ox` resolves against `HOME`. `x.ox` and `../x.ox` resolve against the config file's folder,
   whatever the current folder is. With a symlinked config file, they resolve against the symlink's folder.
9. **Includes:** a default log with a relative `@include` and a relative `@plugin` file loads both from another folder.
10. **Errors:** each row of decision 14's table exits 2 with its message on stderr and nothing on stdout. Every config
    file message holds the config file's full path, unbroken by line wrapping.
11. **Unknown key:** `editor = "vi"` beside a valid `log` prints the warning on stderr, and the command's stdout and
    exit code are what they are without it.
12. **Hint:** with `training.txt` in the current folder, `ox training.txt mix` exits 2 and stderr has the
    `./training.txt` line, both with a default log and with no config file. Without that file, `ox bogus` prints
    `Unknown command: bogus` and no hint.
13. **Edit:** with `EDITOR="vi -u NONE"` and a fake runner, `ox edit` runs `["vi", "-u", "NONE", "+<n>", "<abs log>"]`,
    where `<n>` is the last line's number: 2 for `a\nb\n` and for `a\nb`, 1 for an empty file. `$VISUAL` wins over
    `$EDITOR`. `ox other.ox edit` opens `other.ox`.
14. **Edit without loading:** `ox edit` runs the editor on a log that `load_log` raises on.
15. **Edit's failures:** no editor set, bad quoting, an editor that isn't installed and one that exits 3 each exit 1
    with decision 13's message. `ox edit now` exits 2 with the usage line. `edit` at the REPL prompt prints the
    shell-only message, and the REPL carries on.
16. **Printed commands:** for a log opened as `./training.txt`, the REPL's `tui` message says
    `ox ./training.txt tui` and the TUI's parse-error line says `ox ./training.txt lint`.
17. **Help:** `ox --help` and `ox --version` exit 0 with no config file and with a broken one. The help shows
    `[FILE] [COMMAND [ARGS]...]`, lists `edit`, and says where the config file is.
18. **ox never writes the config file:** after criteria 1–5's commands its bytes are unchanged, and none is created
    when there was none.
19. **Imports:** importing `ox.config` or `ox.editor` doesn't import Textual.
20. **No regressions:** existing tests pass, and Ruff passes. The only expectations that change are those of
    `test_no_arguments` and `test_command_without_file` (the old rule), and the `FILE` usage text in
    `test_help_and_version` and the `tui` usage test.

## Plan

Five build commits, each with the tests and `uv run ruff check src/ tests/` green. All on Opus in one session: the unit
is small, and most of it is error cases. AC numbers refer to `## Spec`'s acceptance criteria.

Facts for the build:
- **Click can hand ox every word.** One `nargs=-1`, `UNPROCESSED` argument, with the context settings `cli` already has,
  keeps `ox --help` as ox's own and passes `ox mix --help` through whole (checked on click 8.3.1). For a named log, call
  `click.Path(exists=True, dir_okay=False, path_type=Path).convert(...)` and set `param_hint = "'FILE'"` on the
  `BadParameter` it raises, which gives click's message and exit 2.
- **`rich` wraps at 80 columns when stderr isn't a terminal,** which would split paths. Messages holding a path print
  with `markup=False, highlight=False, soft_wrap=True`.
- **`CliRunner` replaces `sys.stdin`,** so a test can't reach the TUI by patching `sys.stdin.isatty`. The terminal check
  in `run_tui` becomes a small function that tests replace.
- **Whether a command is unknown is only clear after the log loads,** since plugins come from the log.
- **The full suite takes about 22 seconds in one process.** Split it by test file into a few `pytest` processes run at
  the same time, and run every file.

### 1. `default-log: move editor_command out of the TUI`
- `src/ox/editor.py` (new): `editor_command`, moved from `src/ox/tui.py:424` unchanged. `tui.py` imports it and drops
  its unused `shlex` import.
- `tests/test_editor.py` (new): `test_editor_command`, moved from `tests/test_tui.py`, and a subprocess that imports
  `ox.editor` and checks that `textual` isn't in `sys.modules` (AC 19).

### 2. `default-log: read the log's path from a config file`
- `src/ox/config.py` (new), standard library only:
  - `config_path(env) -> Path`: decision 5's path, with decision 12's rule for an empty or relative `XDG_CONFIG_HOME`.
  - `default_log(env) -> tuple[Path, list[str]]`: the log's path and the unknown-key warnings. It raises
    `ConfigError(ValueError)` with decision 14's messages.
  - `TOMLDecodeError` and `UnicodeDecodeError` are both "not valid TOML". `FileNotFoundError` is "no config file", and
    any other `OSError` is "can't read it".
  - `~nosuch/x.ox` makes `expanduser` raise `RuntimeError`. It is reported as a log that doesn't exist.
- `tests/test_config.py` (new): AC 7, AC 8, the config file rows of AC 10, the warning text of AC 11, and AC 19 for
  `ox.config`. The "can't be read" row uses a folder named `config.toml`, which also fails for root.

### 3. `default-log: run commands on the default log`
- `src/ox/config.py`: `is_log_argument(word) -> bool`, decision 9's rule.
- `src/ox/cli.py`:
  - `cli` takes `words`. If the first is a log, it is checked and taken off. Otherwise `default_log(os.environ)` gives
    the log: warnings go to stderr, and a `ConfigError` prints and exits 2. The rest is the command and its arguments,
    or the REPL.
  - `_OxCommand` shows `[FILE] [COMMAND [ARGS]...]`. The help text gives both forms and says where the config file is.
  - `run_tui`: the usage line and the replaceable terminal check.
- `src/ox/tui.py`: the module docstring's usage line.
- `tests/conftest.py`: an autouse fixture that points `XDG_CONFIG_HOME` at an empty temporary folder. It goes in with
  this commit, the first in which the CLI reads the config file.
- `tests/test_default_log.py` (new), with a fixture that writes a log and a config file and changes to a third folder:
  AC 1–6, 9, 10 (each row through `cli`: exit 2, empty stdout, unbroken path), 11, 17 (except `edit`) and 18.
- `tests/test_cli_oneshot.py`: `test_no_arguments` and `test_command_without_file` expect the "no config file" message.
  The usage text changes in `test_help_and_version` and the `tui` usage test (AC 20).

### 4. `default-log: say how to name a log without .ox`
- `src/ox/config.py`: `log_argument(path) -> str`, the path as the user should type it, with `./` in front when
  `is_log_argument` wouldn't take it as a log.
- `src/ox/cli.py`:
  - When the first word was taken as a command and is a file in the current folder, decision 15's hint prints after a
    `ConfigError` and after `Unknown command`. It uses the word as typed, not lower-cased.
  - One function says whether a command is known. The one-shot form uses it for the hint, and the REPL loop uses it in
    place of its own check.
  - `run_command`'s `tui` message uses `log_argument`.
- `src/ox/tui.py:380`: the `lint` hint uses `log_argument`.
- Tests: AC 12 in `tests/test_default_log.py`, `log_argument` in `tests/test_config.py`, and AC 16 in both
  `tests/test_default_log.py` (the REPL's message) and `tests/test_tui.py` (the status line).

### 5. `default-log: add ox edit`
- `src/ox/editor.py`: `last_line(file) -> int`, counted on bytes so that a log that isn't UTF-8 still opens, and
  `run_editor(argv) -> int`, which wraps `subprocess.run` and is what tests replace. The TUI keeps its own
  `run_editor` method, which has to suspend the app.
- `src/ox/cli.py`: `run_edit(file, args) -> int`, called beside `run_tui` before anything loads (decision 13).
  `run_command` answers `edit` with the shell-only message, `edit` counts as a known command, and the help lists it.
- Tests: AC 13 (`last_line` in `tests/test_editor.py`, the rest in `tests/test_default_log.py`), AC 14, AC 15 (with
  the real runner for an editor that isn't installed and for one that exits 3), and `edit` in the help (AC 17).
- Close-out:
  - `docs/getting-started.md`: after the first log, set the default log, then the short commands.
  - `docs/cli-reference.md`: usage, a "Default log" section (the config file, the rule for the first argument, the
    `./` form), an `edit` section, and what exits 2.
  - `README.md`: the config file and a short example.
  - `CHANGELOG.md` Unreleased: the default log, `ox edit`, and **Changed:** a log without `.ox` in the current folder
    needs `./`.
  - `STATUS.md`: the default log and `edit` under Done, and Next starting at `tui-panels`.
  - `CLAUDE.md`: `config.py` and `editor.py` in the project structure, the `ox [FILE] <command>` form in the REPL note,
    and the fixture that keeps tests off the real config file.
  - `docs/work/TODO.md`: delete #23.
  - `SPEC.md` "CLI": check it against what was built. The spec commit already changed it.
  - Suggest a checkpoint: the last was after `repl-summary`, two units back (`tui` and this one).

This branch builds on `tui`, which stays off `main` until `tui-panels` is done (`STATUS.md`), so closing this unit
doesn't merge it to `main`. `tui-panels` branches from here.

### Verification
After step 5, run every test file and Ruff. Then, with `XDG_CONFIG_HOME` pointing at a scratch folder whose config
names a copy of `examples/advanced.ox`, run these in a real terminal from an unrelated folder and read the output:
`ox mix --since 4w`, bare `ox`, `ox tui`, `ox edit` with `$EDITOR=micro` (the cursor lands on the last line),
`ox bogus`, and `ox mix` with the config file missing, then with it broken.

### Notes from the build
- **A `$EDITOR` whose quoting doesn't parse** prints `couldn't read $VISUAL or $EDITOR: <error>`, the TUI's message.
  Decision 13 gave no text for it. A log that can't be read prints `couldn't read <log>: <error>`. Both exit 1.
- **A relative `log` with `..` in it shows as written,** `/home/me/.config/ox/../../logs/training.ox`. Simplifying it as
  text would name the wrong file when a folder on the way is a symlink.
- **`tests/repl_driver.py` took an empty `argv` for a missing one,** so bare `ox` couldn't be tested. Fixed in step 3.
