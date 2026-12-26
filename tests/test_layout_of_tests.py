"""The tests share the built site and the page reader from one place."""

import re
from pathlib import Path

TESTS = Path(__file__).resolve().parent
SOURCES = {path.name: path.read_text("utf-8") for path in sorted(TESTS.glob("*.py"))}


def test_the_tests_have_one_site_fixture_and_import_nothing_from_test_site() -> None:
    fixtures = [name for name, text in SOURCES.items() if re.search(r"^def site\(", text, re.M)]
    imports = [name for name, text in SOURCES.items() if re.search(r"\btests\.test_site\b", text)]
    assert fixtures == ["conftest.py"]
    assert imports == []
