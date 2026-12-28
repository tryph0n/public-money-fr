"""The page « Écarts marquants » on the fixture marts, and on marts not published yet."""

import dataclasses
import re
from html.parser import HTMLParser
from pathlib import Path

import pandas as pd
import pytest

from core.publish.card import CATALOGUE_URL, source_page
from projects.public_finance import highlights_rules as rules
from projects.public_finance.judging_words import JUDGING_WORDS
from tests.site_support import read
from tests.sources_support import REAL
from web.build import read_marts
from web.layout import section_id
from web.marts import NOT_PUBLISHED
from web.model import (
    Content,
    Entries,
    Entry,
    MartRef,
    Marts,
    Paragraph,
    SectionLink,
    SourceLink,
)
from web.pages import ecarts_marquants as page
from web.pages.ecarts_marquants import HIGHLIGHTS, PAGE, VOTED_FILES
from web.pages.rules import commitments, debt_arithmetic, forecast_realism
from web.writer import figure_text


class EntryReader(HTMLParser):
    """The text and the links of each entry of the built page."""

    def __init__(self, html: str) -> None:
        super().__init__()
        self.inside = False
        self.texts: list[str] = []
        self.links: list[list[str | None]] = []
        self.feed(html)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if tag == "ol" and values.get("class") == "entries":
            self.inside = True
        elif self.inside and tag == "li":
            self.texts.append("")
            self.links.append([])
        elif self.inside and tag == "a":
            self.links[-1].append(values.get("href"))

    def handle_endtag(self, tag: str) -> None:
        if tag == "ol":
            self.inside = False

    def handle_data(self, data: str) -> None:
        if self.inside and self.texts:
            self.texts[-1] += data


def built_entries(site: Path) -> EntryReader:
    return EntryReader((site / PAGE.path).read_text(encoding="utf-8"))


def built_links(site: Path, words: str) -> list[str | None]:
    """Return the links of the one entry of the built page that holds the words."""
    entries = built_entries(site)
    pairs = zip(entries.texts, entries.links, strict=True)
    (found,) = [links for text, links in pairs if words in text]
    return found


def with_rows(marts: Marts, ref: MartRef, rows: pd.DataFrame) -> Marts:
    mart = marts[ref]
    assert mart is not None
    return {**marts, ref: dataclasses.replace(mart, rows=rows)}


def rows_of(marts: Marts, ref: MartRef) -> pd.DataFrame:
    mart = marts[ref]
    assert mart is not None
    return mart.rows


def entries_of(content: Content) -> dict[str, list[Entry]]:
    """Return the entries of each list by its heading."""
    return {
        section.heading: [
            entry
            for block in section.blocks
            if isinstance(block, Entries)
            for entry in block.entries
        ]
        for section in content.sections
    }


def entry_of(content: Content, title: str) -> Entry:
    every = [entry for entries in entries_of(content).values() for entry in entries]
    (found,) = [entry for entry in every if entry.title.startswith(title)]
    return found


def figures_of(entry: Entry) -> dict[str, str]:
    return {fact.name: fact.value for fact in entry.figures}


def words_of(content: Content, heading: str) -> str:
    """Return the text of the paragraphs of a section."""
    blocks = next(s.blocks for s in content.sections if s.heading == heading)
    return " ".join(
        part
        for block in blocks
        if isinstance(block, Paragraph)
        for part in block.parts
        if isinstance(part, str)
    )


def test_an_entry_with_two_sources_links_its_detail_the_page_of_each_file_and_the_catalogue(
    site: Path,
) -> None:
    assert built_links(site, "Programme 854") == [
        "depenses.html",
        source_page(REAL["execution-2010-ccf-cp"]),
        source_page(REAL["voted-2011-ccf"]),
        CATALOGUE_URL,
    ]


