"""Tests for the sRPE (Session Rate of Perceived Exertion) plugin."""

from datetime import date, timedelta

import pytest

from ox.builtins.srpe import (
    _acwr_report,
    _acwr_zone,
    _daily_au,
    _extract_srpe_data,
    _strain_risk,
    srpe_report,
)
from ox.load import parse_file
from ox.db import create_db
from ox.plugins import PlotResult, PluginContext, TableResult


# --- Fixtures ---


@pytest.fixture
def srpe_session_log_content():
    """Log with an `srpe:` line in each session block."""
    return (
        "@session\n"
        "date: 2025-03-10\n"
        "name: Upper EMOM\n"
        "srpe: 4 PT30M\n"
        "bench-press: 135lb 5x5\n"
        "@end\n"
        "\n"
        "@session\n"
        "date: 2025-03-12\n"
        "name: Lower EMOM\n"
        "srpe: 7 PT45M\n"
        "squat: 185lb 3x5\n"
        "@end\n"
        "\n"
        "@session\n"
        "date: 2025-03-17\n"
        "name: Upper EMOM\n"
        "srpe: 5 PT30M\n"
        "bench-press: 145lb 5x5\n"
        "@end\n"
    )


@pytest.fixture
def srpe_ad_hoc_log_content():
    """Log with sRPE on unnamed sessions."""
    return (
        "@session\n"
        "date: 2025-03-10\n"
        'run: PT50M "easy"\n'
        "srpe: 4 PT50M\n"
        "@end\n"
        "\n"
        "@session\n"
        "date: 2025-03-14\n"
        "run: PT30M\n"
        "srpe: 6 PT30M\n"
        "@end\n"
    )


@pytest.fixture
def srpe_mixed_log_content():
    """Log mixing named sessions, ad hoc sessions, and entries with no sRPE."""
    return (
        "@session\n"
        "date: 2025-03-10\n"
        "name: Upper EMOM\n"
        "srpe: 5 PT30M\n"
        "bench-press: 135lb 5x5\n"
        "@end\n"
        "\n"
        "@session\n"
        "date: 2025-03-11\n"
        "run: PT40M\n"
        "srpe: 3 PT40M\n"
        "@end\n"
        "\n"
        "2025-03-13 T pullups: BW 5x10\n"
        "\n"
        "@session\n"
        "date: 2025-03-17\n"
        "name: Upper EMOM\n"
        "srpe: 6 PT30M\n"
        "bench-press: 145lb 5x5\n"
        "@end\n"
    )


def _make_ctx(content, tmp_path):
    f = tmp_path / "test.ox"
    f.write_text(content)
    log = parse_file(f)
    db = create_db(log)
    return PluginContext(db=db, log=log)


# --- Data extraction ---


def test_extract_srpe_from_session(srpe_session_log_content, tmp_path):
    ctx = _make_ctx(srpe_session_log_content, tmp_path)
    data = _extract_srpe_data(ctx)
    assert len(data) == 3
    # First entry: rating=4, duration=30min, AU=120
    assert data[0] == ("2025-03-10", 4.0, 30.0, 120.0)
    # Second entry: rating=7, duration=45min, AU=315
    assert data[1] == ("2025-03-12", 7.0, 45.0, 315.0)
    # Third entry: comma separator, rating=5, duration=30min, AU=150
    assert data[2] == ("2025-03-17", 5.0, 30.0, 150.0)


def test_extract_srpe_from_ad_hoc_session(srpe_ad_hoc_log_content, tmp_path):
    ctx = _make_ctx(srpe_ad_hoc_log_content, tmp_path)
    data = _extract_srpe_data(ctx)
    assert len(data) == 2
    assert data[0] == ("2025-03-10", 4.0, 50.0, 200.0)
    assert data[1] == ("2025-03-14", 6.0, 30.0, 180.0)


