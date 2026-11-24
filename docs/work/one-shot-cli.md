# One-shot CLI

## Intent

### Goal
`ox <file> <command> [args...]` runs one command against the log, prints its output and exits, with the same
commands and output as at the `ox>` prompt. `ox <file>` with no command still opens the REPL. With `OX_FILE` set,
the file can be left out: `ox volume -m squat`, or `ox` for the REPL.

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
- New "CLI" section: the `ox [file] [command [args...]]` shape, `OX_FILE`, and the exit codes.
- CLAUDE.md: the "REPL reads nothing from piped stdin" note points to the one-shot form instead.
- README, `docs/getting-started.md`, CHANGELOG.

### Decisions (intent review, 2026-11-24)
1. 🟡 **Commands: plugins, `query`, `lint`, `tables`, `plugins`, `add`.** `help`, `reload` and `exit` only make sense
   in the REPL and are a usage error in one-shot mode. `ox --help` lists the commands.
2. 🟡 **`add` stays interactive.** It prompts on the terminal as it does in the REPL, then exits after writing.
   With no terminal it fails with a clear message. An `add` that reads its fields from flags or stdin is a TODO.
3. 🟡 **The file, when given, comes first: `ox <file> <command>`, not `ox <command> <file>`.** This matches
   `ox <file>` today and breaks nothing. It does mean `ox` can't become a click command group with the file as an
   option. For TODO #13, that leaves a flag (`ox --install-micro`) or a separate script. That choice stays in #13.
4. 🟡 **`lint` exits 1 on errors and 0 on warnings only.** That's what an on-save hook or a CI step expects.
5. 🟡 **Quoting is the shell's job.** `ox lift.ox query "SELECT ..."` passes one argument, and
   `ox lift.ox progress -n 3` passes several. Both are rejoined with `shlex.join` before `parse_plugin_args`.
6. 🟡 **`OX_FILE` names the default log.** The first argument is the file if it ends in `.ox`; otherwise ox opens
   `$OX_FILE`, and with neither it's a usage error naming `OX_FILE`. Commands never end in `.ox`, so the rule is
   unambiguous. hledger's `LEDGER_FILE` works the same way. Chosen over a config file (`~/.config/ox/`): one setting
   doesn't justify a format and lookup rules, and plugin settings already live in the log (SPEC "Plugins"). Revisit
   when a second user-level setting appears (TODO item with that trigger, at close-out).