@pytest.mark.parametrize(
    ("words", "sections"),
    [
        pytest.param(
            "Impôt sur les sociétés",
            ["recettes-et-solde.html#ce-que-l-etat-a-encaisse"],
            id="revenue",
        ),
        pytest.param(
            "Au-dessus de la référence",
            [
                f"budget-execute.html#{section_id(rule.HEADING)}"
                for rule in (commitments, debt_arithmetic, forecast_realism)
            ],
            id="three-rules",
        ),
        pytest.param(
            "Total dépenses nettes du budget général",
            ["recettes-et-solde.html#les-totaux-de-la-source-qui-ne-tombent-pas-juste"],
            id="total-of-a-source",
        ),
    ],
)
def test_an_entry_links_the_sections_of_the_detail_page_that_show_its_figures(
    site: Path, words: str, sections: list[str]
) -> None:
    links = built_links(site, words)

    assert [link for link in links if link and not link.startswith("https://")] == sections


def test_no_entry_of_the_built_page_holds_a_word_that_judges(site: Path) -> None:
    entries = built_entries(site)

    words = {word for text in entries.texts for word in re.findall(r"\w+", text.lower())}

    assert "programme" in words
    assert words & JUDGING_WORDS == set()


def test_the_page_shows_the_lists_in_the_order_of_the_rules_and_the_entries_in_that_of_the_mart(
    site: Path,
) -> None:
    content = PAGE.content(read_marts(PAGE))

    titles = {
        heading: [re.sub(r" :.*", "", entry.title) for entry in entries]
        for heading, entries in entries_of(content).items()
    }

    assert list(titles.items()) == [
        (
            page.HEADINGS[page.FAR_FROM_VOTE],
            ["Programme 203", "Programme 114", "Programme 821"],
        ),
        (
            page.HEADINGS[page.REVENUE_FAR_FROM_FORECAST],
            ["Total recettes nettes du budget général", "Impôt sur les sociétés"],
        ),
        (page.HEADINGS[page.RULES_DISAGREE], ["Au-dessus de la référence"]),
        (
            page.HEADINGS[page.NO_VOTED_CREDITS],
            ["Programme 356", "Programme 854", "Programme 827"],
        ),
        (
            page.HEADINGS[page.TOTAL_UNLIKE_LINES],
            ["Total dépenses nettes du budget général (budget exécuté)"],
        ),
    ]
    assert [fact.value for fact in content.facts] == ["9", "1"]
    links = read(site, PAGE.path).attrs_of("a")
    assert any(str(link.get("href")).endswith("/_generated/coverage.html") for link in links)


def first_screen(content: Content) -> list[tuple[str, str]]:
    """Return the number and the sentence of each key figure, with the text of its link."""
    return [
        (
            figure_text(figure),
            "".join(
                part.text if isinstance(part, SectionLink) else str(part)
                for part in figure.sentence.parts
            ),
        )
        for figure in content.key_figures
    ]


def test_the_first_screen_names_the_first_entry_of_each_list_and_its_place() -> None:
    marts = read_marts(PAGE)
    rows = rows_of(marts, HIGHLIGHTS)
    apart = rows[rows["rule"] == page.RULES_DISAGREE]
    earlier = apart.assign(first_year=2010, last_year=2010, figures_year=2010)

    content = PAGE.content(with_rows(marts, HIGHLIGHTS, pd.concat([rows, earlier])))

    vote, revenue, disagree, no_vote = first_screen(content)
    assert vote == (
        "4,0 Md€",
        "Le programme « Programme 203, libellé de 2023 » a dépensé ce montant de plus "
        "que ses crédits votés en 2023. C’est la première des 3 entrées de la liste Programmes "
        "loin de leur budget voté.",
    )
    assert revenue[0] == "40,0 Md€"
    assert (
        "l’État a encaissé ce montant de plus que prévu en 2022. C’est la première des 2"
        in (revenue[1])
    )
    assert disagree[0] == "2 années"
    assert disagree[1].startswith("En 2010 et 2022, ")
    assert no_vote[0] == "17,8 Md€"
    assert (
        "« Programme 356, libellé de 2020 » a dépensé ce montant en 2020, sans crédit" in no_vote[1]
    )


def test_the_first_screen_with_one_entry_below_its_vote_and_three_empty_lists() -> None:
    marts = read_marts(PAGE)
    rows = rows_of(marts, HIGHLIGHTS)

    content = PAGE.content(
        with_rows(marts, HIGHLIGHTS, rows[rows["programme_code"].eq("114").fillna(False)])
    )

    ((number, sentence),) = first_screen(content)
    assert number == "0,8 Md€"
    assert "a dépensé ce montant de moins que ses crédits votés en 2022." in sentence
    assert "C’est la seule entrée de la liste " in sentence


