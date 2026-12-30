"""What a page declares for a link of it on another site: a title, a description, the image."""

from pathlib import Path

import pytest

from tests.site_support import EXPECTED_PATHS, read
from web.model import Content, Marts, Page, Question, Site
from web.share import share_of

SHARED = {
    "og:type",
    "og:url",
    "og:title",
    "og:description",
    "og:image",
    "og:image:width",
    "og:image:height",
    "og:image:alt",
    "twitter:card",
}


def tags_of(site: Path, path: str) -> list[tuple[str, str]]:
    """Return the name and the value of each tag of a page that another site reads."""
    tags = [
        (attrs.get("property") or attrs.get("name") or "", attrs.get("content") or "")
        for attrs in read(site, path).attrs_of("meta")
    ]
    return [(name, value) for name, value in tags if name.startswith(("og:", "twitter:"))]


@pytest.mark.parametrize("path", EXPECTED_PATHS)
def test_each_page_declares_each_tag_once_with_its_own_title_and_the_image_of_the_site(
    site: Path, path: str
) -> None:
    tags = tags_of(site, path)
    values = dict(tags)
    assert sorted(name for name, _ in tags) == sorted(SHARED)
    assert values["og:title"] == read(site, path).title
    assert values["og:type"] == "website"
    assert values["og:url"] == "https://tryph0n.github.io/public-money-fr/" + (
        "" if path == "index.html" else path
    )
    assert values["og:image"] == "https://tryph0n.github.io/public-money-fr/preview.png"
    assert (values["og:image:width"], values["og:image:height"]) == ("1200", "630")
    assert values["og:image:alt"].startswith("Graphique en barres\u00a0: le budget voté de l’État")
    assert values["twitter:card"] == "summary_large_image"


def test_each_page_has_a_description_of_its_own_that_is_not_only_its_name(site: Path) -> None:
    descriptions = {path: dict(tags_of(site, path))["og:description"] for path in EXPECTED_PATHS}
    names = {read(site, path).title.split(" – ")[0] for path in EXPECTED_PATHS}
    assert descriptions["depenses.html"] == "L’État dépense-t-il ce que le Parlement a voté\u202f?"
    assert len(set(descriptions.values())) == len(EXPECTED_PATHS)
    assert all(descriptions.values())
    assert names.isdisjoint(descriptions.values())


def test_the_links_that_say_under_construction_are_those_of_the_pages_that_say_it(
    site: Path,
) -> None:
    descriptions = {path: dict(tags_of(site, path))["og:description"] for path in EXPECTED_PATHS}
    linked = {path for path, text in descriptions.items() if text.startswith("En construction")}
    said = {path for path in EXPECTED_PATHS if "En construction." in read(site, path).text}
    assert linked == said


def content(marts: Marts) -> Content:
    return Content()


@pytest.mark.parametrize(
    ("page", "shown", "expected"),
    [
        pytest.param(
            Page("a.html", "Nom", content, heading="Titre", description="Une phrase."),
            Content(question=Question("Combien ?")),
            "Une phrase.",
            id="description of the page",
        ),
        pytest.param(
            Page("a.html", "Nom", content),
            Content(question=Question("Combien ?")),
            "Combien\u202f?",
            id="question of the content",
        ),
        pytest.param(
            Page("a.html", "Nom", content, heading="Combien ?"),
            Content(),
            "Combien\u202f?",
            id="question in the heading",
        ),
        pytest.param(Page("a.html", "Nom", content), Content(), "Nom", id="name alone"),
    ],
)
def test_the_description_of_a_link_is_the_sentence_of_the_page_else_its_question_else_its_name(
    page: Page, shown: Content, expected: str
) -> None:
    assert share_of(Site(page, ()), page, shown).description == expected
