"""The lists of findings in a browser: a button for the rest, a search and the choice of a list."""

from pathlib import Path

import pytest
from playwright.sync_api import Browser, Page

from tests.browser_support import browsing
from web.model import Content, Entries, Entry, Fact, Paragraph, Section, Site
from web.model import Page as SitePage
from web.pages.ecarts_marquants import PAGE as GAPS
from web.writer import write_site

LIST_A = "Liste A"
LIST_B = "Liste B"
TITLES_A = ["Éducation 1", "Éducation 2", "Éducation 3", "Éducation 4", "Éducation 5"]
TITLES_A += ["Défense 6", "Défense 7"]
TITLES_B = ["Défense 8", "Santé 9", "Santé 10"]
TITLES_APART = ["Défense 11", "Total 12"]
EVERY_TITLE = [*TITLES_A, *TITLES_B, *TITLES_APART]


def entries(titles: list[str], **options: object) -> Entries:
    return Entries(
        tuple(
            Entry("2020", title, (Fact("Écart", "1 €"),), Paragraph("Voir le fichier."))
            for title in titles
        ),
        **options,  # type: ignore[arg-type]
    )


def write_lists(sections: tuple[Section, ...], folder: Path) -> None:
    content = Content(sections=sections)
    home = SitePage("index.html", "Accueil", lambda _: content)
    write_site(Site(home=home, menu=()), {home.path: content}, folder)


@pytest.fixture
def lists(tmp_path: Path) -> Path:
    write_lists(
        (
            Section(LIST_A, (entries(TITLES_A, first=5),)),
            Section(LIST_B, (entries(TITLES_B, first=5),)),
            Section("Anomalies", (entries(TITLES_APART, apart=True),)),
        ),
        tmp_path,
    )
    return tmp_path


def visible(page: Page) -> list[str]:
    items = page.locator(".entries li")
    return [
        items.nth(n).locator("h3").inner_text().removeprefix("2020").strip()
        for n in range(items.count())
        if items.nth(n).is_visible()
    ]


def test_a_list_shows_five_entries_then_a_button_for_the_rest(
    browser: Browser, lists: Path
) -> None:
    with browsing(browser, lists, viewport={"width": 1280, "height": 900}) as seen:
        page = seen.open("index.html")

        assert visible(page)[:5] == TITLES_A[:5]
        assert [t for t in visible(page) if t in TITLES_A] == TITLES_A[:5]
        page.get_by_role("button", name="Afficher les 2 autres entrées").click()

        assert [t for t in visible(page) if t in TITLES_A] == TITLES_A
        assert not page.locator("p.table-more").first.is_visible()


def test_a_phone_shows_three_entries_first(browser: Browser, lists: Path) -> None:
    with browsing(browser, lists, viewport={"width": 390, "height": 844}) as seen:
        page = seen.open("index.html")

        assert [t for t in visible(page) if t in TITLES_A] == TITLES_A[:3]
        page.get_by_role("button", name="Afficher les 4 autres entrées").click()
        assert [t for t in visible(page) if t in TITLES_A] == TITLES_A


@pytest.mark.parametrize(
    ("query", "choice", "said"),
    [
        pytest.param(
            "",
            "Toutes les listes",
            "",
            id="no search nor choice",
        ),
        pytest.param(
            "defense",
            "Toutes les listes",
            "3 écarts sur 10 dans les 2 listes et 1 anomalie des fichiers",
            id="all lists and an anomaly",
        ),
        pytest.param(
            "defense", LIST_B, "1 écart sur 3 dans la liste «\u00a0Liste B\u00a0»", id="one list"
        ),
        pytest.param(
            "sante",
            LIST_A,
            "Aucun écart sur 7 dans la liste «\u00a0Liste A\u00a0»\u00a0: 2 dans les autres listes",
            id="a result only in other lists",
        ),
        pytest.param(
            "zzz", "Toutes les listes", "Aucun écart sur 10 dans les 2 listes", id="no result"
        ),
        pytest.param(
            "total",
            "Toutes les listes",
            "Aucun écart sur 10 dans les 2 listes et 1 anomalie des fichiers",
            id="only an anomaly",
        ),
    ],
)
def test_the_count_names_what_it_counts(
    browser: Browser, lists: Path, query: str, choice: str, said: str
) -> None:
    with browsing(browser, lists, viewport={"width": 800, "height": 900}) as seen:
        page = seen.open("index.html")

        page.get_by_label("Liste", exact=True).select_option(label=choice)
        page.get_by_role("searchbox").fill(query)

        assert page.locator(".entry-status").text_content() == said


