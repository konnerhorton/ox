"""Tests for the in-memory SQLite database layer."""

import sqlite3

import pytest

from ox.load import parse_file
from ox.data import TrainingLog
from ox.db import create_db, _decompose_quantity
from ox.units import ureg


class TestSchema:
    """Verify the database schema is created correctly."""

    @pytest.mark.parametrize(
        "kind,name",
        [
            ("table", "sessions"),
            ("table", "movements"),
            ("table", "sets"),
            ("table", "weigh_ins"),
            ("table", "queries"),
            ("table", "movement_definitions"),
            ("table", "movement_tags"),
            ("view", "training"),
        ],
    )
    def test_schema_object_exists(self, simple_db, kind, name):
        rows = simple_db.execute(
            "SELECT name FROM sqlite_master WHERE type=? AND name=?", (kind, name)
        ).fetchall()
        assert len(rows) == 1

    def test_foreign_keys_enforced(self, simple_db):
        with pytest.raises(sqlite3.IntegrityError):
            simple_db.execute(
                "INSERT INTO movements (session_id, name) VALUES (9999, 'fake')"
            )


class TestDecomposeQuantity:
    """Verify _decompose_quantity splits Quantity objects correctly."""

    def test_kg(self):
        mag, unit = _decompose_quantity(24.0 * ureg.kilogram)
        assert mag == 24.0
        assert unit == "kilogram"

    def test_lbs(self):
        mag, unit = _decompose_quantity(135.0 * ureg.pounds)
        assert mag == 135.0
        assert unit == "pound"

    def test_bodyweight_none(self):
        mag, unit = _decompose_quantity(None)
        assert mag is None
        assert unit is None

    def test_metric_distance(self):
        mag, unit = _decompose_quantity(500.0 * ureg.meter)
        assert mag == 500.0
        assert unit == "meter"

    def test_imperial_distance(self):
        mag, unit = _decompose_quantity(3.0 * ureg.mile)
        assert mag == 3.0
        assert unit == "mile"


class TestDataLoading:
    """Verify data is loaded correctly from TrainingLog.

    The simple_log_content fixture has:
    - 1 single-line entry: 2025-01-10 T pullups: BW 5x10 (5 sets, no weight)
    - 1 completed session: 2025-01-11 Upper Day
        - bench-press: 135lbs 5x5 (5 sets)
        - kb-oh-press: 24kg 5/5/5 (3 sets)
    - 1 planned session: 2025-01-12 Lower Day (completed: false)
        - squat: 185lbs 3x5 (3 sets)
    """

    def test_session_count(self, simple_db):
        count = simple_db.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
        assert count == 3

    def test_movement_count(self, simple_db):
        count = simple_db.execute("SELECT COUNT(*) FROM movements").fetchone()[0]
        assert count == 4

    def test_set_count(self, simple_db):
        count = simple_db.execute("SELECT COUNT(*) FROM sets").fetchone()[0]
        assert count == 16

    def test_session_dates(self, simple_db):
        dates = [
            r[0]
            for r in simple_db.execute(
                "SELECT date FROM sessions ORDER BY date"
            ).fetchall()
        ]
        assert dates == ["2025-01-10", "2025-01-11", "2025-01-12"]

    def test_session_completed(self, simple_db):
        values = [
            r[0]
            for r in simple_db.execute(
                "SELECT completed FROM sessions ORDER BY date"
            ).fetchall()
        ]
        assert values == [1, 1, 0]

    def test_movement_names(self, simple_db):
        names = sorted(
            r[0] for r in simple_db.execute("SELECT name FROM movements").fetchall()
        )
        assert names == ["bench-press", "kb-oh-press", "pullups", "squat"]

    def test_singleline_entry_has_no_session_name(self, simple_db):
        """A single-line entry is ad hoc; the movement carries the only name."""
        row = simple_db.execute(
            "SELECT name FROM sessions WHERE date = '2025-01-10'"
        ).fetchone()
        assert row[0] is None

    def test_session_name_present(self, simple_db):
        row = simple_db.execute(
            "SELECT name FROM sessions WHERE date = '2025-01-11'"
        ).fetchone()
        assert row[0] == "Upper Day"


