"""Loading a log with `ox.load`. "AC n" is one of docs/work/log-loading.md."""

import subprocess
import sys
from pathlib import Path

import pytest

from ox.load import LoadedLog, LoadError, load_log, parse_text

EXAMPLES = Path(__file__).parent.parent / "examples"

BEFORE = "2025-01-01 T row: 50kg 5x5\n"
AFTER = "2025-01-09 T curl: 10kg 5x5\n"


@pytest.fixture
def load(tmp_path):
    """Load a log from its text, and any includes from theirs, by file name."""
    opened = []

    def load(text: str, **includes: str) -> LoadedLog:
        for name, body in includes.items():
            (tmp_path / f"{name}.ox").write_text(body)
        path = tmp_path / "log.ox"
        path.write_text(text)
        opened.append(load_log(path))
        return opened[-1]

    yield load
    for loaded in opened:
        loaded.db.close()


def movements(loaded: LoadedLog) -> list[str]:
    """Every movement trained, in load order, read from the database."""
    rows = loaded.db.execute("SELECT name FROM movements ORDER BY id")
    return [name for (name,) in rows]


def errors(loaded: LoadedLog) -> list[tuple[int, tuple[int, int] | None]]:
    """Each issue's line and the lines left out; every one must be an error."""
    assert all(i.severity == "error" for i in loaded.issues)
    return [(i.line, i.left_out) for i in loaded.issues]


# AC 2
@pytest.mark.parametrize(
    "bad, line, left_out, reason",
    [
        ("2025-02-30 T dip: BW 5x5\n", 2, (2, 2), "there is no date 2025-02-30"),
        ("2025-13-01 W 80kg\n", 2, (2, 2), "there is no date 2025-13-01"),
        (
            "@session\ndate: 2025-02-30\ndip: BW 5x5\n@end\n",
            2,
            (2, 5),
            "there is no date 2025-02-30",
        ),
        ("2025-01-02 W 80kg T25:00\n", 2, (2, 2), "there is no time 25:00"),
        (
            "2025-01-02 T run: PT99999999999999H\n",
            2,
            (2, 2),
            "the duration PT99999999999999H is too long",
        ),
        ("2025-01-02 T dip:\n", 2, (2, 2), "there is nothing after `dip:`"),
        (f"2025-01-02 T dip: 1x{10**20}\n", 2, (2, 2), f"{10**20} is too large"),
        (
            '2025-01-02 query "q" "SELECT 1"\n2025-01-03 query "q" "SELECT 2"\n',
            3,
            (3, 3),
            None,
        ),
        ("@movement a\n@end\n\n@movement a\ntag: x\n@end\n", 5, (5, 7), None),
        ("2025-01-02 T run: PT\n", 2, (2, 2), None),
    ],
)
def test_one_bad_entry(load, bad, line, left_out, reason):
    loaded = load(BEFORE + bad + AFTER)
    assert errors(loaded) == [(line, left_out)]
    assert movements(loaded) == ["row", "curl"]
    if reason is not None:
        assert loaded.issues[0].message == f"Can't read this entry: {reason}"


def test_a_repeated_tag_counts_once(load):
    loaded = load("@movement a\ntags: x, y, x\n@end\n")
    assert loaded.issues == ()
    assert loaded.log.movement_definitions[0].tags == ("x", "y")


# AC 3
@pytest.mark.parametrize(
    "line", ["dip: 100lb 5xx", "dip: 100zz 5x5", "run: PT", "srpe: 5 PT"]
)
def test_no_guesses(load, line):
    block = f"@session\ndate: 2025-01-02\n{line}\nbench: 90lb 5x5\n@end\n"
    loaded = load(BEFORE + block + AFTER)
    assert errors(loaded) == [(4, (2, 6))]
    assert movements(loaded) == ["row", "curl"]

    loaded = load(f"{BEFORE}2025-01-02 T {line}\n{AFTER}")
    assert errors(loaded) == [(2, (2, 2))]
    assert movements(loaded) == ["row", "curl"]


SESSION = "@session\ndate: 2025-01-02\ndip: BW 5x5\n"
NEXT = "@session\ndate: 2025-01-03\nsquat: 80kg 5x5\n@end\n"


