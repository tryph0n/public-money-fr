"""The downloads of a built page, in a browser: the files, the table that follows the choices."""

import csv
import io
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pandas as pd
import pytest
from playwright.sync_api import Browser, Page

from core.publish.reader import MARTS_DIR_ENV
from tests.browser_support import MARKS, browsing, wait_for_charts
from tests.download_support import (
    FAMILY,
    FILTERS,
    OTHER_MART,
    YEAR,
    bars,
    build,
    page_with,
    plain_table,
    two_files,
    with_chart,
)
from tests.sources_support import AMECO, MART, OPEN, PLAIN, write_mart
from web.model import Column, Download, Row, Table

BOM = "\ufeff"
SPENDING_BUTTON = "Télécharger\u00a0: Dépenses par programme (CSV)"
REVENUE_BUTTON = "Télécharger\u00a0: Recettes de chaque année (CSV)"
SENTENCE = (
    "Le fichier n’a pas pu être préparé\u00a0: les données de la page ne se sont pas chargées."
)


@pytest.fixture(scope="module")
def download_site(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Path]:
    """The page `depenses.html`: a chart and a keyed table that follow two controls, two files."""
    folder = tmp_path_factory.mktemp("browser-download")
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv(MARTS_DIR_ENV, str(folder / "marts"))
        write_mart(folder / "marts", MART, [AMECO, OPEN])
        write_mart(folder / "marts", OTHER_MART, [PLAIN])
        yield build(folder / "site", with_chart(*two_files()))


def taken(page: Page, button: str) -> tuple[str, str]:
    """Click the button and return the name and the text of the file that the browser saves."""
    with page.expect_download() as saved:
        page.get_by_role("button", name=button).click()
    return saved.value.suggested_filename, Path(saved.value.path()).read_bytes().decode("utf-8")


def rows_of(text: str) -> list[list[str]]:
    """Return the rows of a file with the header first, read as pandas reads it (`comment="#"`)."""
    assert text.startswith(BOM)
    lines = text.removeprefix(BOM).split("\r\n")
    start = next(place for place, line in enumerate(lines) if not line.startswith("# "))
    return list(csv.reader(io.StringIO("\r\n".join(lines[start:]), newline="")))


def shown(page: Page) -> dict[str, list[str]]:
    """Return what the page shows of the programmes: the rows of the table and the chart."""
    return {
        "table": sorted(page.locator("tbody tr:visible th").all_inner_texts()),
        "chart": sorted(
            page.evaluate(
                f"() => [...document.querySelectorAll('.chart {MARKS}')].map((m) => m.textContent)"
            )
        ),
    }


def wait_for_rows(page: Page, count: int) -> None:
    """Wait until the table shows `count` rows and the chart draws as many marks."""
    page.wait_for_function(
        f"""(count) => document.querySelectorAll('tbody tr:not([hidden])').length === count
            && document.querySelectorAll('.chart {MARKS}').length === count""",
        arg=count,
    )


def choose(page: Page, year: str, family: str) -> None:
    page.select_option("#filtre-annee", year)
    page.select_option("#filtre-famille", family)


def test_the_table_the_chart_and_the_file_keep_the_same_rows_for_a_choice_and_for_its_undo(
    browser: Browser, download_site: Path
) -> None:
    with browsing(browser, download_site) as seen:
        page = seen.open("depenses.html")
        wait_for_charts(page)
        everything = shown(page)
        first_name, first = taken(page, SPENDING_BUTTON)

        choose(page, "2024", "Défense")
        wait_for_rows(page, 2)
        one_choice = shown(page)
        name, text = taken(page, SPENDING_BUTTON)

        choose(page, "2023", "Éducation, culture")
        wait_for_rows(page, 0)
        none_kept = page.locator(".table-empty").inner_text()

        choose(page, "0", "tous")
        wait_for_rows(page, 4)
        undone = shown(page)
        status_after = page.locator(".table-status").inner_text()
        again_name, again = taken(page, SPENDING_BUTTON)

    assert (first_name, name, again_name) == (
        "depenses.csv",
        "depenses-2024-defense.csv",
        "depenses.csv",
    )
    assert everything["table"] == sorted(
        ["Équipement «\u00a0spécial\u00a0»", "Soutien, logistique", "École", "C# et F#"]
    ), "the table sets the straight quotes as guillemets; the file keeps the value as it is"
    assert one_choice["table"] == sorted(["Soutien, logistique", "C# et F#"])
    assert one_choice["chart"] == one_choice["table"]
    assert sorted(row[2] for row in rows_of(text)[1:]) == one_choice["table"]
    assert none_kept == "Aucune ligne ne correspond à vos choix."
    assert status_after == "Graphique\u00a01\u00a0: 4 lignes"
    assert undone == everything
    assert again == first


