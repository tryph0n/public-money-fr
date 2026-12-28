"""The opening of a data page: key points, key figures, facts, contents and the ids of sections."""

import dataclasses
import re
from collections.abc import Callable
from pathlib import Path

import pytest

from tests.opening_support import (
    BALANCE,
    DEBT,
    FACTS,
    opening_content,
    write_opening_site,
)
from tests.site_support import link_problems, read
from web.layout import section_id
from web.model import (
    NOT_COMPUTABLE,
    Cite,
    Content,
    KeyFigure,
    KeyPoint,
    MethodPage,
    Option,
    PageLink,
    Paragraph,
    Question,
    Section,
    SectionLink,
    Select,
    Site,
)
from web.model import Page as SitePage
from web.sources import SourcesNote
from web.writer import render_page

NNBSP = "\u202f"


def html_of(content: Content) -> str:
    page = SitePage("index.html", "Page", lambda _: content)
    return render_page(Site(page, ()), page, content)


def test_a_key_point_without_a_citation_is_refused() -> None:
    with pytest.raises(ValueError, match="cites an exhibit"):
        KeyPoint("La dette monte.")


@pytest.mark.parametrize(
    "changes",
    [
        {"key_points": (KeyPoint("Voir le ", Cite(DEBT), "."),), "blocks": ()},
        {
            "key_figures": (KeyFigure(1, 0, "%", Paragraph("Un chiffre, ", Cite(BALANCE))),),
            "sections": (),
        },
        {
            "blocks": (Paragraph(SectionLink("Les mots", Section("Dette", ()))),),
            "sections": (Section("Solde", ()),),
        },
    ],
    ids=["key-point", "key-figure-sentence", "section-link"],
)
def test_the_build_stops_on_a_citation_or_a_section_link_whose_target_is_not_on_the_page(
    changes: dict[str, object],
) -> None:
    with pytest.raises(ValueError, match="which is not on the page"):
        html_of(Content(**changes))  # type: ignore[arg-type]


def test_a_link_to_a_section_of_another_page_leads_to_the_id_of_that_section() -> None:
    heading = "Ce que l’État a encaissé"
    other = html_of(Content(sections=(Section(heading, (Paragraph("Texte."),)),)))
    page = html_of(Content((Paragraph(PageLink("Les recettes", "autre.html", heading)),)))

    assert 'href="autre.html#ce-que-l-etat-a-encaisse"' in page
    assert 'id="ce-que-l-etat-a-encaisse"' in other


def test_each_key_point_links_to_an_exhibit_that_exists(tmp_path: Path) -> None:
    folder = write_opening_site(tmp_path)

    assert link_problems(folder, "index.html") == []
    html = (folder / "index.html").read_text("utf-8")
    items = re.findall(r"<li>(.*?)</li>", html.split('id="points"')[1].split("</ul>")[0], re.S)
    assert [re.findall(r'href="(#[^"]+)"', item) for item in items] == [
        ["#graphique-1"],
        ["#tableau-1"],
        ["#graphique-1"],
    ]


def test_a_key_figure_keeps_its_number_and_its_unit_in_one_element_in_the_form_of_the_site() -> (
    None
):
    html = html_of(opening_content())

    values = re.findall(r'<span class="figure-value">(.*?)</span>', html)
    assert values == [f"115,7{NNBSP}% du PIB", f"1{NNBSP}234,5{NNBSP}Md€"]


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        ((float("nan"), 1, "%"), "a key figure is a finite number.*leave it out"),
        ((None, 1, "%"), "a key figure is a finite number.*leave it out"),
        ((NOT_COMPUTABLE, 1, "%"), "a key figure is a finite number.*leave it out"),
        ((True, 0, "%"), "a key figure is a finite number"),
        (("12", 0, "%"), "a key figure is a finite number"),
        ((1.0, 7, "%"), "the key figure 1.0: decimals must be 0 to"),
        ((1.0, 1, " "), "the unit of the key figure 1.0 must be a non-empty text"),
    ],
    ids=["nan", "none", "not-computable", "bool", "text", "decimals", "unit"],
)
def test_a_key_figure_that_is_not_a_number_with_a_unit_is_refused(
    arguments: tuple,  # type: ignore[type-arg]
    message: str,
) -> None:
    with pytest.raises(ValueError, match=message):
        KeyFigure(*arguments, Paragraph("La dette."))


