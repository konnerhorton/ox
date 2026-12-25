# TODO

Items to fix, research or decide. Refer to them as "TODO #n"; numbers are never reused or
renumbered. When an item is resolved, move any decision into `SPEC.md` or the feature's
living doc and delete it here.

- [ ] **#6 Map `format:` values to a more descriptive data structure.** A short `format:` value (e.g.
  `"pavel-sprints"`) can't hold a full protocol on its own, and the author wants to know a session's full layout years
  later. Pavel sprints are 6 × (8s work / 22s rest) per set with 2 min between sets, and a `set-rest` argument on
  `intervals` was rejected as verbose and confusing. An alternating EMOM needs its movements and the length of a set.
  Instead, a format name could refer to a definition written once elsewhere and not repeated in each session, as
  `@template` blocks might (`STATUS.md` Open: the grammar parses them, nothing processes them, and `format:` has no link
  to them). Work/rest targets may stay plain text. Until then, `formats` recognizes a named protocol by name and
  describes it in text.

- [ ] **#14 Lint on save in the micro plugin.** Run `ox` lint from an `onSave` callback and show diagnostics with
  `buffer.NewMessage`, the way micro's built-in `linter` plugin works. The TUI's status line only counts issues.
  Trigger: finding a mistake after an edit is slow.

- [ ] **#26 A BJJ skills panel.** The summary's intent wanted the latest `skill:` entries with their notes, which
  say more about skill work than a load number. No plugin lists them yet, and `summary` only arranges plugins that
  exist. Note the `training` view drops movement entries with no sets, so the plugin must read `movements`.
  Trigger: a plugin that lists `skill:` entries.

- [ ] **#30 `quick-add`: log one line from the shell, and see the latest sessions.** From the author's use of jrnl and
  topydo (2026-12-23): `ox add "squat: 135lb 5x5"` appends a single-line entry dated today, `ox add yesterday "..."`
  another day, and `ox last 5` shows the most recent sessions. `ox add` alone keeps its prompts. To settle: which date
  words it takes, how it tells a date from a line, and whether it previews before writing. `add.py` already checks a
  line with the parser before writing. It should also work from a script, with no terminal. Watch the start time:
  importing `ox.cli` takes about 0.6 s, some 0.35 s of it `pint` (measured 2026-12-23), which could build its registry
  on first use, define only the units ox needs, or use its on-disk cache (`cache_folder`). Trigger: the TUI has been
  used for a while.

- [ ] **#32 `/` to filter the TUI's sessions list** by session or movement name. The author's list is over 1,200 lines
  long. Trigger: finding an old session is slow.

- [ ] **#33 Gaps in `srpe -o plot`.** It draws a bar only for a week that has sRPE, side by side with the next, so a
  break doesn't show: 6 months of the author's log is 19 bars for about 26 weeks. Every week in the window should have
  its place, and a week with no sessions should look different from one whose sessions have no `srpe:`. The x-labels
  also change between runs with `PYTHONHASHSEED`, because plotext picks which to drop through a set: choose them in
  `ox.plot` and pass them with `xticks`. Trigger: the gaps mislead in use.

- [ ] **#35 Wrong numbers from `volume` and the shared SQL helpers.** Three bugs, checked 2026-12-24:
  - `volume` counts planned sessions. With 100 lb x 1 done and 200 lb x 1 planned (`completed: false`), `volume -m
    squat` reports 300 lb over 2 reps. `wendler531` writes planned sessions, so adding a cycle to the log inflates its
    volume. `e1rm`, `srpe`, `mix`, `movements` and `progress` leave them out, each with its own check. Consider one
    place for the rule, so that a new plugin gets it without asking.
  - Weights not in kg or lb are wrong: 1000 g x 1 shows as 1000 lb, where `e1rm` shows 2.2 lb. The grammar takes `g`,
    `oz`, `stone`, `t`, `grain`, `ct` and more, but `weight_sql_expr` in `ox.sql_utils` converts only `kilogram` and
    `pound` (`_DB_UNITS`) and passes other numbers through. User plugins that call it are wrong the same way. Cover
    every unit the grammar takes, and fail on one it doesn't know.
  - Weeks disagree. In `ox.sql_utils.TIME_BINS`, `weekly` starts on Sunday (`%w`) and `weekly-num` numbers Monday-based
    weeks (`%W`), while `srpe`'s `weekly-num` is Sunday-based (`%U`). Make them all Sunday-based.

  Trigger: none needed, they're bugs, though the author's log holds no weight in another unit.

- [ ] **#37 Compare a session with more than the last one in the TUI.** The main pane sets a session beside only the
  latest earlier one of the same name (`session_renderable` in `session_view.py`). The author wants to look further
  back: a configurable number of earlier sessions, 3 by default (2026-12-25). To settle: where the setting goes (the log,
  per SPEC "CLI"), what the highlighting and `new`/`dropped` compare with, whether a movement missing from the last
  session but in an older one is shown, what gives way at 80 columns, and whether `progress` follows. Trigger: none
  needed, the author asked for it; the details are for its intent.

- [ ] **#38 `weighin-scales`: tell scales apart in the Weight panel.** The plot separates scales only by marker shape,
  and at 80 columns the `stats` table cuts long scale names, so rows can look the same. Give each scale a colour, the
  same in the plot's points, its legend and the table, and keep the marker shapes for terminals without colour. Never
  cut a scale's name: drop `min` and `max` first. It applies to `weighin` on the command line too. The default windows
  stay (3 months for the table, 6 for the plot), so scales used earlier show only with #39. Trigger: the TUI has been
  used for a while.

- [ ] **#39 `panel-window`: change a panel's time window live in the TUI.** Proposed (2026-12-25): `[` and `]` step the
  selected panel through `1m`, `3m`, `6m`, `1y`, `2y` and `all`, changing `--latest` in each of its commands that
  already has it, both to the same value. So Load changes only its plot, and Movements nothing. The main pane's title
  shows the window. It's kept until the TUI quits, reloads included, and never written to the log. No plugin changes: a
  panel is a command string, and one takes 2–6 ms to run on the author's log. Changing any option live would also need
  plugins to declare each option's allowed values, and a menu: wait for a second option worth it. Trigger: the TUI has
  been used for a while.
