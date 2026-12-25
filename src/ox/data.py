"""Data structures for training logs."""

from dataclasses import dataclass, field
from datetime import datetime, date, time, timedelta
from pathlib import Path
from typing import Optional, List, Iterator, Literal
from pint import Quantity

from ox.duration import format_iso_duration

DATE_FORMAT = "%Y-%m-%d"


@dataclass(frozen=True, slots=True)
class Issue:
    """Something wrong in a log: an error when part of the log is left out because
    of it, a warning when nothing is.

    Attributes:
        line: 1-based line it starts on
        col: 0-based column it starts at, in characters
        end_line: 1-based line it ends on
        end_col: 0-based column it ends before, in characters
        message: What's wrong
        severity: "error" or "warning"
        file: Absolute path of the file it's in, or None for text that isn't
            from a file
        left_out: The first and last line of the entry left out, or None when
            no entry is
    """

    line: int
    col: int
    end_line: int
    end_col: int
    message: str
    severity: str
    file: Optional[Path] = None
    left_out: Optional[tuple[int, int]] = None

    @classmethod
    def at_directive(
        cls, file: Path, line: int, message: str, severity: str = "error"
    ) -> "Issue":
        """An issue about the file or plugin that a directive names. It's at the
        directive's line, and names no lines left out."""
        return cls(
            line=line,
            col=0,
            end_line=line,
            end_col=0,
            message=message,
            severity=severity,
            file=file,
        )


@dataclass(frozen=True, slots=True)
class Note:
    text: str
    date: Optional[date] = (
        None  # set for standalone note_entry; None for in-session note_line
    )

    def to_ox(self) -> str:
        return f'{self.date.strftime(DATE_FORMAT)} note "{self.text}"'


@dataclass(frozen=True, slots=True)
class StoredQuery:
    name: str
    sql: str
    date: date


def _format_magnitude(quantity: Quantity) -> str:
    """Render a magnitude, dropping the decimal point when the value is whole."""
    mag = quantity.magnitude
    return str(int(mag) if mag == int(mag) else mag)


def _format_weight(weight: Quantity) -> str:
    """Format a Quantity as an ox weight string like '24kg' or '135lb'."""
    unit_map = {"kilogram": "kg", "pound": "lb"}
    unit_str = unit_map.get(str(weight.units), str(weight.units))
    return f"{_format_magnitude(weight)}{unit_str}"


# pint's canonical unit names are spelled out; the grammar accepts both these
# symbols and the long names, so emitting the symbol keeps lines terse.
_DISTANCE_SYMBOLS = {
    "meter": "m",
    "kilometer": "km",
    "centimeter": "cm",
    "millimeter": "mm",
    "inch": "in",
    "foot": "ft",
    "yard": "yd",
    "mile": "mi",
    "nautical_mile": "nmi",
}


def _format_distance(distance: Quantity) -> str:
    """Format a Quantity as an ox distance string like '500m' or '3mi'."""
    unit_str = str(distance.units)
    return f"{_format_magnitude(distance)}{_DISTANCE_SYMBOLS.get(unit_str, unit_str)}"


def _format_measure(values: list, format_one) -> Optional[str]:
    """Collapse a per-set field to a single token, or a `/`-list when it varies.

    Args:
        values: One entry per set, each the field's value or None
        format_one: Renders a single non-None value

    Returns:
        The serialized field, or None if no set carries it

    Raises:
        ValueError: If the field is present on some sets but not others. The
            .ox format has no token for "absent here", and the parser cannot
            produce this shape — every measure broadcasts across all sets.
    """
    present = [v is not None for v in values]
    if not any(present):
        return None
    if not all(present):
        raise ValueError(
            "Cannot serialize a measure present on only some sets: "
            f"{[format_one(v) if v is not None else None for v in values]}"
        )
    if all(v == values[0] for v in values):
        return format_one(values[0])
    return "/".join(format_one(v) for v in values)


@dataclass(frozen=True, slots=True)
class WeighIn:
    date: date
    weight: Quantity
    time_of_day: Optional[time] = None
    scale: Optional[str] = None

    def to_ox(self) -> str:
        date_str = self.date.strftime(DATE_FORMAT)
        w = _format_weight(self.weight)
        ts = f" T{self.time_of_day.strftime('%H:%M')}" if self.time_of_day else ""
        sc = f' "{self.scale}"' if self.scale else ""
        return f"{date_str} W {w}{ts}{sc}"


@dataclass(frozen=True, slots=True)
class Entry:
    """Base class for log entries.

    Attributes:
        date: Entry date
        completed: Whether the training actually happened. False marks a
            planned session and forces the block form, since a single-line
            entry has no way to say it.
    """

    date: datetime.date
    completed: bool