@pytest.mark.parametrize(
    "make",
    [lambda q: Content(blocks=(q,)), lambda q: Content(closing=(q,))],
    ids=["blocks", "closing"],
)
def test_a_question_given_as_a_block_of_the_content_is_refused(
    make: Callable[[Question], Content],
) -> None:
    with pytest.raises(ValueError, match="Content.question"):
        make(Question("Une question ?"))


def test_a_key_figure_without_a_sentence_is_refused() -> None:
    with pytest.raises(ValueError, match="no sentence"):
        KeyFigure(1.0, 1, "%", Paragraph())


def test_the_html_reads_the_question_then_key_figures_then_key_points_then_facts_then_contents(
    tmp_path: Path,
) -> None:
    folder = write_opening_site(tmp_path)
    html = (folder / "index.html").read_text("utf-8")

    places = [
        html.index(marker)
        for marker in (
            "</h1>",
            'class="question"',
            'id="chiffres"',
            'id="points"',
            'class="facts"',
            'class="contents"',
            'class="chart"',
        )
    ]
    assert places == sorted(places)
    assert re.findall(r"<dt>(.*?)</dt>\s*<dd>(.*?)</dd>", html) == [
        (fact.name, fact.value) for fact in FACTS
    ]


def test_the_contents_are_made_from_the_headings_and_each_link_reaches_its_section(
    tmp_path: Path,
) -> None:
    folder = write_opening_site(tmp_path)
    page = read(folder, "index.html")

    assert link_problems(folder, "index.html") == []
    nav = (folder / "index.html").read_text("utf-8").split('<nav class="contents"')[1]
    links = re.findall(r'<a href="#([^"]+)">(.*?)</a>', nav.split("</nav>")[0])
    assert links == [
        ("depenses-de-l-etat", "Dépenses de l’État"),
        ("recettes-et-solde", "Recettes et solde"),
        ("dette", "Dette"),
    ]
    assert {"depenses-de-l-etat", "recettes-et-solde", "dette"} <= {
        attrs["id"] for tag, attrs in page.tags if tag == "section" and "id" in attrs
    }


def test_the_contents_end_with_the_block_sources_when_the_page_has_one() -> None:
    content = opening_content()
    page = SitePage("index.html", "Accueil", lambda marts: content)
    note = SourcesNote((), MethodPage.COMMON_RULES, "a-propos-des-donnees.html")

    html = render_page(Site(page, ()), page, content, note)

    nav = html.split('<nav class="contents"')[1].split("</nav>")[0]
    assert re.findall(r'<a href="#([^"]+)">(.*?)</a>', nav)[-1] == ("sources", "Sources et méthode")
    assert 'id="sources"' in html


def test_a_page_with_one_section_has_no_contents_and_a_page_with_facts_only_has_no_lead() -> None:
    one = html_of(opening_content(sections=opening_content().sections[:1]))
    facts_only = html_of(Content(facts=FACTS))

    assert 'class="contents"' not in one
    assert 'class="margin"' in facts_only and 'class="lead"' not in facts_only


def test_a_page_with_none_of_the_new_content_has_no_opening() -> None:
    html = html_of(dataclasses.replace(opening_content(), key_points=(), key_figures=(), facts=()))

    assert "opening" not in html and "Sommaire" not in html and "<aside" not in html


@pytest.mark.parametrize(
    ("heading", "expected"),
    [
        ("Dépenses de l’État", "depenses-de-l-etat"),
        ("Ce que l’État possède et doit", "ce-que-l-etat-possede-et-doit"),
        ("Budget 2025 : voté", "budget-2025-vote"),
        ("Cœur", "coeur"),
    ],
)
def test_a_section_id_is_ascii_and_comes_from_its_heading(heading: str, expected: str) -> None:
    assert section_id(heading) == expected


def test_a_heading_with_no_ascii_letter_gives_no_id() -> None:
    with pytest.raises(ValueError, match="no ASCII"):
        section_id("« » ?")


@pytest.mark.parametrize(
    "headings",
    [("Dette", "dette"), ("Graphique 1",), ("Contenu",), ("Sommaire",), ("Filtre année",)],
    ids=["equal-ids", "exhibit-id", "main-id", "layout-id", "control-id"],
)
def test_the_build_stops_on_a_section_id_that_the_page_already_has(
    headings: tuple[str, ...],
) -> None:
    sections = tuple(Section(heading, (Paragraph("Texte."),)) for heading in headings)
    year = Select("annee", "Année", (Option(2023, "2023"), Option(2024, "2024")), chosen=2024)
    chart = dataclasses.replace(DEBT, controls=(year,))

    with pytest.raises(ValueError, match="which is not new"):
        html_of(Content(blocks=(chart,), sections=sections))