def test_the_page_gives_the_numbers_labels_and_thresholds_of_the_rules() -> None:
    content = PAGE.content(read_marts(PAGE))
    percent = f"plus de {rules.GAP_PERCENT:.0f} %"
    euros = f"plus de {rules.GAP_EUR / 1_000_000:.0f} M€"

    assert (*page.FINDINGS, page.TOTAL_UNLIKE_LINES) == (
        rules.FAR_FROM_VOTE,
        rules.REVENUE_FAR_FROM_FORECAST,
        rules.RULES_DISAGREE,
        rules.NO_VOTED_CREDITS,
        rules.TOTAL_UNLIKE_LINES,
    )
    assert page.KIND_LABELS == {
        rules.LOANS_AND_ADVANCES: "prêts et avances",
        rules.GUARANTEES: "garanties",
    }
    assert rules.DISAGREEMENT_POINTS == page.DISAGREEMENT_POINTS
    vote = words_of(content, page.HEADINGS[page.FAR_FROM_VOTE])
    assert percent in vote
    assert euros in vote
    assert rules.SERIES_YEARS == 3
    assert "au moins trois années de suite" in vote
    revenue = words_of(content, page.HEADINGS[page.REVENUE_FAR_FROM_FORECAST])
    assert percent[len("plus de ") :] in revenue
    assert f"{rules.REVENUE_TOTAL_POINTS} point de PIB".replace(".", ",") in revenue
    disagree = words_of(content, page.HEADINGS[page.RULES_DISAGREE])
    assert f"{rules.DISAGREEMENT_POINTS} point".replace(".", ",") in disagree
    assert euros in words_of(content, page.HEADINGS[page.NO_VOTED_CREDITS])
    assert len(rules.PROGRAMMES_WITH_NO_VOTE_IN_SOURCE[2010]) == 10


def test_a_programme_shows_its_last_year_its_gap_in_words_and_its_label() -> None:
    content = PAGE.content(read_marts(PAGE))

    with_funds = entry_of(content, "Programme 203")
    guarantees = entry_of(content, "Programme 114")

    assert (with_funds.period, with_funds.label) == ("2021 à 2023", None)
    assert figures_of(with_funds) == {
        "Voté en 2023": "4,0 Md€",
        "Dépensé en 2023": "8,0 Md€",
        "Écart avec le vote": "4,0 Md€ de plus, soit 100,0 %",
        "Écart sans les fonds de concours": "100,0 M€ de plus, soit 2,5 %",
    }
    assert guarantees.label == "garanties"
    assert figures_of(guarantees)["Écart avec le vote"] == "800,0 M€ de moins, soit 32,0 %"
    assert figures_of(guarantees)["Écart sans les fonds de concours"] == "non disponible"


def test_a_year_whose_rules_disagree_says_which_ones_and_gives_the_unit_of_each_gap() -> None:
    entry = entry_of(PAGE.content(read_marts(PAGE)), "Au-dessus")

    assert entry.period == "2022"
    assert entry.title == (
        "Au-dessus de la référence : solde public (A) et solde primaire (B) ; "
        "au-dessous : croissance (C)"
    )
    assert [fact.value for fact in entry.figures] == [
        "0,56 point de PIB de plus",
        "1,46 point de PIB de plus",
        "1,28 point de croissance de moins",
    ]


@pytest.mark.parametrize(
    ("title", "voted", "spent"),
    [
        pytest.param("Programme 854", "Voté en 2010", "Dépensé en 2010", id="one-year"),
        pytest.param("Programme 356", "Voté de 2020 à 2021", "Dépensé en 2020", id="a-run"),
    ],
)
def test_a_programme_with_no_vote_has_no_percent_and_is_not_said_to_lack_an_authorisation(
    title: str, voted: str, spent: str
) -> None:
    entry = entry_of(PAGE.content(read_marts(PAGE)), title)

    figures = figures_of(entry)

    assert list(figures) == [voted, spent, "Écart en pourcentage"]
    assert figures[voted] == "aucun crédit"
    assert figures["Écart en pourcentage"] == "non calculable, car aucun crédit n’était voté"
    assert entry.note is not None
    assert "Cette liste ne montre pas des dépenses faites sans autorisation." in str(entry.note)