def test_the_button_under_a_chart_gives_the_file_of_the_list_of_the_page(
    browser: Browser, download_site: Path
) -> None:
    with browsing(browser, download_site) as seen:
        page = seen.open("depenses.html")
        choose(page, "2024", "Défense")

        under_the_chart = taken(page, "Télécharger (CSV)\u00a0: Dépenses par programme")

        assert under_the_chart == taken(page, SPENDING_BUTTON)


def test_the_file_follows_rfc_4180_and_a_hash_does_not_cut_a_row_for_a_reader_of_comments(
    browser: Browser, download_site: Path
) -> None:
    with browsing(browser, download_site) as seen:
        _, text = taken(seen.open("depenses.html"), SPENDING_BUTTON)

    assert text.startswith(
        BOM + "# Argent public, page « Dépenses », fichier « Dépenses par programme »"
    )
    body = text[text.index("annee,mission") :]
    assert body == (
        "annee,mission,programme,montant\r\n"
        '2023,Défense,"Équipement ""spécial""",1234.5\r\n'
        '2024,Défense,"Soutien, logistique",-20.25\r\n'
        '2024,"Éducation, culture",École,\r\n'
        '2024,Défense,"C# et F#",0.1\r\n'
    )
    read = pd.read_csv(io.BytesIO(text.encode("utf-8")), comment="#")
    assert read["programme"].tolist() == [
        'Équipement "spécial"',
        "Soutien, logistique",
        "École",
        "C# et F#",
    ]


def test_a_file_with_no_filter_gives_all_its_rows_whatever_the_choices_and_its_own_credit(
    browser: Browser, download_site: Path
) -> None:
    with browsing(browser, download_site) as seen:
        page = seen.open("depenses.html")
        choose(page, "2024", "Défense")
        name, text = taken(page, REVENUE_BUTTON)

    assert name == "recettes.csv"
    assert rows_of(text) == [
        ["annee", "recettes"],
        ["2022", "10.5"],
        ["2023", "11"],
        ["2024", "12.25"],
    ]
    assert "# Identifiant et dates : plain-file" in text and "ameco-net-lending" not in text


def test_the_name_and_the_rows_of_a_file_come_from_the_choices_made_at_the_click(
    browser: Browser, download_site: Path
) -> None:
    held: list[Any] = []
    with browsing(browser, download_site) as seen:
        seen.context.route("**/depenses.depenses.data.json", lambda route: held.append(route))
        page = seen.open("depenses.html")
        choose(page, "2023", "tous")

        with page.expect_download() as saved:
            with page.expect_request("**/depenses.depenses.data.json"):
                page.get_by_role("button", name=SPENDING_BUTTON).click()
            page.select_option("#filtre-annee", "2024")
            held[0].fallback()
        text = Path(saved.value.path()).read_bytes().decode("utf-8")

    assert saved.value.suggested_filename == "depenses-2023.csv"
    assert {row[0] for row in rows_of(text)[1:]} == {"2023"}


@pytest.mark.parametrize(
    "answer",
    [{"status": 404, "body": "not found"}, {"status": 200, "body": "not json"}],
    ids=["the data file is missing", "the data file is not a table"],
)
def test_an_unreadable_data_file_gives_one_sentence_and_no_file_and_a_later_success_clears_it(
    browser: Browser, download_site: Path, answer: dict[str, object]
) -> None:
    with browsing(browser, download_site) as seen:
        broken = [True]

        def respond(route: Any) -> None:
            if broken[0]:
                route.fulfill(**answer)
            else:
                route.fallback()

        seen.context.route("**/depenses.recettes.data.json", respond)
        page = seen.open("depenses.html")
        saved: list[object] = []
        page.on("download", saved.append)
        page.get_by_role("button", name=REVENUE_BUTTON).click()
        error = page.locator(".download-error:visible")
        error.wait_for()

        assert error.inner_text() == SENTENCE
        assert saved == []
        assert page.locator(".download-error:visible").count() == 1

        broken[0] = False
        name, _ = taken(page, REVENUE_BUTTON)
        assert name == "recettes.csv"
        assert page.locator(".download-error:visible").count() == 0