def test_extract_srpe_mixed(srpe_mixed_log_content, tmp_path):
    """Sessions without an sRPE line contribute nothing."""
    ctx = _make_ctx(srpe_mixed_log_content, tmp_path)
    data = _extract_srpe_data(ctx)
    assert len(data) == 3
    dates = [d[0] for d in data]
    assert dates == ["2025-03-10", "2025-03-11", "2025-03-17"]


def test_extract_srpe_reads_the_sessions_table(srpe_session_log_content, tmp_path):
    """The data comes from session columns, not from a movement named srpe."""
    ctx = _make_ctx(srpe_session_log_content, tmp_path)
    movements = ctx.db.execute(
        "SELECT COUNT(*) FROM movements WHERE LOWER(name) = 'srpe'"
    ).fetchone()[0]
    assert movements == 0
    assert len(_extract_srpe_data(ctx)) == 3


def test_sub_minute_duration(tmp_path):
    """Durations are stored in seconds and converted on read."""
    ctx = _make_ctx(
        "@session\ndate: 2025-03-10\nsrpe: 4 PT90S\nsquat: 135lb 3x5\n@end\n",
        tmp_path,
    )
    assert _extract_srpe_data(ctx) == [("2025-03-10", 4.0, 1.5, 6.0)]


# --- Plugin output: table ---


def test_srpe_table_weekly(srpe_session_log_content, tmp_path):
    ctx = _make_ctx(srpe_session_log_content, tmp_path)
    result = srpe_report(ctx, bin="weekly", output="table")
    assert isinstance(result, TableResult)
    assert result.columns == ["period", "sessions", "total_AU", "avg_AU", "max_AU"]
    assert len(result.rows) >= 1
    # All three sessions should appear
    total_sessions = sum(r[1] for r in result.rows)
    assert total_sessions == 3


def test_srpe_table_monthly(srpe_session_log_content, tmp_path):
    ctx = _make_ctx(srpe_session_log_content, tmp_path)
    result = srpe_report(ctx, bin="monthly", output="table")
    assert isinstance(result, TableResult)
    # All in March 2025
    assert len(result.rows) == 1
    assert result.rows[0][0] == "2025-03"
    assert result.rows[0][1] == 3  # 3 sessions


def test_srpe_table_empty(tmp_path):
    ctx = _make_ctx("2025-01-10 * pullups: BW 5x10\n", tmp_path)
    result = srpe_report(ctx, output="table")
    assert isinstance(result, TableResult)
    assert result.rows == []


def test_srpe_table_au_values(srpe_session_log_content, tmp_path):
    ctx = _make_ctx(srpe_session_log_content, tmp_path)
    result = srpe_report(ctx, bin="monthly", output="table")
    # Monthly: 120 + 315 + 150 = 585 total AU
    row = result.rows[0]
    assert row[2] == 585.0  # total_AU


# --- Plugin output: plot ---


def test_srpe_plot(srpe_mixed_log_content, tmp_path):
    ctx = _make_ctx(srpe_mixed_log_content, tmp_path)
    result = srpe_report(ctx, bin="weekly", output="plot")
    assert isinstance(result, PlotResult)
    assert len(result.lines) > 0


def test_srpe_plot_empty(tmp_path):
    ctx = _make_ctx("2025-01-10 * pullups: BW 5x10\n", tmp_path)
    result = srpe_report(ctx, output="plot")
    assert isinstance(result, PlotResult)
    assert result.lines == ["No sRPE data found."]


def test_srpe_invalid_output(srpe_session_log_content, tmp_path):
    ctx = _make_ctx(srpe_session_log_content, tmp_path)
    with pytest.raises(ValueError, match="output must be one of"):
        srpe_report(ctx, output="stats")


# --- ACWR zone classification ---


@pytest.mark.parametrize(
    "acwr, expected",
    [
        (None, "N/A"),
        (0.5, "undertraining"),
        (0.8, "sweet spot"),
        (1.0, "sweet spot"),
        (1.3, "sweet spot"),
        (1.4, "caution"),
        (1.5, "caution"),
        (1.6, "danger"),
        (2.0, "danger"),
    ],
)
def test_acwr_zone(acwr, expected):
    assert _acwr_zone(acwr) == expected


