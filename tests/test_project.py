"""The list of pages of a project: what the build refuses, and what a ninth page shows."""

import re

import pytest

from web.model import Content, Page, Project, Site
from web.theme import FOLDERS
from web.writer import render_page


def page(path: str, folder: str | None, heading: str | None = "Question ?") -> Page:
    return Page(path=path, title=path, content=lambda _: Content(), heading=heading, folder=folder)


@pytest.mark.parametrize(
    ("pages", "message"),
    [
        pytest.param((), "has no page", id="no-page"),
        pytest.param(
            (page("a.html", "overview"), page("b.html", "gaps", None)),
            "'b.html' of the project 'Essai' has no heading",
            id="no-question",
        ),
        pytest.param(
            (page("a.html", "overview"), page("b.html", None)),
            "'b.html' of the project 'Essai' has no folder key",
            id="no-key",
        ),
        pytest.param(
            (page("a.html", "overview"), page("b.html", "mauve")),
            "'b.html' has the folder key 'mauve'",
            id="unknown-key",
        ),
        pytest.param(
            (page("a.html", "overview"), page("b.html", "overview")),
            "'a.html' and 'b.html' have the same folder key 'overview'",
            id="key-of-another-page",
        ),
    ],
)
def test_a_project_refuses_an_empty_list_and_a_page_with_no_question_or_a_wrong_folder_key(
    pages: tuple[Page, ...], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        Project(name="Essai", pages=pages)


def test_a_ninth_page_is_the_ninth_tab_and_gives_its_title_to_the_page(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(FOLDERS, "ninth", FOLDERS["gaps"])
    pages = tuple(page(f"{key}.html", key) for key in FOLDERS)
    site = Site(home=page("index.html", None), menu=(Project(name="Essai", pages=pages),))

    html = render_page(site, pages[-1], Content())

    tabs = re.findall(
        r'<li class="folder-(\w+)"><a href="[^"]+"( aria-current="page")?>'
        r"<span[^>]*><span>(\d+)</span>",
        html,
    )
    assert [int(number) for _, _, number in tabs] == [1, 2, 3, 4, 5, 6, 7, 8, 9]
    assert [key for key, _, _ in tabs] == [*FOLDERS]
    assert [bool(mark) for _, mark, _ in tabs] == [False] * 8 + [True]
    assert "<title>ninth.html – Essai – Argent public</title>" in html
