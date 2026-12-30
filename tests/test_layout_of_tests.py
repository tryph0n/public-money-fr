"""The tests share the built site and the page reader from one place; a browser test is marked."""

import ast
import re
import subprocess
import sys
from pathlib import Path

import pytest

from tests.conftest import BROWSER_FIXTURES

TESTS = Path(__file__).resolve().parent
SOURCES = {path.name: path.read_text("utf-8") for path in sorted(TESTS.glob("*.py"))}


def test_the_tests_have_one_site_fixture_and_import_nothing_from_test_site() -> None:
    fixtures = [name for name, text in SOURCES.items() if re.search(r"^def site\(", text, re.M)]
    imports = [name for name, text in SOURCES.items() if re.search(r"\btests\.test_site\b", text)]
    assert fixtures == ["conftest.py"]
    assert imports == []


def test_only_conftest_starts_playwright_or_computes_the_name_of_a_fixture() -> None:
    """A test that takes a browser through `getfixturevalue` gets no marker `browser`."""
    starters = {"sync_playwright", "async_playwright", "getfixturevalue"}
    files = []
    for name, text in SOURCES.items():
        names = set()
        for node in ast.walk(ast.parse(text)):
            if isinstance(node, ast.ImportFrom):
                names |= {alias.name for alias in node.names}
            elif isinstance(node, ast.Name):
                names.add(node.id)
            elif isinstance(node, ast.Attribute):
                names.add(node.attr)
        if names & starters:
            files.append(name)
    assert files == ["conftest.py"]


def functions_that_ask_for_a_browser() -> set[tuple[str, str]]:
    """Return the file and the name of each test function that has a browser fixture as argument."""
    found = set()
    for name, text in SOURCES.items():
        for node in ast.walk(ast.parse(text)):
            if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
                arguments = {argument.arg for argument in node.args.args}
                if arguments & BROWSER_FIXTURES:
                    found.add((name, node.name))
    return found


def test_a_test_that_asks_for_a_browser_carries_the_marker_that_the_refresh_leaves_out() -> None:
    expected = functions_that_ask_for_a_browser()
    assert expected, "no browser test found: the check below would prove nothing"
    command = [sys.executable, "-m", "pytest", "--collect-only", "-q", "-m", "browser"]
    files = sorted({f"tests/{name}" for name, _ in expected})
    run = subprocess.run(
        [*command, "-p", "no:cacheprovider", *files],
        cwd=TESTS.parent,
        capture_output=True,
        text=True,
    )
    assert run.returncode in {0, pytest.ExitCode.NO_TESTS_COLLECTED}, run.stdout + run.stderr
    marked = {
        (Path(path).name, test.split("[")[0])
        for path, test in (line.split("::", 1) for line in run.stdout.splitlines() if "::" in line)
    }
    assert expected - marked == set()
