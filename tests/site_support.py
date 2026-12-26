"""What the tests of the built site share: the list of its pages and the reader of a page.

The built site itself is the fixture `site` of `tests/conftest.py`.
"""

from html.parser import HTMLParser
from pathlib import Path

EXPECTED_PATHS = [
    "index.html",
    "finances-publiques.html",
    "depenses.html",
    "recettes-et-solde.html",
    "budget-vote.html",
    "budget-execute.html",
    "ce-que-l-etat-possede-et-doit.html",
    "administrations-publiques.html",
    "ecarts-marquants.html",
    "securite.html",
    "election-2027.html",
    "a-propos-des-donnees.html",
]


class PageReader(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.tags: list[tuple[str, dict[str, str | None]]] = []
        self.text: list[str] = []
        self.prose: list[str] = []
        self.title = ""
        self.headings: list[str] = []
        self.scripts: list[str] = []
        self._stack: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.tags.append((tag, dict(attrs)))
        self._stack.append(tag)

    def handle_endtag(self, tag: str) -> None:
        if tag in self._stack:
            while self._stack.pop() != tag:
                pass

    def handle_data(self, data: str) -> None:
        if self._stack and self._stack[-1] == "script":
            self.scripts.append(data)
        elif "title" in self._stack:
            self.title += data
        elif "head" not in self._stack:
            self.text.append(data)
            if "code" not in self._stack:
                self.prose.append(data)
            if "h2" in self._stack:
                self.headings.append(data)

    def attrs_of(self, tag: str) -> list[dict[str, str | None]]:
        return [attrs for name, attrs in self.tags if name == tag]


def read(site: Path, path: str) -> PageReader:
    reader = PageReader()
    reader.feed((site / path).read_text(encoding="utf-8"))
    return reader