# --- Strain risk classification ---


@pytest.mark.parametrize(
    "monotony, strain, expected",
    [
        (None, None, "N/A"),
        (1.5, 2000, "low"),
        (2.5, 3000, "moderate"),  # monotony > 2.0
        (1.5, 5000, "moderate"),  # strain > 4000
        (2.5, 7000, "HIGH"),  # both thresholds exceeded
    ],
)
def test_strain_risk(monotony, strain, expected):
    assert _strain_risk(monotony, strain) == expected


# --- Multi-week fixture for ACWR / monotony / strain ---


@pytest.fixture
def srpe_multiweek_content():
    """6 weeks of sRPE data for ACWR/monotony/strain testing."""
    lines = []
    # Week 1: Mon/Wed/Fri pattern
    for dt, rpe, dur in [
        ("2025-02-03", 5, "PT40M"),  # Mon
        ("2025-02-05", 6, "PT45M"),  # Wed
        ("2025-02-07", 4, "PT30M"),  # Fri
    ]:
        lines.append(
            f"@session\ndate: {dt}\nname: Training\nsrpe: {rpe} {dur}\nsquat: 135lb 3x5\n@end\n"
        )
    # Week 2
    for dt, rpe, dur in [
        ("2025-02-10", 6, "PT45M"),
        ("2025-02-12", 7, "PT50M"),
        ("2025-02-14", 5, "PT35M"),
    ]:
        lines.append(
            f"@session\ndate: {dt}\nname: Training\nsrpe: {rpe} {dur}\nsquat: 145lb 3x5\n@end\n"
        )
    # Week 3
    for dt, rpe, dur in [
        ("2025-02-17", 7, "PT50M"),
        ("2025-02-19", 7, "PT55M"),
        ("2025-02-21", 6, "PT40M"),
    ]:
        lines.append(
            f"@session\ndate: {dt}\nname: Training\nsrpe: {rpe} {dur}\nsquat: 155lb 3x5\n@end\n"
        )
    # Week 4
    for dt, rpe, dur in [
        ("2025-02-24", 7, "PT50M"),
        ("2025-02-26", 8, "PT55M"),
        ("2025-02-28", 6, "PT40M"),
    ]:
        lines.append(
            f"@session\ndate: {dt}\nname: Training\nsrpe: {rpe} {dur}\nsquat: 165lb 3x5\n@end\n"
        )
    # Week 5: higher intensity spike
    for dt, rpe, dur in [
        ("2025-03-03", 8, "PT60M"),
        ("2025-03-05", 9, "PT55M"),
        ("2025-03-07", 7, "PT45M"),
    ]:
        lines.append(
            f"@session\ndate: {dt}\nname: Training\nsrpe: {rpe} {dur}\nsquat: 175lb 3x5\n@end\n"
        )
    # Week 6: deload
    for dt, rpe, dur in [
        ("2025-03-10", 3, "PT30M"),
        ("2025-03-12", 4, "PT30M"),
    ]:
        lines.append(
            f"@session\ndate: {dt}\nname: Training\nsrpe: {rpe} {dur}\nsquat: 95lb 3x5\n@end\n"
        )
    return "\n".join(lines)


# --- ACWR report ---


def test_acwr_report(srpe_multiweek_content, tmp_path):
    ctx = _make_ctx(srpe_multiweek_content, tmp_path)
    result = srpe_report(ctx, output="acwr")
    assert isinstance(result, TableResult)
    assert result.columns == ["date", "acute_AU", "chronic_AU", "ACWR", "zone"]
    # Should have a row for each training day
    assert len(result.rows) > 0
    # All rows should have 5 elements
    for row in result.rows:
        assert len(row) == 5


