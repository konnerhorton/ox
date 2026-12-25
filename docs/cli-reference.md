---
icon: material/console
---

# CLI Reference

## Usage

```bash
ox training.ox                         # open the REPL
ox training.ox volume -m squat -s 8w   # run one command and exit
ox training.ox tui                     # browse sessions and panels full-screen
ox volume -m squat -s 8w               # the same command on your default log
```

The log comes first. Leave it out and `ox` uses your [default log](#default-log).

With no command, `ox` opens an interactive REPL. If something is wrong in the log, a line says how many
[issues](#lint) there are; run `lint` to see them.
Then it prints the summary: a few panels side by side (load, recent sessions, movements, training mix, weigh-ins)
showing where your training stands. Choose the panels, or turn it off, in your log; see
[`summary`](plugins.md#summary).

With a command, `ox` runs it as if typed at the `ox>` prompt, prints its output and exits. Every
command below works this way except `reload`, `help` and `exit`. The shell does the quoting:
`ox training.ox query "SELECT * FROM training"` and `ox training.ox progress --session "upper day"` work as typed.
`add` still prompts, so it needs a terminal.

- **Output:** the result (a table, text, a plot, a list) goes to stdout; errors, warnings, `No results.` and
  load messages go to stderr. So does a line counting the log's issues, if it has any:
  `2 errors: parts of the log are left out. Run 'ox training.ox lint'.` The command still runs. Colors are dropped
  when stdout isn't a terminal.
- **Exit codes:** `0` the command ran (including `No results.`, and `lint` finding only warnings); `1` it ran and
  failed (the log couldn't be read, an SQL error, a plugin error, `lint` found an error, `add` was cancelled); `2` the
  command line was wrong (no log or a missing one, a config file `ox` can't use, unknown command or stored query, bad
  plugin args).

## Default log

Name your log in `~/.config/ox/config.toml` and every command works from any folder without it:

```toml
log = "~/logs/training.ox"
```

`log` is the only setting. Everything else, such as the summary's panels and movement groups, goes in the log itself.
`~` is your home folder, and a relative path starts from the config file's folder. If `$XDG_CONFIG_HOME` is set, the
file is `$XDG_CONFIG_HOME/ox/config.toml`. `ox` never writes it.

To use another log once, name it first: `ox other.ox volume -m squat`. The first word is a log if it ends in `.ox` or
contains a slash; anything else is a command. So a log in the current folder without the `.ox` ending needs `./`:
`ox ./training.txt lint`.

## Commands

### `plugins`

List available plugins with their descriptions and usage strings.

```
ox> plugins
```

### Running a plugin

Invoke a plugin by name. Plugins receive the parsed log plus a SQLite connection and return a table, text, or plot.

```
ox> volume -m squat --bin monthly
ox> e1rm -m deadlift
ox> wendler531 -m squat:315,bench:225
ox> movements --by group
```

Typing a plugin's name with no args, when it has a required flag, prints its usage; `<plugin> --help` always does.
If a plugin fails, `ox` prints `error: <the error>` and the REPL carries on. See [Plugins](plugins.md) for details.

### `summary`

Print the summary again: the panels the REPL opens on, as your log configures them. It still prints when
`'enabled': False` keeps it off at startup. `reload` and `add` don't reprint it.

```
ox> summary
```

From the shell, `ox training.ox summary` prints it on stdout and exits 0, even when a panel shows an error.

### `query SQL`

Run raw SQL against the training database. Use named queries defined in your `.ox` file or write inline SQL.

```
ox> query SELECT * FROM sessions LIMIT 10
ox> query SELECT movement_name, COUNT(*) FROM movements GROUP BY movement_name
```

### `add`

Add a session to the end of the log file, one prompt at a time. Every prompt is an editable line:
Enter accepts it as shown, and Ctrl+C or Ctrl+D cancels the whole `add` with nothing written.

| Prompt | Starts with | Leave it empty to |
|---|---|---|
| `date` | today | use today. Any `YYYY-MM-DD` date, past or future |
| `name` | nothing; Tab offers session names from the log | log an ad hoc session |
| `format` | the format from the last time you did that session | leave it out |
| `-` (one per movement) | each movement from the last time you did that session | drop that movement |
| `-` (new movements) | nothing; Tab completes a movement with its last sets | finish the movements |
| `srpe` | nothing. Type `<rating> <duration> ["note"]`, e.g. `7 PT1H` | leave it out |
| `note` | nothing. Type the text without quotes | leave it out |

`format` and the prefilled movements appear only when the name matches a session you've completed
before, using its most recent instance.

On a movement line, Tab completes the movement name and fills in the rest of the line from the
last time you did it, so `sq<Tab>` becomes `squat: 185lb 5x5`, ready to edit. The note from that
day isn't copied. A movement you've only planned completes to just its name, `deadlift: `.

Each line is checked as you enter it. A line with a mistake is reported with the same message
`lint` gives, and the prompt comes back with your text so you can fix it:

```
ox> add
date: 2025-03-02
name: Upper Day
format: "superset 1-2"
Movements: Tab completes a name with its last sets; an empty line ends.
- bench-press: 140lb 5x5
- pullups: BW 3x10
- dips: BW 3x10lbs
Unknown unit `lbs`: use `lb`
- dips: BW 3x10
-
srpe: 7 PT1H "felt strong"
note: deload

@session
date: 2025-03-02
name: Upper Day
format: "superset 1-2"
srpe: 7 PT1H "felt strong"
note: "deload"
bench-press: 140lb 5x5
pullups: BW 3x10
dips: BW 3x10
@end

Append to training.ox? [Y/n]
```

`add` shows the session as it will be written, then asks before writing. A lone movement with no
name, format, sRPE or note is written as a single line (`2025-03-02 T squat: 190lb 5x5`); anything
else is a `@session` block. A session with no movements is fine if it has an sRPE or note, e.g. a
class logged by effort only.

`add` only ever appends: it adds a blank line and the session at the end of the file, and leaves
everything before it untouched. It writes to the file you opened with `ox`, even when that file
`@include`s others. The log then reloads, so queries and completion see the new session at once.

### `tables [-h]`

List database tables and views. Use `-h` to show column details.

```
ox> tables
ox> tables -h
```

### `lint`

List what's wrong in the log and the files it includes, one issue on a line: the file, line and column, what's wrong,
and the lines left out because of it.

```
$ ox lint
/home/me/logs/training.ox:12:32: Unknown unit `lbs`: use `lb` (line 12 left out)
/home/me/logs/training.ox:41:1: `@session` block is missing `@end` (lines 41–43 left out)
/home/me/logs/training.ox:57:19: warning: distance lists 2 values for 3 sets; the last repeats
/home/me/logs/movements.ox:9:1: movement 'squat' is already defined at /home/me/logs/movements.ox:2 (lines 9–12 left out)
```

With none it prints `No issues found.`

- **An error means part of the log is left out;** the rest loads. `ox` never guesses at what an entry with a mistake
  was meant to say, so a mistake in a `@session` block leaves out the whole session until you fix it.
- **A warning means nothing is left out,** but a line may not say what you meant.

These are errors:

- A syntax error. Common mistakes are named, with the fix; anything else is `Syntax error`.
- A block with no `@end`, or with a blank line inside. A block has to reach its `@end` before a blank line, another
  block or a line starting with a date.
- A date, time or duration that doesn't exist, such as `2025-02-30`.
- A stored query or `@movement` block whose name is already taken. The first one counts: a file's own, then each
  include's in turn.
- An `@include` that can't be read, and a plugin file or config that doesn't load (see
  [Plugins](plugins.md#loading-plugins)).

`lint` exits 1 if there's an error, and 0 with only warnings.

### `edit`

```bash
ox edit
ox training.ox edit
```

Open the log in `$VISUAL`, or else `$EDITOR`, at its last line. The log isn't loaded first, so `edit` also opens one
that can't be read as one. The line is passed as `+<line>`; see [`tui`](#tui) for the editors that take it. It exits 1 if
neither variable is set, or if the editor can't start or fails. `edit` works only from the shell, not at the `ox>`
prompt.

### `tui`

```bash
ox training.ox tui
```

A full-screen interface for looking around the log. On the left is a column of small panels, each a plugin command with
a brief of a line or two, and below them the sessions list. Whatever is selected shows in full on the right.

- **Panels** answer where your training stands: load, movements you've let lapse, training mix and body weight. Choose
  your own in the log; see [`summary`](plugins.md#summary). A panel can have a second view below its result, such as a
  plot.
- **Sessions** are newest first: one line each with the date and the name (or, for a session with no name, its
  movements), and `planned` for a planned session. On the right, a table sets each movement beside the last completed
  session with the same name. Rows that changed are highlighted, `new` or `dropped` marks a movement on one side only,
  and `(srpe)` is the last row. The session's notes show below, its movements' and that day's `note` entries included.

| Key | Action |
|---|---|
| `1`–`9` | Select a panel |
| `0` | Select the sessions list |
| `Tab`, `Shift+Tab` | Select the next or previous one |
| `↓`/`j`, `↑`/`k` | Move through the sessions |
| `Home`/`End`, `PgUp`/`PgDn` | Jump through the sessions |
| `J`, `K` | Scroll the right side down or up |
| `Esc` | Back to the first panel |
| `e` | Edit the highlighted session in your editor (with a panel selected: the log, at the top) |
| `q` | Quit |

Clicking a panel or a session selects it, and the mouse wheel scrolls. On a short terminal the panels that aren't
selected shrink to their titles.

The TUI never writes the log. `e` runs `$VISUAL`, or else `$EDITOR`, as `<editor> +<line> <file>`, which vi, vim,
nvim, nano, micro, emacs and kak open at the session's line. Editors that take the line another way (VS Code wants
`-g file:line`) open the file at the top. With neither variable set, `e` asks you to set one. When the editor exits,
the TUI reloads.

It also reloads within a second when the log, a file it includes or a plugin file changes, or when a missing one
appears, so an edit in another window or an `ox training.ox add` in another terminal shows up without a key. (A file
that a plugin imports isn't watched.) If the log can't be read, the last good one stays on screen and the line above
the footer says why. That line also counts the log's [issues](#lint), and shows the first problem with the summary's
config.

`tui` needs a terminal and takes no arguments. It works only from the shell, not at the `ox>` prompt.

### `reload`

Re-parse the log file from disk.

```
ox> reload
```

### `help`

Show available commands.

### `exit` / `quit`

Exit the REPL. `Ctrl+D` also works.

## Keyboard Shortcuts

| Key | Action |
|---|---|
| Tab | Auto-complete commands, plugin flags, movement names and stored queries |
| Ctrl+C | Cancel current input (inside `add`, cancel the whole `add`) |
| Ctrl+D | Exit (inside `add`, cancel the whole `add`) |
| Up/Down | Command history |

### Tab completion

What Tab offers depends on where the cursor is:

- **First word:** commands and plugin names.
- **After a plugin name, a word starting with `-`:** the plugin's long flags (`--movement`, `--bin`, …),
  leaving out flags already on the line. Each shows `required` or its default beside it.
- **After a movement flag** (`-m`, `--movement`, `--movements`): movement names from the loaded log.
  In a comma-separated list (`wendler531 -m squat:315,dead`), the item after the last comma completes.
- **After a session flag** (`progress --session`): the names of completed sessions, most recent first, with the
  date of the last one beside each. A name with a space is inserted quoted (`'upper day'`).
- **After `query`:** stored query names.

Movement names come from every session and `@movement` definition in the log, most recently trained
first, with the date last trained beside each. Names that only appear in planned sessions (`planned`)
or `@movement` blocks (`defined`) follow, alphabetically. Names that only appear in `@template` blocks
aren't offered. `reload` picks up new movements, plugins and queries.

Matching is a case-insensitive prefix match. Completion only suggests: any name can still be typed.

## CLI Options

```bash
ox --version    # show version
ox --help       # show help
```
