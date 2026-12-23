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

## Spec

The choices the intent didn't make were settled with the author on 2026-12-23. That review added `--latest`
(decision 15) and changed the TUI's default windows to use it.

### Changes
- **`src/ox/plugins.py`:** `run_command` (decision 1). `TableResult`, `TextResult` and `PlotResult` gain
  `brief: tuple[str, ...] = ()`. `PlotResult.lines` may hold `rich.text.Text` as well as `str`, for colour.
- **`src/ox/render.py`:** the one place that decides how a result, its warnings, an error, an empty result and a brief
  look, in the CLI and in the TUI.
- **`src/ox/data.py`:** `TrainingLog.last_session` (decision 13).
- **`src/ox/plot.py`:** a default width the caller can set (decision 11).
- **`src/ox/sql_utils.py`:** the `--latest` flag (decision 15), taken by `volume`, `e1rm`, `weighin`, `srpe`, `mix` and
  `progress`.
- **Builtins:** `summary` reads pairs; `movements` gains `-o overdue`; `mix` gains `-o waffle`; `srpe`, `mix`,
  `movements` and `weighin` supply briefs; `progress` shares its movement pairing with the session table.
- **`src/ox/tui.py`:** the new layout. `home_renderable`, `detail_renderable` and `previous_session` go.
- **`src/ox/cli.py`, `src/ox/add.py`:** call `run_command` and `last_session` in place of their own copies.
- **`SPEC.md` "Plugins" and "CLI", `GLOSSARY.md` "Lower pane":** text in the spec commits.
- **At close:** `docs/plugins.md`, `docs/cli-reference.md`, `CHANGELOG.md`, `STATUS.md`.

### Decisions
1. **`run_command(ctx, command, today=None)` never raises for a bad command or a failing plugin.** It returns an
   outcome: the result, or what stopped it (help asked for, wrong usage, or failure) with a one-line message and the
   usage line. It holds the lookup, `--help`, the required-flag check, parsing, passing `today` to a plugin that takes
   it, and catching exceptions. Exit codes and where text prints stay in `cli.py`. "Can't be a panel" (`summary`, or a
   plugin that returns panels) stays in `summary.py`.
   - One visible change: a panel command with `--help` shows its usage line, where it says `Unknown flag: --help` now.
2. **A brief is plain text, laid out by `ox.render`,** because a plugin doesn't know the panel's width.
   - Each string is a line, and lines after the second are ignored. A line too long for the panel breaks after a comma
     (the comma is dropped) into the second line, if that's free. What still doesn't fit is dropped whole, item by
     item, and the line ends in ` …`. A single item that's too long is cut with `…`.
   - Without a brief: a table's first two rows, cells joined by two spaces; otherwise the first two non-blank lines.
   - An error shows in red, cut to two lines. An empty result says `no data`.
