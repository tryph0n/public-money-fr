"""The page `docs/diagrams.md` gathers every diagram, with the files that each one describes."""

import re
import subprocess

from tests.test_import_boundaries import ROOT

PAGE = ROOT / "docs/diagrams.md"
FENCE = "```mermaid\n"
INCLUDE = re.compile(
    r"^```\{include\} (?P<file>\S+)\n:start-after: (?P<start>.+)\n:end-before: (?P<end>.+)\n```$",
    re.MULTILINE,
)


def test_the_page_includes_each_diagram_of_the_repository() -> None:
    files = subprocess.run(
        ["git", "ls-files", "-z", "--", "*.md"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split("\0")
    written = {
        file: count
        for file in files
        if file and (count := (ROOT / file).read_text("utf-8").count(FENCE))
    }
    included: dict[str, int] = {}
    for include in INCLUDE.finditer(PAGE.read_text("utf-8")):
        path = (PAGE.parent / include["file"]).resolve()
        text = path.read_text("utf-8").split(include["start"])[1].split(include["end"])[0]
        name = path.relative_to(ROOT).as_posix()
        included[name] = included.get(name, 0) + text.count(FENCE)
    assert written
    assert included == written


def test_each_file_that_a_diagram_describes_exists() -> None:
    lists = re.findall(
        r"^- Describes: (.+?)\.\n\n", PAGE.read_text("utf-8"), re.MULTILINE | re.DOTALL
    )
    paths = [path for text in lists for path in re.findall("`(.+?)`", text)]
    assert len(lists) == len(INCLUDE.findall(PAGE.read_text("utf-8")))
    assert [path for path in paths if not (ROOT / path).exists()] == []