class TestWeightInDatabase:
    """Verify weight magnitude and unit are stored correctly."""

    def test_weighted_set_has_magnitude(self, simple_db):
        row = simple_db.execute(
            """SELECT weight_magnitude, weight_unit FROM training
               WHERE movement_name = 'bench-press' LIMIT 1"""
        ).fetchone()
        assert row[0] == 135.0
        assert row[1] == "pound"

    def test_kg_weight(self, simple_db):
        row = simple_db.execute(
            """SELECT weight_magnitude, weight_unit FROM training
               WHERE movement_name = 'kb-oh-press' LIMIT 1"""
        ).fetchone()
        assert row[0] == 24.0
        assert row[1] == "kilogram"

    def test_combined_weight_summed_in_db(self, tmp_path):
        """24kg+32kg should land as 56kg per set in the training view."""
        from ox.load import parse_file

        f = tmp_path / "combined.ox"
        f.write_text("2025-01-10 T db-press: 24kg+32kg 5x5\n")
        conn = create_db(parse_file(f))
        rows = conn.execute(
            "SELECT weight_magnitude, weight_unit FROM training "
            "WHERE movement_name = 'db-press'"
        ).fetchall()
        assert len(rows) == 5
        assert all(r == (56.0, "kilogram") for r in rows)
        conn.close()

    def test_bodyweight_is_null(self, simple_db):
        row = simple_db.execute(
            """SELECT weight_magnitude, weight_unit FROM training
               WHERE movement_name = 'pullups' LIMIT 1"""
        ).fetchone()
        assert row[0] is None
        assert row[1] is None


class TestTrainingView:
    """Test the convenience 'training' view."""

    def test_view_returns_all_sets(self, simple_db):
        count = simple_db.execute("SELECT COUNT(*) FROM training").fetchone()[0]
        assert count == 16

    def test_view_has_expected_columns(self, simple_db):
        cursor = simple_db.execute("SELECT * FROM training LIMIT 1")
        columns = [desc[0] for desc in cursor.description]
        assert columns == [
            "session_id",
            "date",
            "completed",
            "session_name",
            "session_format",
            "srpe_rating",
            "srpe_duration_seconds",
            "movement_id",
            "movement_name",
            "movement_note",
            "set_id",
            "reps",
            "weight_magnitude",
            "weight_unit",
            "duration_seconds",
            "distance_magnitude",
            "distance_unit",
        ]

    def test_filter_by_movement_name(self, simple_db):
        rows = simple_db.execute(
            "SELECT * FROM training WHERE movement_name = 'bench-press'"
        ).fetchall()
        assert len(rows) == 5

    def test_filter_by_date(self, simple_db):
        rows = simple_db.execute(
            "SELECT * FROM training WHERE date = '2025-01-11'"
        ).fetchall()
        # Upper Day: bench-press 5 sets + kb-oh-press 3 sets = 8
        assert len(rows) == 8


class TestEdgeCases:
    """Test edge cases in data loading."""

    def test_empty_log(self):
        log = TrainingLog(sessions=())
        conn = create_db(log)
        count = conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
        assert count == 0
        conn.close()

    def test_movement_with_note(self, example_db):
        """Notes from the .ox file are stored in the movements table."""
        rows = example_db.execute(
            "SELECT note FROM movements WHERE note IS NOT NULL LIMIT 1"
        ).fetchall()
        assert len(rows) >= 1
        assert isinstance(rows[0][0], str)


class TestSessionMetadataColumns:
    """Session-level name, format, and sRPE reach the database."""

    @pytest.fixture
    def sessions_db(self, tmp_path):
        f = tmp_path / "sessions.ox"
        f.write_text(
            "@session\n"
            "date: 2025-01-06\n"
            "name: Lower Strength\n"
            "format: 5/3/1 wave\n"
            'srpe: 5 PT45M "felt strong"\n'
            "squat: 155lb 4x5\n"
            "@end\n"
            "\n"
            "@session\n"
            "date: 2025-01-07\n"
            "completed: false\n"
            "bench-press: 135lb 5x5\n"
            "@end\n"
        )
        conn = create_db(parse_file(f))
        yield conn
        conn.close()

    def test_srpe_columns(self, sessions_db):
        row = sessions_db.execute(
            "SELECT srpe_rating, srpe_duration_seconds, srpe_note"
            " FROM sessions WHERE date = '2025-01-06'"
        ).fetchone()
        assert row == (5, 2700.0, "felt strong")

    def test_format_column(self, sessions_db):
        row = sessions_db.execute(
            "SELECT format FROM sessions WHERE date = '2025-01-06'"
        ).fetchone()
        assert row[0] == "5/3/1 wave"

    def test_null_when_absent(self, sessions_db):
        row = sessions_db.execute(
            "SELECT name, format, srpe_rating, srpe_duration_seconds, srpe_note"
            " FROM sessions WHERE date = '2025-01-07'"
        ).fetchone()
        assert row == (None, None, None, None, None)

    def test_name_is_nullable(self, sessions_db):
        """An ad hoc session has no name, and the schema allows that."""
        count = sessions_db.execute(
            "SELECT COUNT(*) FROM sessions WHERE name IS NULL"
        ).fetchone()[0]
        assert count == 1

    def test_view_exposes_srpe(self, sessions_db):
        row = sessions_db.execute(
            "SELECT DISTINCT srpe_rating, srpe_duration_seconds, session_format"
            " FROM training WHERE date = '2025-01-06'"
        ).fetchone()
        assert row == (5, 2700.0, "5/3/1 wave")