@dataclass(frozen=True, slots=True)
class TrainingSet:
    """A single set of an exercise.

    The four attributes are independent and may co-occur: a set can carry reps,
    weight, duration, and distance at once (e.g. `row: 500m PT2M 5x1`).

    Weight, duration and distance each apply to every rep in the set, so totals
    multiply by reps: `3x6 50yd` is 6 reps of 50yd per set, and `3x5 PT30S` is
    5 reps of 30s per set.

    Attributes:
        reps: Number of repetitions. Always present; a movement with no rep
            scheme yields a single set of reps=1.
        weight: Weight for each rep (optional), assumes bodyweight if no weight listed
        duration: Time for each rep (optional), e.g. an isometric hold
        distance: Distance covered in each rep (optional)
    """

    reps: int
    weight: Optional[Quantity] = None
    duration: Optional[timedelta] = None
    distance: Optional[Quantity] = None

    @property
    def volume(self) -> Optional[Quantity]:
        """Calculate volume (reps * weight)."""
        return self.weight * self.reps if self.weight else None

    @property
    def total_distance(self) -> Optional[Quantity]:
        """Distance across all reps (reps * distance), or None without distance."""
        return self.distance * self.reps if self.distance is not None else None

    @property
    def total_duration(self) -> Optional[timedelta]:
        """Time across all reps (reps * duration), or None without duration."""
        return self.duration * self.reps if self.duration is not None else None


@dataclass(frozen=True, slots=True)
class Movement:
    """An exercise with its sets and notes.

    Attributes:
        name: Exercise name (e.g., "kb-oh-press")
        sets: List of training sets
        note: Optional notes about the exercise
    """

    name: str
    sets: List[TrainingSet]
    note: Optional[str]

    @property
    def total_reps(self) -> int:
        """Total reps across all sets."""
        return sum(s.reps for s in self.sets)

    def total_volume(self) -> Optional[Quantity]:
        """Total volume across all sets."""
        volumes = [s.volume for s in self.sets if s.volume is not None]
        return sum(volumes) if volumes else None

    def total_distance(self) -> Optional[Quantity]:
        """Total distance across all sets, or None if no set has a distance.

        Each set contributes reps * distance. Compatible length units add.
        """
        distances = [s.total_distance for s in self.sets if s.distance is not None]
        return sum(distances) if distances else None

    def total_duration(self) -> Optional[timedelta]:
        """Total time across all sets, or None if no set has a duration.

        Each set contributes reps * duration.
        """
        durations = [s.total_duration for s in self.sets if s.duration is not None]
        return sum(durations, timedelta()) if durations else None

    @property
    def top_set_weight(self) -> Optional[Quantity]:
        """Heaviest weight used across all sets."""
        weights = [s.weight for s in self.sets if s.weight is not None]
        return max(weights) if weights else None

    def to_ox(self, compact_reps: bool = False) -> str:
        """Serialize to ox format string (e.g., 'squat: 185lbs 5x5').

        Weight, distance, and duration each collapse to a single token when
        uniform across sets and expand to a `/`-list when they vary.

        Args:
            compact_reps: If True, always use NxR format when reps are uniform.
                If False (default), only use NxR when weight is uniform;
                use R/R/R when weights vary per set.
        """
        parts = []
        if self.sets:
            weights = [s.weight for s in self.sets]
            reps = [s.reps for s in self.sets]
            distance_str = _format_measure(
                [s.distance for s in self.sets], _format_distance
            )
            duration_str = _format_measure(
                [s.duration for s in self.sets], format_iso_duration
            )

            uniform_weight = all(w is None for w in weights) or all(
                w is not None and w == weights[0] for w in weights
            )

            if all(w is None for w in weights):
                # "BW" marks a bodyweight load. A set measured by distance or
                # time carries no load to mark, so the token is omitted there.
                if not (distance_str or duration_str):
                    parts.append("BW")
            elif uniform_weight:
                parts.append(_format_weight(weights[0]))
            else:
                parts.append(
                    "/".join(
                        _format_weight(w) if w is not None else "BW" for w in weights
                    )
                )

            if distance_str:
                parts.append(distance_str)
            if duration_str:
                parts.append(duration_str)

            # A progressive list already states the set count, so a rep scheme
            # of all-1s is redundant: "run: PT30M" beats "run: PT30M 1x1".
            implied_sets = max(
                (p.count("/") + 1 for p in parts if p != "BW"), default=0
            )
            reps_implied = (
                all(r == 1 for r in reps)
                and (distance_str or duration_str)
                and implied_sets == len(reps)
            )

            use_compact = all(r == reps[0] for r in reps) and (
                compact_reps or uniform_weight
            )
            if reps_implied:
                pass
            elif use_compact:
                parts.append(f"{len(reps)}x{reps[0]}")
            else:
                parts.append("/".join(str(r) for r in reps))

        if self.note:
            parts.append(f'"{self.note}"')

        detail_str = " ".join(parts)
        return f"{self.name}: {detail_str}" if detail_str else f"{self.name}:"


