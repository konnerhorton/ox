# tui-panels: side panels that open in the main pane

## Intent

### Goal
The TUI works like lazygit. A left column of small panels stays on screen, each showing a brief of a few lines, with
the sessions list below them. Whatever is selected opens in full in the main pane. It opens on the question "where does
my training stand?". Terms are in `GLOSSARY.md`.

```
╭─ 1 Load ─────────────────────────╮╭─ Load ───────────────────────────────────────────╮
│ 520 last 7 days                  ││   measure            AU    note                  │
│ 500 8-week average               ││  ──────────────────────────────────────────────  │
╰──────────────────────────────────╯│   last 7 days        520   from 2026-10-25       │
╭─ 2 Movements ────────────────────╮│   8-week average     500   range 310–640         │
│ run 20 days                      ││                                                  │
│ swing 17 days                    │╰──────────────────────────────────────────────────╯
╰──────────────────────────────────╯╭─ srpe -o plot ───────────────────────────────────╮
╭─ 3 Mix ──────────────────────────╮│ 640┤       ████                                  │
│ strength 60%, conditioning 30%   ││    │ ████  ████         ████                     │
│ skill 10%                        ││ 320┤ ████  ████  ████   ████                     │
╰──────────────────────────────────╯│    │ ████  ████  ████   ████                     │
╭─ 0 Sessions ─────────────────────╮│   0┤ ████  ████  ████   ████                     │
│ 2026-10-31 lower                 ││                                                  │
│ 2026-10-30 upper                 ││                                                  │
╰──────────────────────────────────╯╰──────────────────────────────────────────────────╯
 1-3 panel  0 sessions  J/K scroll  e edit  q quit
```

### Why
- The author used the first TUI and doesn't like it. What they want is lazygit's arrangement: briefs around the edge,
  and the selected one central.
- What the first layout does on the author's log:
  - **Home doesn't fit.** At 120×40 only the first two of five panels show whole, and scrolling needs `Tab` first,
    which the footer doesn't mention.
  - **It's either the panels or a session.** Moving into the sessions list hides every panel.
  - **Boxes inside a box.** Each panel's border, padding and command-line title sit inside the main pane's border.
  - **A session is raw file text,** with its changes in a separate table to match up by eye.

### Constraints
- **Any plugin can be a panel,** user plugins included. One that knows nothing about briefs still shows something.
- **The log's `summary` config picks the panels** and their order. Existing configs keep working.
- **ox assumes no naming or tag convention.** Movement families come from config.
- **The TUI stays read-only,** and `e`, reloading and the status line work as they do now.
- **The REPL's and the one-shot `summary`'s output doesn't change.**
- **Usable at 80×24.**
- **No new dependencies.**