# AC 4
@pytest.mark.parametrize(
    "kind, block",
    [
        ("session", SESSION),
        ("movement", "@movement dip\nequipment: rings\ntag: push\n"),
        ("template", "@template upper\ndip: BW 5x5\nrow: 50kg 5x5\n"),
    ],
)
@pytest.mark.parametrize(
    "rest, after",
    [
        ("\n" + NEXT, ["squat"]),
        (" \t\n" + NEXT, ["squat"]),
        (NEXT, ["squat"]),
        (AFTER, ["curl"]),
        ("", []),
    ],
)
def test_unclosed_block(load, kind, block, rest, after):
    loaded = load(BEFORE + block + rest)
    assert errors(loaded) == [(2, (2, 4))]
    assert loaded.issues[0].message == f"`@{kind}` block is missing `@end`"
    assert movements(loaded) == ["row", *after]
    assert loaded.log.movement_definitions == ()


@pytest.mark.parametrize(
    "directive", ['@include "more.ox"\n', '@plugin "mix" "{\'categories\': []}"\n']
)
def test_unclosed_block_before_a_directive(load, directive):
    loaded = load(SESSION + directive + AFTER, more=NEXT)
    assert errors(loaded) == [(1, (1, 3))]
    assert "curl" in movements(loaded)
    assert len(loaded.log.files) == (2 if "include" in directive else 1)


# AC 5
@pytest.mark.parametrize("blank", ["\n", "  \t\n"])
def test_blank_line_inside(load, blank):
    loaded = load(BEFORE + SESSION + blank + "bench: 90lb 5x5\n@end\n\n" + NEXT)
    assert errors(loaded) == [(2, (2, 7))]
    assert loaded.issues[0].message == "Blank line inside a `@session` block"
    assert movements(loaded) == ["row", "squat"]


def test_a_session_without_its_first_line_is_one_error(load):
    loaded = load(BEFORE + SESSION.removeprefix("@session\n") + "@end\n" + AFTER)
    assert errors(loaded) == [(2, (2, 4))]
    assert movements(loaded) == ["row", "curl"]


def test_several_errors_in_an_entry_name_the_same_lines(load):
    loaded = load(
        "@session\ndate: 2025-01-02\ndip: 5lbs 5x5\nrun: 5km 25min\n@end\n" + AFTER
    )
    assert errors(loaded) == [(3, (1, 5)), (4, (1, 5))]


def test_unclosed_plugin_config(load):
    """It can't take in the entries up to the next quote."""
    config = '@plugin "mix" "{\'categories\': []}\n'
    loaded = load(config + '2025-01-02 T dip: BW 5x5 "easy"\n')
    assert errors(loaded) == [(1, (1, 1))]
    assert movements(loaded) == ["dip"]


# AC 6
def test_circuit(load):
    circuit = "squat: 80kg 1x5\ndip: BW 1x5\nsquat: 90kg 1x5\n"
    loaded = load(f"@session\ndate: 2025-01-02\n{circuit}@end\n")
    assert loaded.issues == ()
    assert movements(loaded) == ["squat", "dip", "squat"]


# AC 7
@pytest.mark.parametrize("across", [False, True])
def test_repeated_names(load, tmp_path, across):
    first = '@movement a\ntag: one\n@end\n2025-01-01 query "q" "SELECT 1"\n'
    second = '@movement a\ntag: two\n@end\n2025-01-01 query "q" "SELECT 2"\n'
    if across:
        loaded = load(first + '@include "more.ox"\n', more=second)
    else:
        loaded = load(first + second)
    file = tmp_path / "log.ox"
    offset = 0 if across else 4
    assert [(i.file.name, i.message, i.left_out) for i in loaded.issues] == [
        (
            "more.ox" if across else "log.ox",
            message,
            (first_line + offset, last_line + offset),
        )
        for message, first_line, last_line in [
            (f"movement 'a' is already defined at {file}:1", 1, 3),
            (f"query 'q' is already defined at {file}:4", 4, 4),
        ]
    ]
    assert loaded.db.execute("SELECT sql FROM queries").fetchall() == [("SELECT 1",)]
    assert loaded.db.execute("SELECT tag FROM movement_tags").fetchall() == [("one",)]


def unreadable(tmp_path: Path, name: str, kind: str) -> str:
    """Make a file that can't be read, and return why."""
    path = tmp_path / name
    if kind == "folder":
        path.mkdir()
        return "it's a folder"
    if kind == "not UTF-8":
        path.write_bytes(b'2025-01-03 note "caf\xe9"\n')
        return "it isn't UTF-8 text"
    if kind == "a link to itself":
        path.symlink_to(path)
        return "Too many levels of symbolic links"
    return "no such file"