@dataclass(frozen=True, slots=True)
class MovementDefinition:
    """A movement definition from an @movement block.

    Attributes:
        name: Movement name (e.g., "kb-oh-press")
        equipment: Equipment used (e.g., "kettlebell")
        tags: Movement tags (e.g., ("press", "upper"))
        note: Freeform description
        url: Reference URL
    """

    name: str
    equipment: Optional[str] = None
    tags: tuple[str, ...] = ()
    note: Optional[str] = None
    url: Optional[str] = None


@dataclass(frozen=True, slots=True)
class TrainingSession(Entry):
    """A training session containing one or more movements.

    Attributes:
        movements: Tuple of Movement objects
        name: Session name (e.g., "Upper Day"), None for ad hoc sessions
        notes: Freeform notes attached to the session
        format: The session's timing as written, e.g. '"emom PT2M"'. The vocabulary
            is in ox.formats; other values still load, and the formats plugin
            reports them
        date: Inherited from Entry
        completed: Inherited from Entry
        srpe_rating: Session RPE, 1-10 perceived exertion for the whole session
        srpe_duration: Wall-clock length of the session
        srpe_note: Freeform comment on the session's exertion
        file: Absolute path of the file the session was parsed from (an
            `@include`d file for an included session), or None for a session
            built in code. Not compared, so equality ignores where it came from
        line: 1-based line the session starts on in `file` (its `@session`
            line, or the single-line entry's line), or None. Not compared

    Raises:
        ValueError: If only one of ``srpe_rating`` and ``srpe_duration`` is given, or if
            ``srpe_note`` is given without them. These are the only combinations an
            ``srpe:`` line can express.
    """

    movements: tuple[Movement, ...]
    name: Optional[str] = None
    notes: tuple[Note, ...] = ()
    format: Optional[str] = None
    srpe_rating: Optional[int] = None
    srpe_duration: Optional[timedelta] = None
    srpe_note: Optional[str] = None
    file: Optional[Path] = field(default=None, compare=False)
    line: Optional[int] = field(default=None, compare=False)

    def __post_init__(self) -> None:
        if (self.srpe_rating is None) != (self.srpe_duration is None):
            raise ValueError("srpe_rating and srpe_duration must be given together")
        if self.srpe_note is not None and self.srpe_rating is None:
            raise ValueError("srpe_note requires srpe_rating and srpe_duration")

    @property
    def _is_single_line(self) -> bool:
        """Whether this session fits on one line.

        Only a lone completed movement with no session-level metadata does:
        anything else needs a block to carry what the line cannot say.
        """
        return (
            self.name is None
            and self.completed
            and self.format is None
            and self.srpe_rating is None
            and not self.notes
            and len(self.movements) == 1
        )

    def to_ox(self) -> str:
        """Serialize to ox format string."""
        date_str = self.date.strftime(DATE_FORMAT)
        if self._is_single_line:
            return f"{date_str} T {self.movements[0].to_ox()}"

        lines = ["@session", f"date: {date_str}"]
        if self.name is not None:
            lines.append(f"name: {self.name}")
        if not self.completed:
            # true is the default, so it is left implicit
            lines.append("completed: false")
        if self.format is not None:
            lines.append(f"format: {self.format}")
        if self.srpe_rating is not None:
            srpe = f"srpe: {self.srpe_rating} {format_iso_duration(self.srpe_duration)}"
            if self.srpe_note:
                srpe += f' "{self.srpe_note}"'
            lines.append(srpe)
        for n in self.notes:
            lines.append(f'note: "{n.text}"')
        for m in self.movements:
            lines.append(m.to_ox())
        lines.append("@end")
        return "\n".join(lines)


@dataclass(frozen=True, slots=True)
class MovementIndexEntry:
    """One movement name in the log, as `TrainingLog.movement_index` lists it.

    Attributes:
        name: Movement name
        last: Date of the latest completed session with the movement; set
            exactly when status is "trained"
        status: "trained" (in a completed session), "planned" (only in
            planned sessions) or "defined" (only in an @movement block)
    """

    name: str
    last: date | None
    status: Literal["trained", "planned", "defined"]


@dataclass(frozen=True, slots=True)
class PluginDirective:
    """An `@plugin` directive: a file to load, or a plugin name to configure.

    Attributes:
        target: The first string, without quotes: a `.py` path (relative to
            `file`) or a plugin name
        config: The raw text between the config's quotes, or None when the
            directive has no config
        file: Absolute path of the `.ox` file holding the directive
        line: 1-based line of the directive
    """

    target: str
    config: str | None
    file: Path
    line: int

    @property
    def loads_file(self) -> bool:
        """Whether the directive loads a plugin file (its target ends in .py)."""
        return self.target.endswith(".py")


