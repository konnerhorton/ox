# Ox — Product Spec

## What is ox?

A plain text training log format and toolchain.
Write workouts in a `.ox` text file, parse them into structured data, analyze progress over time.
Inspired by [Beancount](https://github.com/beancount/beancount) — plain text accounting, but for training.
Designed for tracking progress over years and decades, not just weeks and months.

## Who is it for?

People who train consistently over years and want to own their data.
Developers and power users comfortable with text files and CLIs.

## Core Principles

- **Plain text is the source of truth.** The `.ox` file is the canonical record. Everything else is derived.
- **No cloud, no accounts, no lock-in.** Your data is a text file on your filesystem.
- **Paper-like flexibility with software analytics.** As easy to write as a notebook, but parseable for real analysis.
- **Long-lived data.** A log written today should be readable in 20 years. Text outlasts apps.

## Current State

What's built, what's open and what's next: [`STATUS.md`](STATUS.md).

## Direction

### Richer analysis

- Cycle tracking — micro/meso/macro periodization
- Movement definitions feeding into analysis (e.g. grouping by movement tag)
- Derived units from the stored duration and distance — pace, speed, and work rate

### Better editor experience

- LSP hover info (movement definitions, recent history for a movement)
- LSP completions for session templates
- Snippets for common entry patterns

## Loading

- **What ox can't read is left out and reported, never guessed at.** An entry with an error in it is left out whole, the
  line or the block, and everything else loads. A missing session with an error pointing at it is better than wrong
  numbers.
- **Everything wrong in a log is an issue with a file and a line:** an error when something was left out, a warning when
  nothing was. That covers the text, includes, plugin files and plugin configs, in one list, which `lint` prints.
- **A load fails only when the main file can't be read,** and then nothing changes: a reload keeps the old log.
- **A block reaches its `@end` before a blank line, another block or a line starting with a date.** One that doesn't is
  left out alone, so a forgotten `@end` can't swallow what follows.
- **When a name is defined twice, the first in load order wins:** stored queries, movement definitions, plugin configs
  and plugin files. Load order is a file's own entries, then each of its includes in turn. A user plugin may replace a
  builtin.
- **A loaded log holds everything that came from it,** its plugin registry included. Nothing is shared between logs.

## Plugins

- **Every analysis feature is a plugin,** builtin or user. A plugin receives the parsed log and its database and
  returns a table, text or a plot. A table may carry warnings, which print above it. A plugin may instead return
  panels (`PanelsResult`): titled tables, texts or plots, each with an error in its place if it failed, which the
  CLI lays out side by side. Panels don't nest.
- **A result may carry a brief:** at most two plain lines that stand for it where there's no room for all of it, as in
  the TUI's left column. It's optional, so any plugin can be a panel: without one, the result's first lines show.
- **One file registers one plugin.** `@plugin "<file>.py"` loads it, relative to the `.ox` file that holds it.
- **Plugins are configured from the log:** `@plugin "<name>" "<config>"`, or `@plugin "<file>.py" "<config>"` on the
  line that loads it. The config is a Python literal (it may span lines; inner strings use single quotes) that ox
  parses and the plugin interprets; ox checks only that it parses. The first config for a plugin wins. Settings live in
  the log, not beside it, so they travel with it and lint can check them.
- **Time windows are three shared flags.** A plugin that reports over time takes `--since` and `--until`
  (`time_window` in `ox.sql_utils`): a count and unit (`30d`, `8w`, `6m`, `1y`) counted back from today, or an ISO
  date; both ends inclusive. `--latest` takes a count and unit counted back from the newest completed session (for
  weigh-ins, the newest one), for looking at a log after a break. It can't be combined with the other two, and a table
  says so when its data is old. The window limits what's shown, not what's computed: rolling values still use earlier
  data, and bins at the edges may be partial.

## CLI

- **`ox [FILE] [COMMAND [ARGS]...]`.** With no command, `ox` opens the REPL. With one, it runs that command against
  the log, as typed at the `ox>` prompt, and exits. The REPL and the one-shot form share one dispatch, so a command
  behaves the same in both; `help`, `reload`, `exit` and `quit` exist only in the REPL.
- **Two interfaces in the end: the one-shot CLI and a full-screen TUI.** The TUI is for looking at the log (sessions
  and the summary); the one-shot CLI runs commands, `add` included. The REPL stays the default when no command
  is given until the TUI has been used for a while, then it is retired.
- **`ox [FILE] tui` opens the TUI.** It exists only in the one-shot form and needs a terminal. It reads the log and
  never writes it: editing goes through `$EDITOR`, and the TUI reloads when the log, an include or a plugin file
  changes, or a missing one appears.
- **The REPL opens on the summary:** the `summary` builtin's panels, printed once after the load lines, as
  configured in the log. `reload` and `add` don't reprint it; `summary` does.
- **The TUI is arranged like lazygit.** A left column holds the log's panels, each showing its brief, above the sessions
  list; the main pane shows whatever is selected in full. The panels are the `summary` config's, as in the CLI. An item
  there may be a pair of commands, the second shown in the lower pane; the CLI shows only the first. With none
  configured, the two have different defaults, because the TUI shows what changed in a session on its own.
- **`ox [FILE] edit` opens the log in `$VISUAL` or `$EDITOR`,** at the end. It exists only in the one-shot form and
  doesn't load the log, so it can open one that fails to load.
- **The log is the first argument, or the default log when none is named.** The first argument is a log if it ends in
  `.ox` or contains a path separator; otherwise it is a command. The rule never looks at which files exist.
- **The default log is the `log` key in `$XDG_CONFIG_HOME/ox/config.toml`,** else `~/.config/ox/config.toml`. It is
  read only when no log is named, and ox never writes it.
- **The config file is a pointer, not a second home for settings.** A setting that would still be true if the log moved
  to another computer goes in the `.ox` file (see "Plugins").
- **Results go to stdout; everything else to stderr:** errors, warnings, `No results.`, load messages.
- **`lint` prints each issue as `<path>:<line>:<column>: <message>`,** with the file's full path. Other commands say how
  many issues there are and still run.
- **Exit codes:** 0 the command ran, 1 it ran and failed (including `lint` finding an error), 2 the command line was
  wrong (no or missing log, a config file ox can't use, unknown command, bad args).

## Non-Goals

- **Not a workout planner or coach.** Ox records and analyzes. It doesn't prescribe.
- **Not a web app or mobile app.** CLI tool and text format.
- **Not a social platform.** No sharing, leaderboards, or community features.
- **No proprietary format extensions.** The `.ox` format stays simple enough to read with no tooling.