def test_without_javascript_there_is_no_button_every_row_shows_and_the_block_links_the_datasets(
    browser: Browser, download_site: Path
) -> None:
    with browsing(browser, download_site, java_script_enabled=False) as seen:
        page = seen.open("depenses.html")

        assert page.locator(".download-list:visible").count() == 0
        assert page.locator("tbody tr:visible").count() == 4
        link = page.get_by_role(
            "link", name="le jeu de données sam-bot/public-money-core sur Hugging Face"
        )
        assert (
            link.get_attribute("href")
            == "https://huggingface.co/datasets/sam-bot/public-money-core"
        )


def test_the_buttons_are_targets_of_24_px_with_a_visible_focus_and_ask_for_no_other_host(
    browser: Browser, download_site: Path
) -> None:
    with browsing(browser, download_site) as seen:
        page = seen.open("depenses.html")
        wait_for_charts(page)
        buttons = page.locator(".download button")
        sizes = [button.bounding_box() for button in buttons.all()]
        buttons.first.focus()
        outline = buttons.first.evaluate("(b) => getComputedStyle(b).outlineStyle")

        assert len(sizes) == 3, "one beside the chart, two in the block of sources"
        assert all(box and box["width"] >= 24 and box["height"] >= 24 for box in sizes)
        assert outline == "solid"
        assert seen.foreign == []
        assert seen.problems == []


def long_table_site(tmp_path: Path, *others: Table) -> Path:
    """A page with a table of 60 rows: the family alternates in 2023 (45 rows), 2024 has 15.

    The tables of `others` come after the chart that holds it.
    """
    keys = [
        {"annee": 2023, "famille": "Défense" if n % 2 else "Éducation, culture"} for n in range(45)
    ] + [{"annee": 2024, "famille": "Défense"} for _ in range(15)]
    table = Table(
        "Ligne",
        (Column("Montant", 1),),
        tuple(Row(f"ligne {n}", (float(n),), keys=key) for n, key in enumerate(keys)),
        row_name="programme",
    )
    frame = (
        pd.DataFrame(keys).rename(columns={"famille": "mission"}).assign(programme="x", montant=1.0)
    )
    page_object = page_with(
        (bars(table, YEAR, FAMILY), *others),
        (Download("depenses", "Lignes", frame, (MART,), FILTERS),),
    )
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv(MARTS_DIR_ENV, str(tmp_path / "marts"))
        write_mart(tmp_path / "marts", MART, [AMECO, OPEN])
        return build(tmp_path / "site", page_object)


def table_state(page: Page) -> tuple[list[str], str, str]:
    """The names of the rows on the screen, the text of the button ('' when none), the status."""
    names = page.locator("tbody tr:visible th").all_inner_texts()
    more = page.locator(".table-more button > span:first-child")
    button = more.inner_text() if more.count() and more.is_visible() else ""
    status = page.locator(".table-status")
    return names, button, status.inner_text() if status.count() else ""


def test_the_caption_of_a_table_and_the_name_of_its_button_say_the_choices_and_their_undo(
    browser: Browser, tmp_path: Path
) -> None:
    site = long_table_site(tmp_path)

    def words(page: Page) -> tuple[str, str]:
        caption = page.locator("caption").text_content() or ""
        return caption, page.locator(".table-more button .visually-hidden").text_content() or ""

    with browsing(browser, site) as seen:
        page = seen.open("depenses.html")
        opening = words(page)
        page.select_option("#filtre-annee", "2024")
        page.select_option("#filtre-famille", "Défense")
        chosen = words(page)
        page.select_option("#filtre-annee", "0")
        page.select_option("#filtre-famille", "tous")
        undone = words(page)

    title = "Graphique\u00a01 – Les barres"
    assert opening == (title, f"\u00a0: {title}")
    assert chosen == (f"{title}, 2024, Défense", f"\u00a0: {title}, 2024, Défense")
    assert undone == opening