### Out of scope
- `/` to filter the sessions list (TODO #32).
- Changing a plugin's options with a key.
- Where the sessions list sits: always at the bottom of the column.
- The log-loading module (TODO #31) and `retire-repl`.

### SPEC sections touched
- "Plugins": results gain an optional brief (decision 5); panels may be pairs (decision 7).
- "CLI": what the TUI shows.
- Other files: `src/ox/tui.py`, `src/ox/plugins.py`, `src/ox/render.py`, `src/ox/cli.py`, the builtins `summary`,
  `srpe`, `mix`, `movements` and `weighin`, `docs/plugins.md`, `docs/cli-reference.md`, `CHANGELOG.md`, `STATUS.md`.

### Decisions (intent review, 2026-12-23)
1. **One left column:** the panels in config order, then the sessions list, which takes the height that's left. Panels
   on other edges would leave the main pane too narrow for the plugins' tables.
2. **The main pane follows the selection at once,** with no `Enter`. The app opens on the first panel. The old home
   view goes away.
3. **Keys:** `1`–`9` select a panel and `0` the sessions list; `Tab`/`Shift+Tab` go to the next or previous one;
   `j`/`k` and the arrows move in the sessions list; `J`/`K` scroll the main pane from anywhere; `Esc` returns to the
   first panel; `e` opens the highlighted session, or the log when a panel is selected; `q` quits. The footer lists the
   main ones.
4. **The TUI's default panels are Load, Movements, Mix and Weight.** `progress` is left out, because the session view
   shows the same thing for the selected session. A log that sets `'panels'` gets exactly that list in the TUI and the
   CLI.
5. **A plugin can supply a brief,** an optional field on its result: at most two plain lines. Without one, the panel
   shows the result's first lines, cut to fit.
   - Load: the last 7 days' AU, and the 8-week average.
   - Mix: each category's AU share, largest first, as many as fit.
   - Weight: the latest weight, and the trend per week.
   - Movements: what's overdue (decision 6), longest since first, with days since.
6. **Overdue:** a movement trained in two consecutive weeks within the last 3 months (rolling, not a calendar quarter),
   and not in the last 2 weeks. **A configured group counts as one:** training any member keeps it current, so
   swapping a movement for a progression, a regression or a variation doesn't make it overdue. Groups are the
   `movements` config's existing `groups`; a movement in no group counts alone. The Movements panel opens a table with
   overdue items first, by group, through a new option on `movements`. The plain command's default order stays.
7. **The main pane can split in two,** the selection's full result above and a second view below:
   - A `panels` item may be a pair of commands, `['srpe -o load', 'srpe -o plot']`. The CLI `summary` shows the first
     only. Any plugin can be the lower one, so nothing in the plugin API is specific to plots.
   - By default Load, Weight and Mix are pairs: weekly bars, the trend plot, and the waffle chart.
   - A session's lower pane holds its notes: the session's, its movements', and dated notes from that day. Without
     notes, the session has the full height.
8. **`mix` gains a waffle chart,** `mix -o waffle`: 100 coloured squares, one per 1% of sRPE load, with a legend.
   Shares round so they sum to 100. Work with no `srpe:` has no squares; the table above still counts its days.
9. **A session is one table:** `movement`, `this time`, `last time`. Changed rows are highlighted, `new` or `dropped`
   marks a movement on one side only, sRPE is the last row, and the format is in the header. `e` shows the raw text.
10. **Small terminals:** when the height runs out, unselected panels shrink to their title line. Under 100 columns
    the left column narrows from 36 to 28. Wide tables are still cut at 80 columns.
11. **Running a plugin command moves into one place first,** as this unit's first build commit (a refactor). See the
    findings.
12. **Every panel's command runs at load,** so a failed reload can't change what's on screen.
13. **The status line shows plugin config warnings,** which the TUI ignores now. With `'panels'` setting the layout, a
    typo there would silently give the default panels.

### Findings for the spec (2026-12-23)
- **Finding, parsing, calling and catching a plugin command is written three times:** `run_plugin` (`cli.py`),
  `_run_panel` (`builtins/summary.py`) and `home_renderable` (`tui.py`). They differ on `--help` and on missing
  required flags. The interface wanted: a command string in; a result, a usage message or a failure out. Each caller
  decides how to show it.
- **What an empty result and its warnings look like is decided in five functions** (`has_data`, `result_renderable`,
  `panel_body`, `render_result`, `home_renderable`). The brief is a sixth thing to decide, and `ox.render` is the
  place for all of them.
- **"The last session of this name" is written three times:** `add.last_session`, `progress_report`'s pairing loop and
  `tui.previous_session`. The session table is a chance to put it on `TrainingLog`, beside `movement_index`.
- **Overdue, tried on the author's log:** by movement alone it listed nine, five of them replaced by a variation.
  With rough families it listed four, all really lapsed.
- **Sizes:** plots are 60×22 by default (`ox.plot`), so a table and a plot don't both fit in 40 rows without
  scrolling. Four panels with two-line briefs take 16 rows, leaving about 4 sessions visible at 24.
- **`PlotResult` carries no warnings** (TODO #21), so a plot in the lower pane can't show any.
- **Notes:** dated notes are in `log.notes`, a session's in `session.notes`, a movement's in `Movement.note`. In the
  author's log about a quarter of recent movement entries have one, mostly entries with no sets.
