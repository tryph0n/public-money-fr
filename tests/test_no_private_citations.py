"""Check that no tracked file cites the private decision log of the project.

The log is not in the repository, so a reader cannot open what a citation names. The check
flags a decision id (the letter D and one to three digits as a word), a section of the plan
and a note of the research phase. A ruff rule code is not a decision id: a quoted code (in a
settings file) and the codes after `# noqa:` are skipped. The patterns are built from parts
so that this file does not match them.
"""

import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
LETTER = "D"
ID_PATTERN = re.compile(r"(?<![\"'])\b" + LETTER + r"\d{1,3}\b(?![\"'])")
NOQA_PATTERN = re.compile(r"#\s*noqa\b.*$")
WORD_PATTERNS = [
    re.compile("plan" + r"\s+section", re.IGNORECASE),
    re.compile("research" + r"\s+note", re.IGNORECASE),
]


def citing_lines(text: str) -> list[int]:
    """Returns the numbers of the lines of a text that cite the private decision log.

    Args:
        text: The text of one file.

    Returns:
        The line numbers, starting at 1, of the lines that hold a decision id, a section of
        the plan or a note of the research phase.
    """
    numbers = []
    for number, line in enumerate(text.splitlines(), start=1):
        line = NOQA_PATTERN.sub("", line)
        if ID_PATTERN.search(line) or any(pattern.search(line) for pattern in WORD_PATTERNS):
            numbers.append(number)
    return numbers


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (f"ok\nthe rule (decision {LETTER}26) holds", [2]),
        (f"{LETTER}1 at the start", [1]),
        (f"licence {LETTER}30 (" + "plan" + " section 10)", [1]),
        ("see the " + "Research" + " Note R1", [1]),
        (f'ignore = ["{LETTER}1"]', []),
        (f"import x  # noqa: {LETTER}401", []),
        (f"{LETTER}1234 and {LETTER}1x and a{LETTER}1", []),
    ],
)
def test_citing_lines(text: str, expected: list[int]) -> None:
    assert citing_lines(text) == expected


def own_tracked_files() -> list[str]:
    """Returns the tracked files of this project, without the files of other projects.

    A file that `.gitattributes` marks `linguist-vendored` (a minified library, a font) is the
    work of another project and cannot cite the private log.
    """
    output = subprocess.run(
        ["git", "ls-files", "-z", "--", ".", ":(exclude,attr:linguist-vendored)"],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    return list(filter(None, output.split("\0")))


def test_the_vendored_files_are_left_out_and_their_readmes_are_read() -> None:
    names = own_tracked_files()
    assert "tests/axe/axe.min.js" not in names
    assert "web/static/vendor/vega.min.js" not in names
    assert {"tests/axe/README.md", "web/static/vendor/README.md"} <= set(names)


def test_tracked_files_cite_no_private_decision() -> None:
    found = []
    for name in own_tracked_files():
        path = ROOT / name
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        found.extend(f"{name}:{number}" for number in citing_lines(text))
    assert not found, "cites the private decision log: " + ", ".join(found)