KINDS = ["missing", "folder", "not UTF-8", "a link to itself"]


# AC 8
@pytest.mark.parametrize("kind", KINDS)
def test_unreadable_include(load, tmp_path, kind):
    reason = unreadable(tmp_path, "bad.ox", kind)
    loaded = load(BEFORE + '@include "bad.ox"\n@include "more.ox"\n', more=AFTER)
    assert errors(loaded) == [(2, None)]
    (issue,) = loaded.issues
    assert issue.file == tmp_path / "log.ox"
    assert issue.message == f"can't read {tmp_path / 'bad.ox'}: {reason}"
    assert movements(loaded) == ["row", "curl"]


def test_a_file_included_twice_loads_once(load, tmp_path):
    loaded = load('@include "more.ox"\n' * 2, more=AFTER)
    (issue,) = loaded.issues
    assert (issue.line, issue.severity, issue.left_out) == (2, "warning", None)
    more = tmp_path / "more.ox"
    assert issue.message == f"{more} is already loaded; this include is ignored"
    assert movements(loaded) == ["curl"]


# AC 9, and decision 17's order
def test_issues_carry_their_file_in_load_order(load, tmp_path):
    bad = "2025-01-02 T dip: 5lbs 5x5\n"
    loaded = load(
        '@include "a.ox"\n@include "gone.ox"\n@include "b.ox"\n' + bad,
        a="\n" + bad,
        b="\n\n" + bad,
    )
    assert [(i.file.name, i.line) for i in loaded.issues] == [
        ("log.ox", 2),
        ("log.ox", 4),
        ("a.ox", 2),
        ("b.ox", 3),
    ]
    assert loaded.issues[2].file == tmp_path / "a.ox"


# AC 12
@pytest.mark.parametrize("kind", KINDS)
def test_unreadable_main_file(tmp_path, kind):
    reason = unreadable(tmp_path, "log.ox", kind)
    path = tmp_path / "log.ox"
    with pytest.raises(LoadError) as e:
        load_log(path)
    assert str(e.value) == f"can't read {path}: {reason}"


# AC 18
@pytest.mark.parametrize(
    "module, absent",
    [
        ("ox.load", ("ox.cli", "prompt_toolkit", "textual")),
        ("ox.tui", ("ox.cli", "prompt_toolkit")),
    ],
)
def test_importing_stays_light(module, absent):
    code = f"import sys, {module}; print(*(m for m in {absent} if m in sys.modules))"
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    assert result.stdout.strip() == ""


# AC 21
@pytest.mark.parametrize("name", ["example.ox", "advanced.ox"])
@pytest.mark.parametrize(
    "damage",
    [
        pytest.param(lambda line: [line[: len(line) // 2]], id="cut in half"),
        pytest.param(lambda line: [line + " xyz"], id="text added"),
        pytest.param(lambda line: [line + ' "'], id="quote opened"),
        pytest.param(lambda line: [line.replace(":", "", 1)], id="colon dropped"),
        pytest.param(lambda line: [], id="deleted"),
        pytest.param(lambda line: [""], id="blanked"),
    ],
)
def test_damage_costs_one_entry(name, damage):
    """A sample of the lines; every one passed when this was written."""
    lines = (EXAMPLES / name).read_text().split("\n")
    whole = parse_text("\n".join(lines)).entries
    for row in range(0, len(lines), 47):
        damaged = lines[:row] + damage(lines[row]) + lines[row + 1 :]
        left = iter([p.entry for p in parse_text("\n".join(damaged)).entries])
        for placed in whole:
            first, last = placed.lines
            if not first <= row + 1 <= last:
                assert placed.entry in left, (row + 1, placed.lines)  # in this order


# AC 19
def test_the_api_references_examples_run(tmp_path, monkeypatch, capsys):
    doc = (EXAMPLES.parent / "docs" / "api-reference.md").read_text()
    first, second = (b.split("```")[0] for b in doc.split("```python\n")[1:3])
    monkeypatch.chdir(tmp_path)
    Path("training.ox").write_text("2025-01-02 T squat: 80kg 3x5\n")
    names: dict = {}
    exec(first, names)
    assert capsys.readouterr().out == "2025-01-02: None\n  squat: 15 reps\n"
    exec(second, names)
    assert names["table"].rows
