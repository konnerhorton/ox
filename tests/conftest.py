"""Shared test fixtures and configuration."""

from pathlib import Path

import pytest

from ox.load import parse_file
from ox.db import create_db


@pytest.fixture(autouse=True)
def no_user_config(tmp_path_factory, monkeypatch):
    """Keep every test off the developer's own config file and default log."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path_factory.mktemp("xdg")))


@pytest.fixture
def simple_log_content():
    """Simple training log for testing.

    Design choices:
    - Uses single-line entry (simplest case)
    - Uses multi-line session (common case)
    - Tests both completed (*) and planned (!) entries
    - Includes weights in kg and lbs
    - Uses different rep schemes (5x5 and 5/5/5)
    """
    return """# Test training log
2025-01-10 T pullups: BW 5x10

@session
date: 2025-01-11
name: Upper Day
bench-press: 135lb 5x5
kb-oh-press: 24kg 5/5/5
@end

@session
date: 2025-01-12
name: Lower Day
completed: false
squat: 185lb 3x5
@end
"""


@pytest.fixture
def simple_log_file(simple_log_content, tmp_path):
    """Create a temporary file with simple training log content.

    Using tmp_path fixture ensures cleanup after test.
    """
    file_path = tmp_path / "test_log.ox"
    file_path.write_text(simple_log_content)
    return file_path


@pytest.fixture
def weight_edge_cases():
    """Edge cases for weight parsing.

    These are the formats mentioned in the docs that we need to support:
    - Single weight: "24kg"
    - Combined weights: "24kg+32kg" (two kettlebells)
    - Progressive weights: "160/185/210lbs" (different weights per set)
    """
    return {
        "single_kg": "24kg",
        "single_lb": "135lb",
        "combined": "24kg+32kg",
        "progressive_explicit": "24kg/32kg/48kg",
        "progressive_implied": "160/185/210lb",  # This is the known bug
    }


@pytest.fixture
def log_with_query_content():
    """Training log content containing a query_entry."""
    return (
        "2025-01-10 T pullups: BW 5x10\n"
        '2025-01-15 query "max-pullups" "SELECT MAX(reps) FROM training WHERE movement_name=\'pullups\'"\n'
    )


@pytest.fixture
def log_with_query_file(log_with_query_content, tmp_path):
    """Temporary file containing a training log with a stored query."""
    file_path = tmp_path / "query_log.ox"
    file_path.write_text(log_with_query_content)
    return file_path


@pytest.fixture
def log_with_weigh_ins_content():
    """Training log content containing weigh_in entries."""
    return (
        "2025-01-10 W 185lb\n"
        "2025-01-11 W 185.5lb T06:30\n"
        '2025-01-12 W 84kg T07:00 "gym scale"\n'
    )


@pytest.fixture
def log_with_weigh_ins_file(log_with_weigh_ins_content, tmp_path):
    """Temporary file containing a training log with weigh-in entries."""
    f = tmp_path / "weigh_ins.ox"
    f.write_text(log_with_weigh_ins_content)
    return f


@pytest.fixture
def weigh_in_multi_scale_content():
    """Weigh-in log with two scales and enough points for rolling avg and stats."""
    return (
        "2025-01-01 W 185.0lb\n"
        "2025-01-02 W 184.5lb\n"
        '2025-01-03 W 184.8lb "home scale"\n'
        '2025-01-04 W 185.2lb "home scale"\n'
        "2025-01-05 W 184.0lb\n"
        '2025-01-06 W 184.6lb "home scale"\n'
        "2025-01-08 W 183.5lb\n"
        '2025-01-09 W 183.9lb "home scale"\n'
    )


@pytest.fixture
def weigh_in_multi_scale_db(weigh_in_multi_scale_content, tmp_path):
    """In-memory SQLite DB loaded from multi-scale weigh-in log."""
    from ox.load import parse_file
    from ox.db import create_db

    f = tmp_path / "multi_scale.ox"
    f.write_text(weigh_in_multi_scale_content)
    log = parse_file(f)
    conn = create_db(log)
    yield conn
    conn.close()


@pytest.fixture
def simple_db(simple_log_file):
    """In-memory SQLite database loaded from the simple test log."""
    log = parse_file(simple_log_file)
    conn = create_db(log)
    yield conn
    conn.close()


@pytest.fixture
def example_db():
    """In-memory SQLite database loaded from the example training log."""
    log = parse_file(Path(__file__).parent.parent / "examples" / "example.ox")
    conn = create_db(log)
    yield conn
    conn.close()