@pytest.mark.parametrize(
    ("voted_files", "sources"),
    [
        pytest.param(["voted-2020", None], ["voted-2020"], id="one-file"),
        pytest.param(["voted-2020", "lfi-2019-voted"], [], id="two-files"),
        pytest.param([None, None], [], id="no-file"),
    ],
)
def test_a_programme_with_no_vote_names_the_voted_file_only_when_its_budget_part_has_one(
    voted_files: list[str | None], sources: list[str]
) -> None:
    marts = read_marts(PAGE)
    programmes = pd.DataFrame(
        {"year": [2020, 2020], "budget_part": ["CCF", "CCF"], "voted_source_id": voted_files}
    )

    content = PAGE.content(with_rows(marts, VOTED_FILES, programmes))

    named = rows_of(marts, HIGHLIGHTS).set_index("programme_code").loc["827", "source_ids"]
    links = [p for p in entry_of(content, "Programme 827").links.parts if isinstance(p, SourceLink)]
    assert [link.source_id for link in links] == [named, *sources]


def test_the_voted_file_of_a_run_is_the_one_of_the_year_shown() -> None:
    marts = read_marts(PAGE)
    programmes = pd.DataFrame(
        {
            "year": [2020, 2021],
            "budget_part": ["BG", "BG"],
            "voted_source_id": ["voted-2020", "voted-2021"],
        }
    )

    content = PAGE.content(with_rows(marts, VOTED_FILES, programmes))

    links = [p for p in entry_of(content, "Programme 356").links.parts if isinstance(p, SourceLink)]
    assert [link.source_id for link in links] == ["execution-2020", "voted-2020"]


def test_the_file_of_the_page_gives_the_year_of_the_figures_of_each_entry() -> None:
    (download,) = PAGE.content(read_marts(PAGE)).downloads
    frame = download.rows.set_index("programme")

    assert frame.loc[
        "356", ["premiere_annee", "derniere_annee", "annee_des_chiffres"]
    ].to_list() == [
        2020,
        2021,
        2020,
    ]
    assert frame.loc["203", "annee_des_chiffres"] == 2023


def test_a_voted_file_that_the_mart_already_names_is_linked_once() -> None:
    marts = read_marts(PAGE)
    programmes = pd.DataFrame(
        {"year": [2010], "budget_part": ["CCF"], "voted_source_id": ["voted-2011-ccf"]}
    )

    content = PAGE.content(with_rows(marts, VOTED_FILES, programmes))

    links = [p for p in entry_of(content, "Programme 854").links.parts if isinstance(p, SourceLink)]
    assert [link.source_id for link in links] == ["execution-2010-ccf-cp", "voted-2011-ccf"]


@pytest.mark.parametrize(
    ("codes", "said"),
    [
        pytest.param(["337", "217", "114"], True, id="both-programmes"),
        pytest.param(["337", "203", "114"], False, id="one-programme"),
    ],
)
def test_the_page_names_the_transfer_only_when_its_two_programmes_are_in_the_list(
    codes: list[str], said: bool
) -> None:
    marts = read_marts(PAGE)
    rows = rows_of(marts, HIGHLIGHTS).copy()
    rows.loc[rows["rule"] == page.FAR_FROM_VOTE, "programme_code"] = codes

    content = PAGE.content(with_rows(marts, HIGHLIGHTS, rows))

    text = words_of(content, page.HEADINGS[page.FAR_FROM_VOTE])
    assert ("337" in text and "217" in text) is said


@pytest.mark.parametrize("missing", [HIGHLIGHTS, VOTED_FILES], ids=["highlights", "spending"])
def test_the_page_says_that_a_mart_is_not_published_and_shows_no_list(missing: MartRef) -> None:
    content = PAGE.content({**read_marts(PAGE), missing: None})

    assert NOT_PUBLISHED in content.blocks
    assert content.sections == ()
    assert content.key_figures == ()
    assert content.downloads == ()