@pytest.mark.parametrize("width", [390, 1280], ids=["phone", "wide"])
def test_a_long_table_shows_its_first_rows_and_the_button_follows_the_filters_and_their_undo(
    browser: Browser, tmp_path: Path, width: int
) -> None:
    """Filter, button, other filter, undo, back: the rows are a function of the filters alone.

    A row that a filter left out never comes back with the button. A phone lays the rows out in
    another way than a wide screen.
    """
    site = long_table_site(tmp_path)
    with browsing(browser, site, viewport={"width": width, "height": 800}) as seen:
        page = seen.open("depenses.html")
        opening = table_state(page)
        page.select_option("#filtre-famille", "Défense")
        defense = table_state(page)
        page.get_by_role("button", name="Afficher les 27 autres lignes").click()
        defense_all = table_state(page)
        focused = page.evaluate("document.activeElement.querySelector('th')?.textContent")
        page.select_option("#filtre-annee", "2024")
        in_2024 = table_state(page)
        page.select_option("#filtre-annee", "0")
        undone = table_state(page)
        page.select_option("#filtre-famille", "tous")
        back = table_state(page)

    names = lambda n: [f"ligne {i}" for i in n]  # noqa: E731
    even = [n for n in range(60) if n >= 45 or n % 2]
    assert opening[:2] == (names(range(10)), "Afficher les 50 autres lignes")
    assert defense[:2] == (names(even[:10]), "Afficher les 27 autres lignes")
    assert defense_all[0] == names(even), "all the rows of the filter and none that it left out"
    assert defense_all[1] == ""
    assert focused == f"ligne {even[10]}", "the first row that the button showed"
    assert in_2024[0] == names(range(45, 55)), "a new choice starts again on its first rows"
    assert in_2024[1] == "Afficher les 5 autres lignes"
    assert undone == defense, "the undo gives back the same rows, button and status"
    assert back == (*opening[:2], "Graphique\u00a01\u00a0: 60 programmes"), "no choice is left"


def test_a_choice_writes_one_status_text_for_each_table_that_follows_it_and_none_for_another(
    browser: Browser, tmp_path: Path
) -> None:
    by_year = Table(
        "Mois",
        (Column("Montant", 1),),
        tuple(
            Row(f"mois {n}", (1.0,), keys={"annee": year})
            for n, year in enumerate((2023, 2024, 2024))
        ),
        caption="Les mois de chaque année",
        row_name="mois",
    )
    site = long_table_site(tmp_path, by_year)
    with browsing(browser, site) as seen:
        page = seen.open("depenses.html")
        page.evaluate(
            """() => {
                window.written = [];
                for (const status of document.querySelectorAll('.table-status')) {
                    new MutationObserver(() => written.push(status.textContent)).observe(status,
                        {childList: true, characterData: true, subtree: true});
                }
            }"""
        )
        at_opening = page.get_by_role("status").all_inner_texts()
        page.select_option("#filtre-famille", "Éducation, culture")
        after_family = page.evaluate("written.splice(0)")
        page.select_option("#filtre-annee", "2024")
        after_year = page.evaluate("written.splice(0)")
        empty = [message.is_visible() for message in page.locator(".table-empty").all()]

    assert at_opening == ["", ""]
    assert after_family == ["Graphique\u00a01, É\u00a0: 23 programmes"]
    assert after_year == [
        "Graphique\u00a01, 2024, É\u00a0: 0 programme",
        "Tableau\u00a01, 2024\u00a0: 2 mois",
    ]
    assert empty == [True, False]


def test_a_table_with_no_choice_has_its_button_on_a_page_with_a_download(
    browser: Browser, tmp_path: Path
) -> None:
    static = Table(
        "Ligne",
        (Column("Montant", 1),),
        tuple(Row(f"ligne {n}", (float(n),)) for n in range(50)),
        caption="Cinquante lignes",
    )
    page_object = page_with(
        (static, bars(plain_table(), YEAR, FAMILY)), (two_files()[0],), (MART, OTHER_MART)
    )
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv(MARTS_DIR_ENV, str(tmp_path / "marts"))
        write_mart(tmp_path / "marts", MART, [AMECO, OPEN])
        site = build(tmp_path / "site", page_object)

    with browsing(browser, site) as seen:
        page = seen.open("depenses.html")
        state = table_state(page)

    first_rows = [f"ligne {n}" for n in range(10)]
    assert state[0] == [*first_rows, "Défense"], "then the table of the chart"
    assert state[1] == "Afficher les 40 autres lignes"


def test_on_paper_the_rows_behind_the_button_print_and_the_rows_a_filter_left_out_do_not(
    browser: Browser, tmp_path: Path
) -> None:
    site = long_table_site(tmp_path)
    with browsing(browser, site) as seen:
        page = seen.open("depenses.html")
        page.select_option("#filtre-famille", "Défense")
        on_screen = table_state(page)[0]
        assert len(on_screen) == 10

        page.emulate_media(media="print")

        names = page.locator("tbody tr:visible th").all_inner_texts()
        assert len(names) == 37
        assert "ligne 0" not in names
        assert "ligne 1" in names