def test_acwr_zones_appear(srpe_multiweek_content, tmp_path):
    ctx = _make_ctx(srpe_multiweek_content, tmp_path)
    result = srpe_report(ctx, output="acwr")
    zones = {row[4] for row in result.rows}
    # At least some zones should be classified
    assert zones.issubset({"undertraining", "sweet spot", "caution", "danger", "N/A"})


def test_acwr_empty(tmp_path):
    ctx = _make_ctx("2025-01-10 * pullups: BW 5x10\n", tmp_path)
    result = srpe_report(ctx, output="acwr")
    assert isinstance(result, TableResult)
    assert result.rows == []


# --- Monotony report ---


def test_monotony_report(srpe_multiweek_content, tmp_path):
    ctx = _make_ctx(srpe_multiweek_content, tmp_path)
    result = srpe_report(ctx, output="monotony")
    assert isinstance(result, TableResult)
    assert result.columns == [
        "week",
        "weekly_AU",
        "mean_daily_AU",
        "sd_daily_AU",
        "monotony",
    ]
    assert len(result.rows) > 0


def test_monotony_values(srpe_multiweek_content, tmp_path):
    ctx = _make_ctx(srpe_multiweek_content, tmp_path)
    result = srpe_report(ctx, output="monotony")
    for row in result.rows:
        week, weekly_au, mean_daily, sd_daily, monotony = row
        assert weekly_au > 0
        assert mean_daily > 0
        # Monotony can be None if sd == 0 (e.g., only one day)
        if monotony is not None:
            assert monotony > 0


def test_monotony_empty(tmp_path):
    ctx = _make_ctx("2025-01-10 * pullups: BW 5x10\n", tmp_path)
    result = srpe_report(ctx, output="monotony")
    assert isinstance(result, TableResult)
    assert result.rows == []


# --- Strain report ---


def test_strain_report(srpe_multiweek_content, tmp_path):
    ctx = _make_ctx(srpe_multiweek_content, tmp_path)
    result = srpe_report(ctx, output="strain")
    assert isinstance(result, TableResult)
    assert result.columns == ["week", "weekly_AU", "monotony", "strain", "risk"]
    assert len(result.rows) > 0


def test_strain_risk_levels(srpe_multiweek_content, tmp_path):
    ctx = _make_ctx(srpe_multiweek_content, tmp_path)
    result = srpe_report(ctx, output="strain")
    risks = {row[4] for row in result.rows}
    assert risks.issubset({"low", "moderate", "HIGH", "N/A"})


def test_strain_empty(tmp_path):
    ctx = _make_ctx("2025-01-10 * pullups: BW 5x10\n", tmp_path)
    result = srpe_report(ctx, output="strain")
    assert isinstance(result, TableResult)
    assert result.rows == []


# --- Unit tests for helper functions ---


def test_daily_au_aggregation():
    data = [
        ("2025-03-10", 5.0, 30.0, 150.0),
        ("2025-03-10", 3.0, 20.0, 60.0),  # same day
        ("2025-03-11", 6.0, 40.0, 240.0),
    ]
    result = _daily_au(data)
    assert result[date(2025, 3, 10)] == 210.0  # 150 + 60
    assert result[date(2025, 3, 11)] == 240.0


def test_acwr_report_direct():
    """Test _acwr_report with known data."""
    # 4 weeks of consistent training then a spike
    data = []
    # Weeks 1-4: ~300 AU per week (Mon/Wed/Fri, 100 AU each)
    for week_offset in range(4):
        base = date(2025, 1, 6) + timedelta(weeks=week_offset)
        for day_offset in [0, 2, 4]:  # Mon, Wed, Fri
            d = base + timedelta(days=day_offset)
            data.append((d.isoformat(), 5.0, 20.0, 100.0))

    # Week 5: spike to 600 AU
    base = date(2025, 2, 3)
    for day_offset in [0, 2, 4]:
        d = base + timedelta(days=day_offset)
        data.append((d.isoformat(), 10.0, 20.0, 200.0))

    result = _acwr_report(data)
    # Last row should show the spike week
    last_row = result.rows[-1]
    acwr = last_row[3]
    # Acute should be higher than chronic due to spike
    assert acwr > 1.0