class TestDurationAndDistanceColumns:
    """Duration and distance land on sets and are exposed through the view."""

    @pytest.fixture
    def measures_db(self, tmp_path):
        f = tmp_path / "measures.ox"
        f.write_text(
            "2025-01-10 T run: 5km PT25M\n"
            "2025-01-11 T plank: PT30S/PT25S/PT20S\n"
            "2025-01-12 T sprints: 3mi 2x1\n"
            "2025-01-13 T bench-press: 135lb 5x5\n"
        )
        conn = create_db(parse_file(f))
        yield conn
        conn.close()

    def test_distance_and_duration_together(self, measures_db):
        row = measures_db.execute(
            "SELECT reps, duration_seconds, distance_magnitude, distance_unit"
            " FROM training WHERE movement_name = 'run'"
        ).fetchone()
        assert row == (1, 1500.0, 5.0, "kilometer")

    def test_progressive_duration_is_per_row(self, measures_db):
        rows = measures_db.execute(
            "SELECT duration_seconds FROM training WHERE movement_name = 'plank'"
            " ORDER BY set_id"
        ).fetchall()
        assert [r[0] for r in rows] == [30.0, 25.0, 20.0]

    def test_distance_unit_preserved(self, measures_db):
        """Imperial units are stored as written, not converted."""
        rows = measures_db.execute(
            "SELECT distance_magnitude, distance_unit, duration_seconds"
            " FROM training WHERE movement_name = 'sprints'"
        ).fetchall()
        assert rows == [(3.0, "mile", None), (3.0, "mile", None)]

    def test_null_when_absent(self, measures_db):
        rows = measures_db.execute(
            "SELECT DISTINCT duration_seconds, distance_magnitude, distance_unit"
            " FROM training WHERE movement_name = 'bench-press'"
        ).fetchall()
        assert rows == [(None, None, None)]

    def test_reps_still_required(self, measures_db):
        with pytest.raises(sqlite3.IntegrityError):
            measures_db.execute(
                "INSERT INTO sets (movement_id, duration_seconds) VALUES (1, 30.0)"
            )

    def test_example_log_has_timed_sets(self, example_db):
        """The example log's `run: PT30M` lines reach the database."""
        count = example_db.execute(
            "SELECT COUNT(*) FROM training WHERE duration_seconds IS NOT NULL"
        ).fetchone()[0]
        assert count > 0

    def test_example_log_has_measured_sets(self, example_db):
        """The example log exercises the distance columns too."""
        count = example_db.execute(
            "SELECT COUNT(*) FROM training WHERE distance_magnitude IS NOT NULL"
        ).fetchone()[0]
        assert count > 0

    def test_example_log_combines_distance_and_duration(self, example_db):
        """`run: 5km PT25M` puts both on one set."""
        count = example_db.execute(
            "SELECT COUNT(*) FROM training"
            " WHERE distance_magnitude IS NOT NULL AND duration_seconds IS NOT NULL"
        ).fetchone()[0]
        assert count > 0


