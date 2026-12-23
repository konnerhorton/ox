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