@pytest.mark.parametrize("typed", ["defense", "DÉFENSE", "Défense", "dEfEnSe"])
def test_a_word_without_its_accents_or_capitals_finds_the_same_entries(
    browser: Browser, lists: Path, typed: str
) -> None:
    with browsing(browser, lists) as seen:
        page = seen.open("index.html")

        page.get_by_role("searchbox").fill(typed)

        assert visible(page) == ["Défense 6", "Défense 7", "Défense 8", "Défense 11"]


@pytest.mark.parametrize(
    ("typed", "found"),
    [
        pytest.param(
            "l'eau", ["2019 à 2022 Politique de l’eau"], id="the apostrophe of the keyboard"
        ),
        pytest.param("2021", ["2019 à 2022 Politique de l’eau"], id="a year inside a period"),
        pytest.param("prévu", ["2020 Forêt"], id="the name of a figure"),
        pytest.param("réserve", [], id="a word of the note"),
        pytest.param("fichier", [], id="a word of the links"),
    ],
)
def test_the_search_reads_the_heading_the_years_and_the_figures_of_an_entry(
    browser: Browser, tmp_path: Path, typed: str, found: list[str]
) -> None:
    links = Paragraph("Voir le fichier.")
    water = Entry(
        "2019 à 2022",
        "Politique de l’eau",
        (Fact("Écart", "1 €"),),
        links,
        note=Paragraph("Une réserve."),
        years=(2019, 2020, 2021, 2022),
    )
    forest = Entry("2020", "Forêt", (Fact("Prévu", "2 €"),), links)
    write_lists((Section(LIST_A, (Entries((water, forest)),)),), tmp_path)
    with browsing(browser, tmp_path) as seen:
        page = seen.open("index.html")

        page.get_by_role("searchbox").fill(typed)

        assert page.locator(".entries li:visible h3").all_text_contents() == found


def test_a_search_shows_every_match_behind_the_button_and_a_cleared_one_gives_back_the_first(
    browser: Browser, lists: Path
) -> None:
    with browsing(browser, lists, viewport={"width": 1280, "height": 900}) as seen:
        page = seen.open("index.html")
        before = visible(page)

        page.get_by_role("searchbox").fill("defense")
        assert [t for t in visible(page) if t in TITLES_A] == ["Défense 6", "Défense 7"]
        assert not page.get_by_role("button", name="Afficher").first.is_visible()
        page.get_by_role("searchbox").fill("")

        assert visible(page) == before
        assert page.get_by_role("button", name="Afficher les 2 autres entrées").is_visible()


def test_the_choice_of_a_list_shows_that_list_alone(browser: Browser, lists: Path) -> None:
    with browsing(browser, lists, viewport={"width": 1280, "height": 900}) as seen:
        page = seen.open("index.html")

        page.get_by_role("radio", name=LIST_B).check()

        assert visible(page) == TITLES_B


@pytest.mark.parametrize(("width", "radios", "select"), [(939, False, True), (940, True, False)])
def test_four_lists_are_one_select_under_940_px_and_radios_from_940_px(
    browser: Browser, lists: Path, width: int, radios: bool, select: bool
) -> None:
    with browsing(browser, lists, viewport={"width": width, "height": 900}) as seen:
        page = seen.open("index.html")

        assert page.get_by_role("radio", name=LIST_A).is_visible() is radios
        assert page.get_by_label("Liste", exact=True).is_visible() is select


def test_a_page_without_javascript_shows_every_entry_and_no_form(
    browser: Browser, lists: Path
) -> None:
    with browsing(browser, lists, java_script_enabled=False) as seen:
        page = seen.open("index.html")

        assert visible(page) == EVERY_TITLE
        assert page.get_by_role("searchbox").count() == 0


def test_paper_shows_every_entry_that_the_button_hides_on_the_screen(
    browser: Browser, lists: Path
) -> None:
    with browsing(browser, lists, viewport={"width": 1280, "height": 900}) as seen:
        page = seen.open("index.html")
        assert len(visible(page)) < len(EVERY_TITLE)

        page.emulate_media(media="print")

        assert visible(page) == EVERY_TITLE


def test_at_760_px_the_first_entry_of_the_page_starts_within_900_px_of_the_top(
    browser: Browser, site: Path
) -> None:
    with browsing(browser, site, viewport={"width": 760, "height": 900}) as seen:
        page = seen.open(GAPS.path)

        box = page.locator(".entries li").first.bounding_box()

        assert box is not None
        assert box["y"] + page.evaluate("window.scrollY") <= 900