# --- Planned sessions ---


def _session(day, srpe, completed=True):
    flag = "" if completed else "completed: false\n"
    return f"@session\ndate: {day}\n{flag}srpe: {srpe}\nsquat: 135lb 3x5\n@end\n"


LOAD_LOG_SESSIONS = [
    ("2025-02-03", "5 PT40M"),  # Mon, 200
    ("2025-02-05", "5 PT60M"),  # Wed, 300
    ("2025-02-07", "5 PT20M"),  # Fri, 100
    ("2025-02-10", "5 PT60M"),  # Mon, 300
    ("2025-02-13", "10 PT60M"),  # Thu, 600
    ("2025-02-20", "4 PT75M"),  # Thu, 300
    ("2025-02-24", "5 PT60M"),  # Mon, 300
    ("2025-02-25", "4 PT50M"),  # Tue, 200
    ("2025-02-26", "6 PT50M"),  # Wed, 300
]


@pytest.fixture
def load_log(tmp_path):
    """Spec golden values: weeks from Sun 02-02 of 600, 900, 300 AU, then a current
    week of 300 + 200 + 300, plus a planned session on 02-27 (5 × PT60M = 300)."""
    content = "\n".join(_session(d, s) for d, s in LOAD_LOG_SESSIONS)
    content += "\n" + _session("2025-02-27", "5 PT60M", completed=False)
    return _make_ctx(content, tmp_path)


TABLE_OUTPUTS = ["table", "acwr", "monotony", "strain"]
ONE_PLANNED = ("1 planned session has an srpe: line and isn't counted: 2025-02-27",)


def test_planned_not_counted(load_log):
    """AC 10, G10: February is 9 sessions, 2600 AU, without the planned 300."""
    rows = srpe_report(load_log, bin="monthly").rows
    assert rows == [("2025-02", 9, 2600.0, 288.9, 600.0)]
    assert all(r[0] != "2025-02-27" for r in srpe_report(load_log, output="acwr").rows)
    for output in ("monotony", "strain"):
        weeks = srpe_report(load_log, output=output).rows
        assert sum(r[1] for r in weeks) == 2600.0


@pytest.mark.parametrize("output", TABLE_OUTPUTS)
def test_planned_warning(load_log, output):
    """AC 10: every table output warns, the empty one too."""
    assert srpe_report(load_log, output=output).warnings == ONE_PLANNED
    empty = srpe_report(load_log, output=output, until="2025-02-01")
    assert empty.rows == []
    assert empty.warnings == ONE_PLANNED


def test_planned_warning_plural(tmp_path):
    days = ["2025-03-04", "2025-03-01", "2025-03-03", "2025-03-02"]
    content = _session("2025-02-28", "5 PT30M") + "\n"
    content += "\n".join(_session(d, "5 PT30M", completed=False) for d in days)
    ctx = _make_ctx(content, tmp_path)
    assert srpe_report(ctx).warnings == (
        "4 planned sessions have an srpe: line and aren't counted: "
        "2025-03-01, 2025-03-02, 2025-03-03, …",
    )
    assert srpe_report(ctx).rows[0][1] == 1


def test_planned_warning_not_on_plot(load_log):
    assert isinstance(srpe_report(load_log, output="plot"), PlotResult)


def test_no_planned_no_warning(srpe_session_log_content, tmp_path):
    ctx = _make_ctx(srpe_session_log_content, tmp_path)
    assert srpe_report(ctx).warnings == ()


# --- Sunday weeks ---