class TestUserQueries:
    """Test realistic SQL queries a user would write."""

    def test_count_sessions_per_exercise(self, simple_db):
        rows = simple_db.execute(
            """SELECT movement_name, COUNT(DISTINCT session_id) as sessions
               FROM training
               GROUP BY movement_name
               ORDER BY sessions DESC"""
        ).fetchall()
        # Each movement appears in exactly one session
        assert all(r[1] == 1 for r in rows)
        assert len(rows) == 4

    def test_max_weight_per_exercise(self, simple_db):
        rows = simple_db.execute(
            """SELECT movement_name, MAX(weight_magnitude) as max_weight, weight_unit
               FROM training
               WHERE weight_magnitude IS NOT NULL
               GROUP BY movement_name"""
        ).fetchall()
        results = {r[0]: (r[1], r[2]) for r in rows}
        assert results["bench-press"] == (135.0, "pound")
        assert results["kb-oh-press"] == (24.0, "kilogram")
        assert results["squat"] == (185.0, "pound")

    def test_total_reps_per_exercise(self, simple_db):
        rows = simple_db.execute(
            """SELECT movement_name, SUM(reps) as total_reps
               FROM training
               GROUP BY movement_name
               ORDER BY total_reps DESC"""
        ).fetchall()
        results = {r[0]: r[1] for r in rows}
        assert results["pullups"] == 50  # 5x10
        assert results["bench-press"] == 25  # 5x5
        assert results["kb-oh-press"] == 15  # 5/5/5
        assert results["squat"] == 15  # 3x5

    def test_volume_query(self, simple_db):
        """Total volume = SUM(reps * weight_magnitude) per exercise."""
        rows = simple_db.execute(
            """SELECT movement_name, SUM(reps * weight_magnitude) as volume
               FROM training
               WHERE weight_magnitude IS NOT NULL
               GROUP BY movement_name"""
        ).fetchall()
        results = {r[0]: r[1] for r in rows}
        assert results["bench-press"] == 135.0 * 25  # 135 * 5reps * 5sets
        assert results["kb-oh-press"] == 24.0 * 15  # 24 * (5+5+5)


class TestWeighInsTable:
    """Verify the weigh_ins table is populated correctly."""

    @pytest.fixture
    def weigh_ins_db(self, log_with_weigh_ins_file):
        from ox.load import parse_file

        conn = create_db(parse_file(log_with_weigh_ins_file))
        yield conn
        conn.close()

    def test_row_count(self, weigh_ins_db):
        assert weigh_ins_db.execute("SELECT COUNT(*) FROM weigh_ins").fetchone()[0] == 3

    def test_nulls_when_absent(self, weigh_ins_db):
        row = weigh_ins_db.execute(
            "SELECT time_of_day, scale FROM weigh_ins WHERE date = '2025-01-10'"
        ).fetchone()
        assert row == (None, None)

    def test_values_stored_correctly(self, weigh_ins_db):
        row = weigh_ins_db.execute(
            "SELECT weight_magnitude, weight_unit, time_of_day, scale "
            "FROM weigh_ins WHERE date = '2025-01-12'"
        ).fetchone()
        assert row == (84.0, "kilogram", "07:00", "gym scale")


class TestMovementDefinitionsTable:
    """Verify movement_definitions and movement_tags are populated."""

    def _db_from_src(self, tmp_path, src):
        from ox.load import parse_file

        p = tmp_path / "log.ox"
        p.write_text(src)
        return create_db(parse_file(p))

    def test_definition_row_inserted(self, tmp_path):
        conn = self._db_from_src(
            tmp_path,
            "@movement kb-oh-press\n"
            "equipment: kettlebell\n"
            "tag: press\n"
            "url: https://example.com\n"
            "note: tight elbow\n"
            "@end\n",
        )
        row = conn.execute(
            "SELECT name, equipment, note, url FROM movement_definitions"
        ).fetchone()
        assert row == (
            "kb-oh-press",
            "kettlebell",
            "tight elbow",
            "https://example.com",
        )
        conn.close()

    def test_tags_split_into_rows(self, tmp_path):
        conn = self._db_from_src(
            tmp_path,
            "@movement squat\nequipment: barbell\ntags: squat, lower\n@end\n",
        )
        tags = [
            r[0]
            for r in conn.execute(
                "SELECT tag FROM movement_tags mt "
                "JOIN movement_definitions md ON md.id = mt.movement_definition_id "
                "WHERE md.name = 'squat' ORDER BY tag"
            ).fetchall()
        ]
        assert tags == ["lower", "squat"]
        conn.close()


class TestQueriesTable:
    """Verify the queries table is populated from StoredQuery objects."""

    def test_stored_query_inserted(self, log_with_query_file):
        from ox.load import parse_file

        conn = create_db(parse_file(log_with_query_file))
        rows = conn.execute("SELECT name, sql FROM queries").fetchall()
        assert len(rows) == 1
        assert rows[0][0] == "max-pullups"
        assert "pullups" in rows[0][1]
        conn.close()
