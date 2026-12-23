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
