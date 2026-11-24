# One-shot CLI

## Intent

### Goal
`ox <file> <command> [args...]` runs one command against the log, prints its output and exits, with the same
commands and output as at the `ox>` prompt. `ox <file>` with no command still opens the REPL. (A default log through
`OX_FILE`, decision 6, is dropped by decision 7.)

### Why
- Quick checks and edits (`ox lift.ox volume -m squat --since 8w`, `ox lift.ox add`) shouldn't mean opening the
  REPL, waiting for the load banner and typing `exit`.
- The REPL reads nothing from piped stdin, so today the only way to run a plugin from a script is to import
  `ox.cli` (CLAUDE.md). A one-shot command makes ox scriptable: shell aliases, cron, an editor's on-save hook
  (TODO #14 runs lint from micro's `onSave`).
- It comes before `repl-summary` (its decision 18): the panels printed at startup, and a full-screen interface
  later, sit on the same command dispatch, so that dispatch should exist once.

### Constraints
- **One dispatch for both modes.** The REPL and the one-shot run commands through the same function, so a command
  can't behave differently in the two. Plugin args are rejoined and parsed by `parse_plugin_args`, exactly as typed
  at the prompt.
- **Clean stdout.** Only the command's output goes to stdout. The load banner and parse-error warning go to stderr
  or are left out, and errors go to stderr. `rich` already drops color when stdout isn't a terminal.
- **Exit codes a script can use:** 0 on success, 1 when the command fails (load error, plugin error, `lint` finds
  errors), 2 for usage errors (unknown command, bad args).
- No new dependencies (click is already the CLI).

### Out of scope
- The full-screen interface and the startup panels (`repl-summary`, then its own unit).
- Commands other than the existing REPL commands.
- Machine-readable output (`--json`, CSV). It gets a TODO item if scripting needs it.
- Installing editor plugins (TODO #13), except for the CLI shape decision below.
- A user-level config file (decision 6).

### SPEC sections touched
- New "CLI" section: the `ox [file] [command [args...]]` shape, `OX_FILE`, and the exit codes (`OX_FILE` dropped by
  decision 7).
- CLAUDE.md: the "REPL reads nothing from piped stdin" note points to the one-shot form instead.
- README, `docs/getting-started.md`, CHANGELOG.

### Decisions (intent review, 2026-11-24)
1. **Commands: plugins, `query`, `lint`, `tables`, `plugins`, `add`.** `help`, `reload` and `exit` only make sense
   in the REPL and are a usage error in one-shot mode. `ox --help` lists the commands.
2. **`add` stays interactive.** It prompts on the terminal as it does in the REPL, then exits after writing.
   With no terminal it fails with a clear message. An `add` that reads its fields from flags or stdin is a TODO.
3. **The file, when given, comes first: `ox <file> <command>`, not `ox <command> <file>`.** This matches
   `ox <file>` today and breaks nothing. It does mean `ox` can't become a click command group with the file as an
   option. For TODO #13, that leaves a flag (`ox --install-micro`) or a separate script. That choice stays in #13.
4. **`lint` exits 1 on errors and 0 on warnings only.** That's what an on-save hook or a CI step expects.
5. **Quoting is the shell's job.** `ox lift.ox query "SELECT ..."` passes one argument, and
   `ox lift.ox progress -n 3` passes several. Both are rejoined with `shlex.join` before `parse_plugin_args`.
6. **`OX_FILE` names the default log.** The first argument is the file if it ends in `.ox`; otherwise ox opens
   `$OX_FILE`, and with neither it's a usage error naming `OX_FILE`. Commands never end in `.ox`, so the rule is
   unambiguous. hledger's `LEDGER_FILE` works the same way. Chosen over a config file (`~/.config/ox/`): one setting
   doesn't justify a format and lookup rules, and plugin settings already live in the log (SPEC "Plugins"). Revisit
   when a second user-level setting appears (TODO item with that trigger, at close-out).

## Spec

### Changes
- **`ox` takes `FILE [COMMAND [ARGS]...]`** (`src/ox/cli.py`). No command opens the REPL as today; a command runs
  once against the log and exits with a code (decision 9). `--help` and `--version` are `ox`'s own options only
  before the file; after the command, every argument belongs to the command.
- **One dispatch.** A function runs one command line (`command`, argument string) against the loaded log and returns
  its exit code. The REPL calls it for every command except `help`, `reload`, `exit` and `quit`, and ignores the code.
  The one-shot calls it once and exits with the code.
- **A stderr console.** Errors, warnings and status messages print to a second `rich` console on stderr, in both
  modes; results print to stdout (decision 8). In the REPL both are the terminal, so it looks the same.
- **Plugin failures are caught.** Any exception a plugin raises prints `error: <ExceptionType>: <message>` and fails
  the command. Today only `ValueError` is caught, and anything else ends the REPL with a traceback.
- **`<plugin> --help`** prints the plugin's usage line, in both modes.
- **Docs:** SPEC gains a "CLI" section (shape, exit codes, streams). README and `docs/getting-started.md` show the
  one-shot form. CLAUDE.md's "The REPL reads nothing from piped stdin" note points to the
  one-shot form. CHANGELOG Unreleased gets the one-shot form and the REPL no longer exiting on a plugin error.
- **TODO items at close-out:** a default log so the file can be left out (options: `OX_FILE`, a user-level config
  file; decision 6 and its rule for telling the file from a command; trigger: the author decides what they want);
  `add` from flags or stdin (trigger: a script needs to write a session); machine-readable output such as CSV
  (trigger: a script needs to parse a result).

### Decisions
7. **The first argument is always the file** (supersedes intent decision 6). There is no default log: no `OX_FILE`
   and no config file. If the first argument isn't an existing file, `ox` fails. A default log stays a TODO item
   (Changes), since the author is unsure what they want; the rule for telling a file from a command would come
   with it.
8. **What goes to stdout.** Only the result: a table with its row count, a text result, a plot, the `plugins` list,
   `tables`, `lint` diagnostics, `add`'s prompts and preview. Everything else goes to stderr: errors, usage lines
   after a usage error, a table's warnings, `No results.`, load warnings (user plugins that failed to load) and the
   parse-error count. The one-shot form prints no `Loading …` or `✓ Loaded …` lines, and `lint` prints no
   parse-error count (it lists them). So `ox lift.ox query "…" > out.txt` holds only the table, and an empty result
   leaves stdout empty. Table warnings move to stderr in the REPL too, since the dispatch is shared; they still print
   above the table.
9. **Exit codes.**
   - **0:** the command ran. This includes `No results.`, and `lint` finding warnings only.
   - **1:** the command ran and failed: the log failed to load, an SQL error, a plugin raised, `lint` found an error,
     `add` was cancelled or not written, or `add` has no terminal.
   - **2:** the command line was wrong: no file, a missing file, an unknown command or stored query, bad plugin
     args (`parse_plugin_args` rejects them, or a required param is missing), `query` with no SQL, `add` with
     arguments, or a REPL-only command (`help`, `reload`, `exit`, `quit`).
   A plugin's own `ValueError` (it rejected a value after parsing) is 1, not 2: ox can't tell it from a failure.
10. **Arguments are rejoined with `shlex.join`** before dispatch (intent decision 5), so the dispatch takes the same
    string the REPL reads, and `parse_plugin_args` splits it back into the same tokens. `query` is the exception: its
    arguments are joined with spaces, so `ox lift.ox query SELECT 1 AS x` and `ox lift.ox query "SELECT 1 AS x"` run
    the same SQL.
11. **`add` needs a terminal.** The one-shot `add` prompts as in the REPL, writes, prints `Added <date> <name> to
    <file>.`, and exits. It doesn't reload the log. When stdin isn't a terminal and no prompt_toolkit input was
    supplied (tests supply a pipe), it prints `add needs a terminal` and exits 1 before prompting.
12. **`--help` after a plugin name prints its usage and runs nothing** (exit 0). Only the long form: `-h` is a short
    flag some commands use (`tables -h`).
13. **No new output options.** Width when piped follows `rich`: the terminal's, or `COLUMNS`, or 80. Color is off when
    stdout isn't a terminal.

### Acceptance criteria
Tests run `cli` through click's `CliRunner`, which keeps stdout and stderr apart, on fixture logs in `tmp_path`.

1. **Plugin, one-shot:** `ox <log> volume -m squat` exits 0, and its stdout equals what the REPL prints for
   `volume -m squat` on the same log, with no `Loading` or `Loaded` line.
2. **Quoting:** `ox <log> query "SELECT 1 AS x"` and `ox <log> query SELECT 1 AS x` both exit 0 and print a table
   with column `x` and value `1`. `ox <log> progress --session "upper day"` reaches `progress` with
   `session="upper day"`.
3. **Stored query:** `ox <log> query <name>` runs the stored query of that name.
4. **Usage errors exit 2,** with the message on stderr and stdout empty:
   `ox <log> bogus` (`Unknown command: bogus`); `ox <log> volume --bogus`; `ox <log> volume` (the usage line);
   `ox <log> query`; `ox <log> query nosuch`; `ox <log> reload`, `help`, `exit` (each says it works only in the REPL);
   `ox <log> add now`; `ox missing.ox volume -m squat`.
5. **Failures exit 1,** with the message on stderr: `ox <log> query SELECT nope` (`SQL error: …`); a user plugin
   that raises `ValueError("bad value")` (`bad value`); a user plugin that raises `RuntimeError("boom")`
   (`error: RuntimeError: boom`); a log that fails to load.
6. **REPL survives a plugin error:** in the REPL, the `RuntimeError("boom")` plugin prints
   `error: RuntimeError: boom` and the next command runs.
7. **Lint:** on a clean log, `ox <log> lint` prints `No parse errors found.` and exits 0. On a log with only
   warnings it lists them and exits 0. On a log with an error it lists it and exits 1. In none of them does stderr
   carry the parse-error count.
8. **Streams:** for a plugin returning a table with warnings, the warnings are on stderr and the table on stdout. A
   query with no rows prints `No results.` on stderr and nothing on stdout. On a log with a parse error,
   `ox <log> plugins` prints the parse-error count on stderr. A user plugin that fails to load prints its load warning
   on stderr.
9. **Other commands:** `ox <log> plugins`, `ox <log> tables` and `ox <log> tables -h` exit 0 and print what the REPL
   prints for the same commands.
10. **Plugin help:** `ox <log> volume --help` prints `volume`'s usage line on stdout and exits 0; at the REPL prompt
    `volume --help` prints the same line.
11. **Add:** through a prompt_toolkit pipe input, `ox <log> add` writes the session, prints `Added …` and exits 0.
    Cancelled with Ctrl+D, it prints `Cancelled.`, leaves the file unchanged and exits 1. With no terminal and no pipe
    input it prints `add needs a terminal`, leaves the file unchanged and exits 1.
12. **The file comes first:** `ox` with no arguments exits 2 with click's missing-argument message. `ox volume -m squat`
    exits 2 saying the file `volume` doesn't exist. A log named `notes.txt` opens with `ox notes.txt`.
13. **`ox --help`** lists the commands and the `FILE [COMMAND [ARGS]...]` form; `ox --version` prints the
    version.
14. **No regressions:** the existing tests pass, with `test_cli.py`'s warning tests reading stderr; ruff passes.