def test_weekly_starts_sunday(srpe_session_log_content, tmp_path):
    """AC 9, G9: weeks run Sunday to Saturday; a Sunday starts its own week."""
    ctx = _make_ctx(srpe_session_log_content, tmp_path)
    assert srpe_report(ctx, bin="weekly").rows == [
        ("2025-03-09", 2, 435.0, 217.5, 315.0),
        ("2025-03-16", 1, 150.0, 150.0, 150.0),
    ]
    sunday = _make_ctx(_session("2025-03-16", "5 PT30M"), tmp_path)
    assert srpe_report(sunday, bin="weekly").rows[0][0] == "2025-03-16"


def test_weekly_num_sunday(tmp_path):
    """AC 9, G9: Sat 03-15 is in 2025-W10, Sun 03-16 in 2025-W11."""
    content = (
        _session("2025-03-15", "5 PT30M") + "\n" + _session("2025-03-16", "5 PT30M")
    )
    ctx = _make_ctx(content, tmp_path)
    assert [r[0] for r in srpe_report(ctx, bin="weekly-num").rows] == [
        "2025-W10",
        "2025-W11",
    ]


@pytest.mark.parametrize("output", ["monotony", "strain"])
def test_monotony_strain_sunday_weeks(srpe_session_log_content, tmp_path, output):
    """AC 9, G9."""
    ctx = _make_ctx(srpe_session_log_content, tmp_path)
    rows = srpe_report(ctx, output=output).rows
    assert [(r[0], r[1]) for r in rows] == [
        ("2025-03-09", 435.0),
        ("2025-03-16", 150.0),
    ]


# --- Load output (spec golden values G1-G8) ---


def _load(ctx, today, since=None, until=None):
    return srpe_report(ctx, output="load", since=since, until=until, today=today)


G1_ROWS = [
    ("last 7 days", 800, "from 2025-02-19"),
    ("this week so far", 500, "Sun–Tue, day 3 of 7"),
    ("this week, projected", 1800, "28% by Tue, usually"),
    ("8-week average", 600, "3 weeks, 300–900"),
    ("median week", 600, "3 weeks, 300–900"),
]


def test_load_g1(load_log):
    """AC 1, G1."""
    result = _load(load_log, date(2025, 2, 25), since="2025-02-02")
    assert isinstance(result, TableResult)
    assert result.columns == ["measure", "AU", "note"]
    assert result.rows == G1_ROWS
    assert result.warnings == ONE_PLANNED


def test_load_default_start(load_log):
    """AC 2, G2: with no --since, the full weeks start on the first Sunday on or
    after the first session (Mon 02-03), so the week of 02-02 isn't full."""
    assert _load(load_log, date(2025, 2, 25)).rows == [
        ("last 7 days", 800, "from 2025-02-19"),
        ("this week so far", 500, "Sun–Tue, day 3 of 7"),
        ("this week, projected", 2000, "25% by Tue, usually"),
        ("8-week average", 600, "2 weeks, 300–900"),
        ("median week", 600, "2 weeks, 300–900"),
    ]


def test_load_threshold(load_log):
    """AC 3: shown at exactly 25% (G2), blank under it (G4)."""
    assert _load(load_log, date(2025, 2, 25)).rows[2][1] == 2000
    assert _load(load_log, date(2025, 2, 23), since="2025-02-02").rows == [
        ("last 7 days", 300, "from 2025-02-17"),
        ("this week so far", 0, "Sun, day 1 of 7"),
        ("this week, projected", None, "too early: 0% by Sun"),
        ("8-week average", 600, "3 weeks, 300–900"),
        ("median week", 600, "3 weeks, 300–900"),
    ]


def test_load_as_of(load_log):
    """AC 4: the as-of date is --until or today; later sessions don't count."""
    later = date(2025, 3, 20)
    assert (
        _load(load_log, later, since="2025-02-02", until="2025-02-25").rows == G1_ROWS
    )
    assert _load(load_log, date(2025, 2, 24), since="2025-02-02").rows[:3] == [
        ("last 7 days", 600, "from 2025-02-18"),
        ("this week so far", 300, "Sun–Mon, day 2 of 7"),
        ("this week, projected", 1080, "28% by Mon, usually"),
    ]