@dataclass
class TrainingLog:
    """A collection of training sessions with query methods.

    Attributes:
        sessions: Tuple of TrainingSession objects
        issues: Tuple of parse issues (errors/warnings)
        files: Absolute path of every file read: the log first, then its
            includes in load order (missing and circular includes left out)
    """

    # TODO: Add attributes to docstring and improve description
    sessions: tuple[TrainingSession, ...]
    notes: tuple[Note, ...] = field(default_factory=tuple)
    issues: tuple[Issue, ...] = field(default_factory=tuple)
    queries: tuple[StoredQuery, ...] = field(default_factory=tuple)
    weigh_ins: tuple[WeighIn, ...] = field(default_factory=tuple)
    plugin_directives: tuple[PluginDirective, ...] = field(default_factory=tuple)
    movement_definitions: tuple[MovementDefinition, ...] = field(default_factory=tuple)
    plugin_configs: dict[str, object] = field(default_factory=dict)
    files: tuple[Path, ...] = ()

    def plugin_config(self, name: str) -> object | None:
        """The parsed config the log gives plugin `name`, or None if it gives none.

        Set when the log loads (`ox.load.load_log`): the first
        `@plugin "<name>" "<config>"`, or config on the line loading the
        plugin's file, wins.
        """
        return self.plugin_configs.get(name)

    @property
    def plugin_paths(self) -> tuple[str, ...]:
        """Targets of the `@plugin` directives that load a file, in load order."""
        return tuple(d.target for d in self.plugin_directives if d.loads_file)

    @property
    def completed_sessions(self) -> tuple[TrainingSession, ...]:
        """Return only sessions that were carried out.

        Returns:
            Tuple of completed TrainingSession objects
        """
        return tuple(s for s in self.sessions if s.completed)

    @property
    def planned_sessions(self) -> tuple[TrainingSession, ...]:
        """Return only sessions that were planned but not carried out.

        Returns:
            Tuple of planned TrainingSession objects
        """
        return tuple(s for s in self.sessions if not s.completed)

    def movements(self, name: Optional[str] = None) -> Iterator[tuple[date, Movement]]:
        """Iterate over movements, optionally filtered by name.

        Args:
            name: Exercise name to filter by (None returns all)

        Yields:
            Tuple of (date, Movement)
        """
        for session in self.sessions:
            for movement in session.movements:
                if name is None or movement.name == name:
                    yield session.date, movement

    def movement_history(self, name: str) -> list[tuple[date, Movement]]:
        """Get sorted history of a specific movement.

        Args:
            name: Exercise name

        Returns:
            List of (date, Movement) tuples sorted by date
        """
        return sorted(self.movements(name), key=lambda x: x[0])

    def most_recent_session(self, name: str) -> Movement:
        """Get most recent instance of a movement.

        Args:
            name: Exercise name

        Returns:
            Tuple of (date, Movement) for most recent session
        """
        return self.movement_history(name)[-1]

    def last_session(
        self, name: str, before: TrainingSession | None = None
    ) -> TrainingSession | None:
        """The last completed session named exactly `name`, or None.

        Last by date, then by load order.

        Args:
            name: Session name
            before: Look only at sessions that come before this one, which must
                be one of the log's sessions (found by identity, since equal
                sessions can appear twice). It may be a planned session.
        """
        limit = None
        if before is not None:
            position = next(i for i, s in enumerate(self.sessions) if s is before)
            limit = (before.date, position)
        found = [
            (s.date, i)
            for i, s in enumerate(self.sessions)
            if s.completed and s.name == name and (limit is None or (s.date, i) < limit)
        ]
        return self.sessions[max(found)[1]] if found else None

    def movement_index(self) -> list[MovementIndexEntry]:
        """Every movement name in the log, most recently trained first.

        A movement in any completed session is "trained", with `last` the date
        of the latest such session, even if it also appears in a planned
        session or an @movement block. Of the rest, one in a planned session is
        "planned", and one only in an @movement block is "defined".

        Returns:
            Trained entries by `last` descending, ties by name, then the rest
            by name
        """
        last_done: dict[str, date] = {}
        planned: set[str] = set()
        for session in self.sessions:
            for movement in session.movements:
                if session.completed:
                    prev = last_done.get(movement.name)
                    if prev is None or session.date > prev:
                        last_done[movement.name] = session.date
                else:
                    planned.add(movement.name)
        defined = {d.name for d in self.movement_definitions}

        trained = sorted(last_done.items(), key=lambda kv: kv[0])
        trained.sort(key=lambda kv: kv[1], reverse=True)
        rest = sorted((planned | defined) - last_done.keys())
        return [MovementIndexEntry(n, d, "trained") for n, d in trained] + [
            MovementIndexEntry(n, None, "planned" if n in planned else "defined")
            for n in rest
        ]