3. **What the briefs say:**

   | plugin | on | lines |
   |---|---|---|
   | `srpe` | `-o load` | `520 last 7 days`, then `500 8-week average` (left out when there's no full week) |
   | `mix` | every output | `strength 60%, conditioning 30%, skill 10%`: largest first, rounded as the waffle is, 0% left out |
   | `movements` | every output | `run 20 days`, then `swing 17 days`; with more overdue, `swing 17 days, +2 more`; with none, `nothing overdue`; with no training in the last `3m`, `nothing trained in 3 months` |
   | `weighin` | every output | `185.2 lb latest`, then `+0.2 lb per week` (left out when there's no trend) |

   - `mix` with no sRPE load in its window, and any of these with no data, supplies no brief.
   - `weighin`'s trend is for the scale of the latest weigh-in. Scales read differently, so a trend across all of
     them can come only from switching scales. After a switch there's no trend until the new scale has weigh-ins on two
     days.
   - When `--latest` shows old data (decision 15), `weighin` says `185.2 lb on 2026-07-12`, then
     `none in last 3 months`, with no trend. `mix` puts its shares on the first line and `none in last 8 weeks` on the
     second.
   - `movements`' brief covers what `-m` or `watch` picks, or everything with neither, whatever the output and also with
     `--by group`.
4. **`movements -o overdue`** lists groups, and the movements in no group, each on one row. `-o table`, the default, is
   today's output.
   - **Overdue** means both: training days in two adjacent Sunday–Saturday weeks, counting only days in the last `3m`;
     and none in the last `2w`. Both windows are `time_window`'s, so 14 days since is overdue and 13 isn't. The weeks
     are `srpe`'s (TODO #19). On the author's log this finds the intent's nine; Monday weeks find 12.
   - **Columns:** `movement`, `overdue` (`yes` or blank), `since`, `last`, `days 3m`. There is no `usual gap`: the plain
     table is 93 columns wide on the author's log, and this one has to fit in 80.
   - **Order:** overdue rows first, longest since first. The rest follow, most recently trained first. Ties break by
     name. Movements never trained are left out.
   - `watch` and `-m` pick movements, and a picked movement in a group shows as its group. `-n` applies to the rows,
     not to the brief. `--by`, `--sort`, `--short` and `--long` don't apply, and a value other than their default is an
     error.
   - A movement in two groups counts for both.
5. **`mix -o waffle`:** ten rows of ten `■`, filled row by row, with the legend to the right (`■ strength 60%`).
   - Largest share first, `(uncategorized)` last. Shares round by largest remainder, ties in config order. A category
     that rounds to 0 is in the legend with no squares.
   - Colours are the terminal's own named colours, in a fixed order, and grey for `(uncategorized)`. With no colour
     (piped output) the squares look alike and the legend still gives the numbers.
   - With no load in the window it says `No sRPE load in this window.`, and with no config, `No categories configured
     for mix.`
6. **Which panels the TUI shows.** It reads the `summary` config itself, through `summary.py`, and runs the commands.
   - An item of `panels` is a command, or a list or tuple of two commands. Anything else is skipped with today's
     warning. The CLI `summary` runs only the first of a pair.
   - Without `panels`, the CLI keeps its five defaults and the TUI has its own four. In both, a default with no data in
     its first command is left out, and one that you chose says `no data`.

   | title | first | second |
   |---|---|---|
   | Load | `srpe -o load` | `srpe -o plot --latest 6m` |
   | Movements | `movements -o overdue` | |
   | Mix | `mix --latest 8w` | `mix -o waffle --latest 8w` |
   | Weight | `weighin -o stats --latest 3m` | `weighin -o plot --latest 6m` |

   - Without windows the bars and the weight trend cover the whole log (20 months of weigh-ins on the author's), which
     doesn't answer "where does my training stand?". They use `--latest`, so that opening the TUI after months off
     shows what the author was last doing. Load's table counts from today: after a break, 0 in the last 7 days is true.
   - Weight is left out only when the log has no weigh-ins.
   - Panels from a config are titled with their first command, as in the CLI. Only the defaults have names.
   - A user plugin named `summary` no longer changes the TUI, which needs commands and not a finished result. It
     still replaces the CLI's.
   - `'enabled': False` still doesn't affect the TUI (TODO #29).
7. **The left column.** A panel is always 4 rows (border and two lines), so nothing moves when a brief gets shorter.
   - The sessions list gets the rest, and at least 6 rows. When that doesn't fit, every panel but the selected one
     shrinks to its title row. Four panels fit whole at 80×24, exactly; a fifth makes them shrink.
   - The column is 36 wide, or 28 when the terminal is under 100 columns.
   - Panels are numbered from 1. One past the ninth has no number and is reached with `Tab`.
8. **Selection.** Exactly one panel or the sessions list is selected, shown by its border, and the main pane follows it.
   - `Tab` and `Shift+Tab` go round in screen order, the sessions list last. Clicking a panel selects it.
   - `0` highlights the session that was highlighted last, or the newest. `j`, `k`, the arrows, `Home`, `End` and
     `PgUp`/`PgDn` do nothing while a panel is selected.
   - With no panels, the app opens on the sessions list, and `Esc` goes there.
9. **The main pane** shows the first result, titled as its panel, and under it the second, titled with its command.
   Each has one border and no box inside it.
   - Heights: if both fit, the upper one is as tall as its content and the lower one gets the rest. If not, neither is
     squeezed below half unless its content is shorter: `upper = min(content, max(half, all − lower content))`.
   - `J`/`K` scroll 3 lines, and treat the two as one page: `J` scrolls the upper one to its end and then the lower
     one, and `K` goes back the same way.
   - Warnings show in full, in yellow, *below* the result. `mix` has 22 on the author's log, which would push the
     table off the screen.
   - A new selection starts at the top. A reload that keeps the selection keeps the scroll position.
10. **A session** shows a header (name or `(no name)`, date, `planned`, format, `file:line`), then one table.
    - **Rows:** this session's movements in order, then those only in the previous session, then `(srpe)` if either has
      one. Repeated names pair up in order, as in `progress`.
    - **Cells** are the sets in the log's notation. `last time` says `new` for a movement that wasn't there, and `this
      time` says `dropped` for one that's gone. Those rows, and rows whose sets or sRPE differ, are highlighted, with no
      colour for better or worse.
    - An entry with no sets shows with blank cells and is never highlighted. The previous session's are left out.
    - The `last time` header carries the date: `last time (2026-10-24)`. With nothing to compare there is no such
      column, and a dim line says `First session named <name>.` or `No name, so nothing to compare.`
    - **The lower pane** is titled `Notes`: the session's notes, the sRPE note as `srpe: …`, movement notes as
      `<movement>: …`, then the log's dated notes from that day. With none, there is no lower pane.
11. **Commands run at load, at each reload, and when the width for plots changes.** Plots are 60 columns wide and the
    main pane at 80×24 has about 49, so a plot would lose its right edge, which is the most recent weeks. The TUI sets
    `ox.plot`'s default width to the pane's, between 30 and 60, while it runs the commands. A plugin that passes its own
    `width` isn't affected. All eight default commands take about 40 ms on the author's log. Every rerun uses the last
    good log, so a failed reload still changes nothing. Plot height stays 22 rows and scrolls.
    - A panel command that writes a file (`wendler531 --file`) writes again at each run, and one that writes to the log
      reloads without end. ox can't tell which plugins write, so the plugin docs say not to use one as a panel.
12. **The status line** adds plugin warnings, in yellow, after the parse errors and joined by ` · `: the first of them,
    then ` (+2 more)`. They are the load warnings (a config that doesn't parse, or for an unknown plugin) and
    `summary`'s own config warnings. Other plugins' config warnings show with their panels. A failed reload and messages
    from `e` still come first and hide the rest.
13. **`TrainingLog.last_session(name, before=None)`** is the last completed session of that exact name, by date and then
    load order, optionally only those before a given session. `add`, `progress` and the session table all use it.
14. **The footer** lists `1-4 panel` (the real range; absent with no panels), `0 sessions`, `J/K scroll`, `e edit` and
    `q quit`.
15. **`--latest <count and unit>` is a third shared window flag,** beside `--since` and `--until`: `--latest 3m` is the
    3 months up to the newest data. `--since` keeps counting from today.
    - It counts back from the newest completed session, or for `weighin` the newest weigh-in, on or before today. The
      training plugins use the newest session whatever it holds, so `volume -m squat --latest 3m` is the last 3 months
      trained, and every plugin shows the same dates.
    - The window ends on that day, and starts as `--since` would counted from it. For `srpe -o load` that day is the
      as-of date. With no data to count from, it counts from today.
    - With `--since` or `--until` it's an error, and so is a date as its value. It replaces `mix`'s default of 8 weeks
      and, like `--since`, lifts `progress`'s default limit.
    - **Old data says so.** When the same window counted from today would hold no session (or weigh-in), a table carries
      a warning: `no sessions in the last 8 weeks; showing the 8 weeks to 2026-04-30`. Plots can't (TODO #21).
    - `movements` doesn't take it: "days since" only makes sense from today.

### Acceptance criteria
TUI criteria use `App.run_test()` with a log in `tmp_path`, at 120×40 unless they say otherwise. "Today" is
2026-10-31, a Saturday, wherever a date matters.

**Plugins and the CLI**
1. **`run_command`:** a good command returns its result. An unknown plugin, a bad flag, a missing required flag, a
   `ValueError` and a `RuntimeError` each return their message, and none raises. `--help` returns the usage line.
2. **CLI output unchanged:** `test_summary`, `test_summary_cli`, `test_panels`, `test_progress`, `test_movements` and
   `test_mix` pass with no change to an expected output. With the default config, `summary` shows the same five
   commands.
3. **Brief layout:** `strength 60%, conditioning 30%, skill 10%` gives `strength 60%, conditioning 30%` and `skill 10%`
   at 32 columns, and `strength 60%` and `conditioning 30% …` at 24. A third line is ignored. A table, a text and a plot
   without a brief show their first two rows or non-blank lines.
4. **Overdue,** with training days in 2026:

   | movement | days | overdue | why |
   |---|---|---|---|
   | `run` | 10-08, 10-11 | yes, 20 | weeks of 10-04 and 10-11 |
   | `swing` | 10-07, 10-14 | yes, 17 | the same weeks |
   | `press` | 10-10, 10-17 | yes, 14 | the 2 weeks start on 10-18 |
   | `squat` | 10-11, 10-18 | no | 13 days since |
   | `row` | 10-01, 10-15 | no | weeks of 09-27 and 10-11 aren't adjacent |
   | `dip` | 07-29, 08-05 | no | the 3 months start on 08-01 |
   | `pull-up` | 10-07, 10-14 | no | in group `pull` with `pull-up-ring`, trained 10-28 |

   The overdue rows are `run`, `swing`, `press`, in that order, and `pull` has one row. The brief is `run 20 days` and
   `swing 17 days, +1 more`. Without the group, `pull-up` is overdue. A planned session changes none of this.
   With "today" moved to 2027-03-31 the brief is `nothing trained in 3 months`, and every group still has its row.
5. **Overdue flags:** `-m pull-up` gives the `pull` row only. `-o overdue --sort last` is an error, and so is `-o nope`.
6. **Waffle:** shares of 50.6, 30.7 and 18.7% give 50, 31 and 19 squares (floors of 50, 30 and 18 leave 2, which go to
   the two largest remainders). Three equal shares give 34, 33 and 33, the first in the config getting 34. The squares
   always number 100. Piped output has no escape codes. The two messages of decision 5 show.
7. **Other briefs:** Load, Mix and Weight give the lines in decision 3 from hand-worked logs. A log with under a full
   week gives Load one line. With two scales, Weight uses the latest weigh-in's scale.
8. **Pairs:** `['srpe -o load', 'srpe -o plot']` shows only `srpe -o load` in the CLI `summary`. A list of one or three
   commands, or a pair holding a number, is skipped with a warning.
9. **`last_session`:** same-date ties go to the later in the log, planned sessions are never returned, and `before`
   excludes the session itself.

**TUI**
10. **Start:** a log with data for all four shows Load, Movements, Mix and Weight numbered 1–4 with their briefs, and
    the sessions list. Load is selected and shown in full, with its bars below.
11. **Config:** `'panels'` gives exactly those panels in order. A user plugin that knows nothing of briefs shows its
    first lines. A failing command shows its error in its panel and the main pane, and the app keeps running. `[]` opens
    on the newest session.
12. **Keys:** `1`–`4`, `0`, `Tab`, `Shift+Tab` (both wrapping), `Esc`, `j`/`k` and the arrows do what decision 8 says,
    with no `Enter`. Returning with `0` keeps the highlight.
13. **Scroll:** with both parts too tall, `J` moves the upper one to its end and then the lower one, and `K` reverses
    it, from a panel and from the sessions list.
14. **Edit:** `e` on a panel opens the log at line 1. On a session, it opens that session's file and line.
15. **Session table:** a changed, an unchanged, a new, a dropped and a no-sets movement, a repeated name and a changed
    sRPE each show as decision 10 says, with only the right rows highlighted. A first, an unnamed and a planned session
    show their cases, and the header has the format.
16. **Notes:** the lower pane holds all four kinds in order. A session with none has no lower pane.
17. **80×24:** the column is 28 wide, all four panels show their briefs, and the sessions list is 6 rows. The plot's
    right border is on screen. With six panels, only the selected one keeps its brief.
18. **Resize:** going from 120 to 80 columns redraws the plots narrower and keeps the selection.
19. **Reload:** the selected panel stays selected, by command, or the first one is selected if it's gone. A selected
    session keeps its place, as now. A failed reload leaves every panel, the main pane and the list as they were, also
    after selecting another panel or resizing.
20. **Status line:** a typo in the config (`'panel'`) shows `summary config: unknown key 'panel'; ignored`. Two warnings
    show the first and `(+1 more)`. A parse error and a warning show together.
21. **Read-only:** the existing test still holds after visiting every panel and session.
22. **By eye,** on the author's log at 120×40 and 80×24, with nothing from it committed: each panel, a session with
    notes, and the waffle's colours on a dark and a light background.

**`--latest`**

23. **Window:** with the newest completed session on 2026-04-30, `mix --latest 8w` covers 2026-03-06 to 2026-04-30 and
    warns `no sessions in the last 8 weeks; showing the 8 weeks to 2026-04-30`. With a session on 2026-10-30 it covers
    2026-09-05 to 2026-10-30 and doesn't warn. All six plugins take the flag. A planned or a future session doesn't move
    the window. `weighin` counts from the newest weigh-in, whatever the sessions.
24. **Errors:** `--latest` with `--since` or `--until`, `--latest 2026-01-01` and `--latest 8x` each fail with a message
    naming `--latest`.
25. **Old data in the TUI:** with the newest weigh-in on 2026-07-12, the Weight panel says `185.2 lb on 2026-07-12` and
    `none in last 3 months`, and the main pane has the stats with the warning below them. With the last session on
    2026-04-30, Load's table says 0 for the last 7 days above bars that end in that week, and Mix's brief ends in
    `none in last 8 weeks`. The CLI `summary` still runs its own five commands.

## Plan

Twelve build commits, each with `uv run pytest` and `uv run ruff check src/ tests/` green. Steps 1–7 change the plugins
and the CLI, and tests decide them (Sonnet, one session). Steps 8–12 are the overdue rule and the TUI (Opus, a new
session, and another for step 12's look by eye). AC numbers refer to `## Spec`'s acceptance criteria.

Facts for the build (checked 2026-12-23 on Textual 8.2.8, rich 14.2.0, plotext 5.3.2):
- **`ox.cli` already has a `run_command(state, command, args)`,** the REPL and one-shot dispatch. Step 1 renames it to
  `dispatch`, which frees the name.
- **`weighin` doesn't take `today`,** and neither do `volume` and `e1rm`, so relative windows count from the real date
  in tests. Step 5 adds it to all three.
- **A reload that fails late still changes the plugin registry** (TODO #31: two stored queries with one name). The TUI
  now reruns commands after a failed reload, so `reload` has to put `PLUGINS`, `USER_PLUGINS` and `LOAD_WARNINGS` back.
- **`plot` functions bind their default width when defined,** so a settable default needs `width: int | None = None`.
  Bars and the trend plot come out exactly as wide as asked at 30, 49 and 60 columns.
- **A `Static` with only a top border is one row that shows its title:** `height: 1; border: none; border-top: round`.
- **`border_title` reads a plain string as markup.** A `rich.text.Text` shows `-m '[ab]*'` as it is.
- **`App.bind(..., key_display="1-4")` works at run time,** followed by `refresh_bindings()`, so the footer can show the
  real range.
- **The first `Resize` event comes before `Mount`** and carries the size. A second one follows with the same size.
- **Pane width:** terminal − column − 2 (border) − 1 (scrollbar), with `scrollbar-size-vertical: 1` and
  `scrollbar-gutter: stable`. That is 49 at 80 columns, and 60 or more from 91 up, where resizing reruns nothing.
- **Computing overdue for the plain `movements` table calls `match_entries` on the groups,** whose warnings that table
  doesn't show today. They must be dropped there, or AC 2 breaks.

### 1. `tui-panels: run plugin commands in one place` (Sonnet)
- `src/ox/plugins.py`: `CommandOutcome` (`result`; `stopped`, one of `"help"`, `"usage"`, `"failed"` or None;
  `message`; `usage`) and `run_command(ctx, command, today=None)`, as decision 1 says. `message` is None when only the
  usage line applies (`--help`, or no arguments where one is required), so the CLI doesn't print it twice.
- `src/ox/cli.py`: `run_command` becomes `dispatch`. `run_plugin` keeps the exit codes and the printing.
- `src/ox/builtins/summary.py`: `_run_panel` keeps only its two "can't be a panel" checks. `_takes_today` moves to
  `plugins.py`.
- `src/ox/tui.py`: `home_renderable` calls it too, until step 10 removes it.
- Tests: AC 1 in `tests/test_plugins.py`, and a `--help` panel in `tests/test_summary.py`. `tests/test_cli_oneshot.py`
  imports `dispatch`. The rest of the suite passes unchanged (AC 2).

### 2. `tui-panels: find the last session of a name in one place` (Sonnet)
- `src/ox/data.py`: `TrainingLog.last_session(name, before=None)`. `before` is found by identity, since equal sessions
  can appear twice.
- `src/ox/add.py` and `src/ox/tui.py`: use it; `add.last_session` and `tui.previous_session` go.
- `src/ox/builtins/progress.py`:
  - `progress_report` applies the window and the limit first, then looks up each remaining session's previous one.
  - `pair_movements(prev, cur)` returns `(before, now)` pairs: this session's movements in order, then the dropped ones.
    An entry with no sets in `cur` is kept with no `before`; one in `prev` is left out. `session_changes` is built on
    it. `_notation` and `_srpe` become `sets_notation` and `srpe_text`, for step 9.
- Tests: AC 9 in `tests/test_data.py`, taking over the tests from `test_add.py` and `test_tui.py`. `pair_movements` in
  `tests/test_progress.py`, whose existing tests don't change.

### 3. `tui-panels: let a result carry a brief` (Sonnet)
- `src/ox/plugins.py`: `brief: tuple[str, ...] = ()`, last on `TableResult`, `TextResult` and `PlotResult`.
  `PlotResult.lines` is `list[str | Text]`.
- `src/ox/render.py`:
  - `brief_lines(result, width) -> list[str]`: decision 2's layout, a pure function measuring with `cell_len`.
  - `brief_renderable(panel, width)`: an error in red, `no data`, or the lines.
  - `full_renderable(panel)`: what the main pane shows, with warnings in full below and no `N row(s)` footer.
  - `render_result(result, out, err)`, moved from `cli.py`. `cli.render_result(result)` stays as a one-line call that
    passes its two consoles, because tests import it.
- Tests: AC 3 in a new `tests/test_render.py`. Also there: a single item too long, ` …` itself not fitting, `Text` plot
  lines, an error over two lines, and a panel with warnings.

### 4. `tui-panels: let a summary panel be a pair of commands` (Sonnet)
- `src/ox/builtins/summary.py`: `_read_config` returns `(first, second or None)` pairs. `summary_report` runs the first
  of each.
- `src/ox/plot.py`: `width: int | None = None` in `scatter`, `multi_series` and `bar`, and a context manager
  `default_width(width)` that restores the old default on the way out, also after an exception.
- Tests: AC 8 in `tests/test_summary.py`. In `tests/test_plot.py`: a plot inside `default_width(49)` is 49 wide, an
  explicit `width` wins, and the default is 60 again afterwards.

### 5. `tui-panels: add --latest beside --since and --until` (Sonnet)
- `src/ox/sql_utils.py`: `LATEST_PARAM`, and `time_window` gains `latest` and `newest`, the date it counts back from.
  `old_data_warning(latest, newest, today, noun)` gives decision 15's line, or None. Months clamp as for `--since`.
- `src/ox/builtins/_entries.py`: `newest_session(db, today)`, the newest completed session's date.
- `volume`, `e1rm`, `weighin`, `srpe`, `mix` and `progress` take the flag and put the warning on their tables; `volume`,
  `e1rm` and `weighin` also take `today`. `mix` needs its 8 weeks applied inside the function, so that the default
  doesn't count as a `--since`.
- Tests: AC 23 and 24 in `tests/test_time_windows.py`, with one case for each plugin and one for `srpe -o load`.

### 6. `tui-panels: give srpe and weighin a brief` (Sonnet)
- `src/ox/builtins/srpe.py`: `_load_report` sets the brief; `srpe_report`'s `dataclasses.replace` keeps it.
- `src/ox/builtins/weighin.py`: sets the brief on every output from the weigh-ins in the window, with one decimal and
  never `-0.0`, and decision 3's other form when the data is old.
- Tests: AC 7 for Load and Weight, and Weight's brief in AC 25, in `tests/test_srpe.py` and `tests/test_weighin.py`,
  with the hand calculation written out beside each expected value.

### 7. `tui-panels: add a waffle chart to mix` (Sonnet)
- `src/ox/builtins/mix.py`: `output` (`-o`, `table` or `waffle`). `whole_shares(values) -> list[int]` rounds by largest
  remainder with ties in order, and both the brief and the waffle use it. The brief has decision 3's form for old data.
  A legend longer than ten rows runs on below the squares.
- Tests: AC 6, and Mix's part of AC 7, in `tests/test_mix.py`. A no-colour console shows no escape codes.

### 8. `tui-panels: list overdue movements` (Opus)
- `src/ox/sql_utils.py`: `week_start(d)`, moved from `srpe._week_start`. `srpe` imports it.
- `src/ox/builtins/movements.py`: `output` (`-o`, `table` or `overdue`), and one function that turns the picked
  movements into rows by group, with an overdue flag. The overdue table and the brief both come from it.
  - The brief covers what `-m` or `watch` picks, whatever the output, `--by group` included, and says when nothing was
    trained in 3 months.
  - In `-o table`, its `match_entries` warnings are dropped.
- Tests: AC 4 and AC 5 in `tests/test_movements.py`: the spec's table as one log, once with the group and once without.
  Also a movement in two groups, `watch` picking one member, `-n 1` leaving the brief alone, and the plain table's
  warnings unchanged with a group that matches nothing. Run AC 2's test files.

### 9. `tui-panels: show a session as one table` (Opus)
- `src/ox/session_view.py` (new, no Textual): `session_renderable(log, s, root)` for the header and table, and
  `notes_renderable(log, s)`, which is None when there are none. A file of its own keeps `tui.py` to layout and keys.
- `src/ox/tui.py`: `detail_renderable` goes. The current main pane shows the table and then the notes, until step 11
  gives the notes their own pane.
- Tests: AC 15, and the content of AC 16, in a new `tests/test_session_view.py`. Highlighting is checked on the cells'
  styles. The detail tests in `tests/test_tui.py` change to match.

### 10. `tui-panels: put the panels in the left column` (Opus)
- `src/ox/builtins/summary.py`: `TUI_PANELS`, decision 6's table, and `tui_panels(ctx, today=None)`, which returns each
  panel's title, command, first result and second result (or None), and the config warnings.
- `src/ox/tui.py`:
  - `column_width(width)` and `collapsed(height, count)`: pure functions for decision 7. The panels sit in a container
    that scrolls to the selected one, for a log with more panels than rows.
  - `OxApp` takes `today=None` and owns the selection, a panel's index or the sessions list. Focus follows it and not
    the reverse, because Textual drops focus when the terminal loses it. The main pane takes no focus.
  - `Tab` and `Shift+Tab` are priority bindings, since Textual's own move focus. `1`–`9`, `0`, `Esc`, a click on a
    panel and a click in the list all go through one `select` method.
  - A `Highlighted` message from the list changes the main pane only while the list is selected. Reloading the list
    sends them too.
  - Reload keeps a panel by its command. If a command is there twice, the same position wins.
  - `home_renderable` goes. The main pane shows only the first result for now.
- Tests, in `tests/test_tui.py`: AC 10 without the bars, AC 11, 12 and 14, the reload cases of AC 19 with no resize, and
  AC 17 without the plot. The tests of the old home view go. Unit tests cover the two pure functions.

### 11. `tui-panels: split the main pane` (Opus)
- `src/ox/tui.py`:
  - An upper and a lower `VerticalScroll`, neither taking focus. `split(height, upper, lower)` is decision 9's formula
    as a pure function, on heights that include the borders. A content's height is its line count, rendered at the
    pane's width.
  - `J`/`K` scroll 3 lines through both as one page.
  - `plot_width(width)`, between 30 and 60. The first resize runs the commands inside `plot.default_width`, and a later
    one reruns them only if the plot width changed.
  - `reload` puts the plugin registry and its warnings back when it fails.
- Tests: the rest of AC 10, 16, 17 and 19, and AC 13, 18 and 25. The failed reload in AC 19 uses two stored queries with
  one name and a dropped `@plugin` line, then resizes: the user plugin's panel still shows its result. Unit tests of
  `split`: both fit, neither fits, and either one short.

### 12. `tui-panels: show config warnings, and document the new TUI` (Opus)
- `src/ox/tui.py`: the status line's warnings (decision 12), from a copy of `LOAD_WARNINGS` taken at each good load,
  then the summary's. The footer's real panel range (decision 14).
- Tests: AC 20, AC 21, and the footer with four panels and with none.
- Before the look by eye: draft `movements` groups for the author's log with them. It has none, and without them five of
  the nine overdue movements are ones they replaced with a variation. That edit is to the author's log, not this repo.
- By eye, before the docs: AC 22, on the author's log, read-only, with nothing from it saved in the repo. Fixes go in
  this commit if they're small, or one of their own.
- Close-out:
  - `docs/plugins.md`: `brief`, `movements -o overdue`, `mix -o waffle`, pairs in `panels`, the TUI's defaults,
    `--latest` (in "Helpers" too), `ox.plot`'s default width, and not using a command that writes a file as a panel.
    `docs/api-reference.md`: the `brief` field.
  - `docs/cli-reference.md`: the `tui` section rewritten, with its keys.
  - `CHANGELOG.md` Unreleased: the `tui` entry rewritten, since the first layout was never released. New entries for
    `--latest`, `movements -o overdue`, `mix -o waffle` and briefs.
  - `CLAUDE.md`: `session_view.py` in the project structure, and `OxApp`'s `today`.
  - `docs/work/TODO.md`: #19's trigger has been met, as `movements` is a second plugin that bins by week. Say so there.
    #31 can drop the TUI's registry workaround.
  - `STATUS.md`: `tui-panels` under Done, and Next starting at #31.
  - `SPEC.md` and `GLOSSARY.md`: check them against what was built. The spec commit already changed them.
  - Suggest a checkpoint: the last was after `repl-summary`, three units back.
- Merging: `tui`, `default-log` and this branch can go to `main` once the author accepts the layout (`STATUS.md`).

### Verification
After step 12, run the full suite and Ruff, then go through all 25 acceptance criteria and report each as met or not.
Open `uv run ox examples/advanced.ox tui` in a real terminal at 120×40 and 80×24: every panel, a session with notes, a
resize across 100 columns while a plot shows, an edit made in another window, and a typo in the `summary` config.

### Notes from the build
- **Waffle colours go by rank, not config order,** and leave out magenta. By config order, with seven categories and six
  colours, the author's two largest shares were both blue. Textual also replaces the terminal's named colours with its
  own, and draws magenta and red alike on a dark background.
- **`App.size` is the old size inside `on_resize`,** because Textual's own handler runs after the app's. The app lays
  itself out in the next callback (`call_next`).
- **`is_mounted` is already true before `on_mount` has run,** so the app has its own `ready` flag.
- **The footer's range uses `check_action`,** with one binding for each possible range, and not `App.bind`, which
  Textual says may go away.
- **AC 2's `test_mix` changed in one place:** `mix`'s 8 weeks are no longer its `--since` flag's default, which the test
  asserted. The tests listing the flags of `mix`, `progress`, `movements`, `volume` and `weighin` gained the new ones.
  No expected output changed.
- **Seen at 80 columns on the author's log:** the overdue table's names and dates were cut (`deadli…`, `2026-1…`), since
  it was sized for 80 columns and the pane has 49. The author chose to drop `days 3m` when the table doesn't fit
  (2026-12-23), through a `spare` field on `TableResult` that any plugin can use. `weighin -o stats` is still cut.
- **`test_lint.py` before `test_cli_oneshot.py` fails `test_add_needs_a_terminal`,** before this unit too: the REPL
  tests leave a prompt_toolkit input behind. Pytest's own order hides it.
- **The sessions list is an `OptionList`,** not a `ListView` (2026-12-23, after the build). A `ListView` holds two widgets
  for each session, and laying out the author's 1,211 took about 6 of the 7 seconds the TUI needed to open. An
  `OptionList` is one widget. Its own up and down go round from one end to the other, so `SessionList` replaces them.