def test_load_since(load_log):
    """AC 5, G5: --since limits only the full weeks."""
    note = "none since 2025-02-17"
    assert _load(load_log, date(2025, 2, 25), since="2025-02-17").rows == [
        ("last 7 days", 800, "from 2025-02-19"),
        ("this week so far", 500, "Sun–Tue, day 3 of 7"),
        ("this week, projected", None, note),
        ("8-week average", None, note),
        ("median week", None, note),
    ]


def test_load_saturday(load_log):
    """AC 6, G6: on day 7 the projection is the week so far."""
    rows = _load(load_log, date(2025, 3, 1), since="2025-02-02").rows
    assert rows[1:3] == [
        ("this week so far", 800, "Sun–Sat, day 7 of 7"),
        ("this week, projected", 800, "100% by Sat, usually"),
    ]


def test_load_empty(load_log):
    """AC 7, G7: nothing on or before the as-of date."""
    result = _load(load_log, date(2025, 2, 1))
    assert result.columns == ["measure", "AU", "note"]
    assert result.rows == []
    assert result.warnings == ONE_PLANNED


@pytest.fixture
def ten_weeks(tmp_path):
    """One session each Wednesday 2025-01-08 to 2025-03-12, rating 1..10, PT100M:
    weeks from Sun 2025-01-05 of 100, 200, ..., 1000 AU."""
    days = [date(2025, 1, 8) + timedelta(weeks=i) for i in range(10)]
    content = "\n".join(
        _session(d.isoformat(), f"{i + 1} PT100M") for i, d in enumerate(days)
    )
    return _make_ctx(content, tmp_path)


def test_load_eight_weeks(ten_weeks):
    """AC 8, G8: the average uses the last 8 full weeks, the median all 10."""
    assert _load(ten_weeks, date(2025, 3, 19), since="2025-01-05").rows == [
        ("last 7 days", 0, "from 2025-03-13"),
        ("this week so far", 0, "Sun–Wed, day 4 of 7"),
        ("this week, projected", 0, "100% by Wed, usually"),
        ("8-week average", 650, "range 300–1000"),
        ("median week", 550, "10 weeks, 100–1000"),
    ]


def test_load_full_weeks_without_au(load_log):
    """Spec decision 3: no projection when the full weeks hold no AU."""
    rows = _load(load_log, date(2025, 2, 4), since="2025-01-05").rows
    assert rows[2:] == [
        ("this week, projected", None, "nothing to compare"),
        ("8-week average", 0, "4 weeks, 0–0"),
        ("median week", 0, "4 weeks, 0–0"),
    ]


def test_load_one_full_week_and_bin_ignored(load_log):
    rows = _load(load_log, date(2025, 2, 11), since="2025-02-02").rows
    assert rows[3:] == [
        ("8-week average", 600, "1 week, 600–600"),
        ("median week", 600, "1 week, 600–600"),
    ]
    monthly = srpe_report(
        load_log,
        bin="monthly",
        output="load",
        since="2025-02-02",
        today=date(2025, 2, 11),
    )
    assert monthly.rows == rows


# docs/work/tui-panels.md AC 7
def test_load_brief(load_log):
    # G1: 300 + 300 + 200 in the 7 days to 02-25; weeks of 600, 900 and 300
    result = _load(load_log, date(2025, 2, 25), since="2025-02-02")
    assert result.brief == ("800 last 7 days", "600 8-week average")


def test_load_brief_without_a_full_week(load_log):
    result = _load(load_log, date(2025, 2, 25), since="2025-02-17")
    assert result.brief == ("800 last 7 days",)


def test_no_brief_without_data(load_log):
    assert _load(load_log, date(2025, 2, 1)).brief == ()
    assert srpe_report(load_log).brief == ()
