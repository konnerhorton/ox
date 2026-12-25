---
icon: material/api
---

# API Reference

## Basic Usage

```python
from pathlib import Path
from ox.load import parse_file

log = parse_file(Path("training.ox"))

for session in log.sessions:
    print(f"{session.date}: {session.name}")
    for movement in session.movements:
        print(f"  {movement.name}: {movement.total_reps} reps")
```

`parse_file` reads the log and its includes. An entry with an error is left out, and `log.issues` says what and where.
It raises `ox.load.LoadError` only when the file itself can't be read.

`ox.load.load_log` loads everything the `ox` command does. It returns a `LoadedLog` with the parsed `log`, its SQLite
database `db`, every issue in `issues` (those with plugins included), and the plugin context `ctx`:

```python
from ox.load import load_log
from ox.plugins import run_command

loaded = load_log(Path("training.ox"))
table = run_command(loaded.ctx, "volume -m squat").result
```

## Data Structures

All are frozen dataclasses with `slots=True`.

### TrainingLog

| Attribute | Type |
|---|---|
| `sessions` | `tuple[TrainingSession, ...]` |
| `notes` | `tuple[Note, ...]` |
| `weigh_ins` | `tuple[WeighIn, ...]` |
| `queries` | `tuple[StoredQuery, ...]` |
| `movement_definitions` | `tuple[MovementDefinition, ...]` |
| `issues` | `tuple[Issue, ...]` |

**Properties:** `completed_sessions`, `planned_sessions`

**Methods:** `movements(name=None)`, `movement_history(name)`, `most_recent_session(name)`

### TrainingSession

| Attribute | Type |
|---|---|
| `date` | `datetime.date` |
| `name` | `str \| None` |
| `completed` | `bool` (`False` marks a planned session) |
| `movements` | `tuple[Movement, ...]` |
| `notes` | `tuple[Note, ...]` |
| `srpe_rating` | `int \| None` |
| `srpe_duration` | `datetime.timedelta \| None` |
| `srpe_note` | `str \| None` |

### Movement

| Attribute | Type |
|---|---|
| `name` | `str` |
| `sets` | `list[TrainingSet]` |
| `note` | `str \| None` |

**Properties:** `total_reps`, `top_set_weight`

**Methods:** `total_volume()`, `total_distance()`, `total_duration()`, `to_ox(compact_reps=False)`

### TrainingSet

| Attribute | Type |
|---|---|
| `reps` | `int` |
| `weight` | `Quantity \| None` |
| `duration` | `datetime.timedelta \| None` |
| `distance` | `Quantity \| None` |

`weight`, `duration` and `distance` each apply to every rep in the set, so totals multiply by
`reps`: `3x6 50yd` covers 900yd, and `3x5 PT30S` takes 7m30s.

**Properties:** `volume` (`reps × weight`, or `None` for BW), `total_distance` (`reps × distance`),
`total_duration` (`reps × duration`); each is `None` when the field is absent

### MovementDefinition

| Attribute | Type |
|---|---|
| `name` | `str` |
| `equipment` | `str \| None` |
| `tags` | `tuple[str, ...]` |
| `note` | `str \| None` |
| `url` | `str \| None` |

Parsed from `@movement` blocks. Used by the LSP for name completion; queryable directly off the log.

### WeighIn

| Attribute | Type |
|---|---|
| `date` | `datetime.date` |
| `weight` | `Quantity` |
| `time_of_day` | `str \| None` |
| `scale` | `str \| None` |

### Note

| Attribute | Type |
|---|---|
| `text` | `str` |
| `date` | `datetime.date \| None` |

### StoredQuery

| Attribute | Type |
|---|---|
| `name` | `str` |
| `sql` | `str` |
| `date` | `datetime.date` |

### Issue

Something wrong in a log: an error when part of the log is left out because of it, a warning when nothing is.

| Attribute | Type |
|---|---|
| `file` | `Path \| None` |
| `line`, `end_line` | `int`, counted from 1 |
| `col`, `end_col` | `int`, in characters, counted from 0 (`lint` prints them from 1) |
| `message` | `str` |
| `severity` | `str` (`"error"` or `"warning"`) |
| `left_out` | `tuple[int, int] \| None`, the first and last line of the entry left out |

### PluginContext

What a plugin gets as its first argument.

| Attribute | Type |
|---|---|
| `db` | `sqlite3.Connection` |
| `log` | `TrainingLog` |
| `plugins` | `dict[str, dict]`, every plugin loaded with the log, by name |

## Working with Units

ox uses [pint](https://pint.readthedocs.io/) for weights:

```python
weight = movement.sets[0].weight

weight.to('kg')          # convert
weight.magnitude         # numeric value
weight.units             # unit object

from ox.units import ureg
if weight > 100 * ureg.pound:
    print("Heavy!")
```

## Database Layer

Load into SQLite for complex queries:

```python
from ox.db import create_db

conn = create_db(log)
rows = conn.execute("""
    SELECT movement_name, SUM(reps * weight_magnitude) AS volume
    FROM training
    WHERE movement_name = 'squat'
    GROUP BY movement_name
""").fetchall()
```

Distance and duration are stored per rep too, so multiply by `reps` when totalling:

```python
rows = conn.execute("""
    SELECT movement_name, distance_unit,
           SUM(reps * distance_magnitude) AS total_distance,
           SUM(reps * duration_seconds) AS total_seconds
    FROM training
    GROUP BY movement_name, distance_unit
""").fetchall()
conn.close()
```

**Tables:** `sessions`, `movements`, `sets`, `notes`, `session_notes`, `weigh_ins`, `queries`

**Views:** `training` (denormalized join of sessions/movements/sets)

## Round-trip Serialization

```python
session.to_ox()     # serialize session to .ox format
movement.to_ox()    # serialize movement
note.to_ox()        # serialize note
```

## Plugin API

Plugins receive a `PluginContext` and return one of three result types. All are frozen dataclasses in `ox.plugins`.

### PluginContext

| Attribute | Type |
|---|---|
| `db` | `sqlite3.Connection` |
| `log` | `TrainingLog` |

### TableResult

| Attribute | Type |
|---|---|
| `columns` | `list[str]` |
| `rows` | `list[tuple]` |
| `warnings` | `tuple[str, ...]` |
| `brief` | `tuple[str, ...]` |
| `spare` | `tuple[str, ...]` |

### TextResult

| Attribute | Type |
|---|---|
| `text` | `str` |
| `brief` | `tuple[str, ...]` |

### PlotResult

| Attribute | Type |
|---|---|
| `lines` | `list[str \| rich.text.Text]` |
| `brief` | `tuple[str, ...]` |

`brief` is optional: at most two plain lines that stand for the result in the TUI's small panels. See
[Writing a Plugin](plugins.md#writing-a-plugin).

See [Plugins](plugins.md) for a walkthrough of writing a plugin and registering it via `register()`.
