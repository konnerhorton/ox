# Ox

The words ox uses for what it shows you about a training log.

## Language

**Panel**:
A plugin command's titled result, shown among others. It means the same in the CLI and the TUI.
_Avoid_: widget, box, tile

**Summary**:
The panels a log is configured to show together, and the plugin that runs them.
_Avoid_: dashboard, home; and not for the short text of one panel (that's its brief)

**Brief**:
The few lines that stand for a panel's result where there's no room for all of it.
_Avoid_: summary, preview

**Group**:
Movements a log names together, so that training any of them counts as training the group.
_Avoid_: family, category (a category is a share of the training mix)

**Overdue**:
Said of a movement or group that was being trained regularly and has since lapsed.
_Avoid_: stale, neglected

**Sessions list**:
The TUI's fixed list of every session in the log, newest first. It isn't a panel.
_Avoid_: sessions panel

**Main pane**:
The TUI's large area, which shows whatever is selected in full.
_Avoid_: main panel, detail pane

**Lower pane**:
The bottom part of the main pane when it's split, showing a panel's second command or a session's notes.
_Avoid_: secondary panel, detail pane

**Issue**:
Something wrong in a log, shown with its file and line. It's an error when part of the log is left out because of it,
and a warning when nothing is.
_Avoid_: problem, diagnostic, parse error
