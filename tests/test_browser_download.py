"""The download of a built page, in a browser: the file for the choices, its failure, no script."""

import csv
import io
from collections.abc import Iterator
from pathlib import Path

import pytest
from playwright.sync_api import Browser, Page

from core.publish.reader import MARTS_DIR_ENV
from tests.browser_support import browsing
from tests.download_support import FAMILY, FILTERS, ROWS, YEAR, build
from tests.sources_support import AMECO, MART, OPEN, PLAIN, write_mart
from web.model import Download

BOM = "\ufeff"


@pytest.fixture(scope="module")
def download_site(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Path]:
    """The page `depenses.html`, with two filters, built from fixture marts."""
    folder = tmp_path_factory.mktemp("browser-download")
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv(MARTS_DIR_ENV, str(folder / "marts"))
        write_mart(folder / "marts", MART, [AMECO, OPEN, PLAIN])
        yield build(folder / "site", Download("depenses", ROWS, FILTERS), YEAR, FAMILY)


@pytest.fixture(scope="module")
def free_site(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Path]:
    """The page `depenses.html`, with rows and no filter."""
    folder = tmp_path_factory.mktemp("browser-download-free")
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv(MARTS_DIR_ENV, str(folder / "marts"))
        write_mart(folder / "marts", MART, [AMECO, OPEN, PLAIN])
        yield build(folder / "site", Download("depenses", ROWS))


def taken(page: Page) -> tuple[str, str]:
    """Click the button and return the name and the text of the file that the browser saves."""
    with page.expect_download() as saved:
        page.get_by_role("button", name="Télécharger les données (CSV)").click()
    return saved.value.suggested_filename, Path(saved.value.path()).read_bytes().decode("utf-8")


def parsed(text: str) -> tuple[list[str], list[list[str]]]:
    """Split a file into its credit lines and its CSV rows, the header first."""
    assert text.startswith(BOM)
    lines = text.removeprefix(BOM).split("\r\n")
    credit = [line for line in lines if line.startswith("# ")]
    body = "\r\n".join(lines[len(credit) :])
    return credit, list(csv.reader(io.StringIO(body, newline="")))


def choose(page: Page, year: str, family: str) -> None:
    page.select_option("#filtre-annee", year)
    page.select_option("#filtre-famille", family)


def test_a_chosen_value_gives_its_rows_only_and_the_undo_gives_the_first_file_again(
    browser: Browser, download_site: Path
) -> None:
    with browsing(browser, download_site) as seen:
        page = seen.open("depenses.html")
        first_name, first = taken(page)
        all_rows = page.evaluate("shownRows()")

        choose(page, "2024", "Défense")
        name, text = taken(page)
        one_choice = page.evaluate("shownRows()")

        choose(page, "0", "tous")
        again_name, again = taken(page)
        undone_rows = page.evaluate("shownRows()")

    assert (first_name, name, again_name) == (
        "depenses.csv",
        "depenses-2024-defense.csv",
        "depenses.csv",
    )
    credit, rows = parsed(text)
    assert any("Licence : Creative Commons" in line and "CC BY 4.0" in line for line in credit)
    assert "# Identifiant : ameco-net-lending" in credit
    assert rows == [
        ["annee", "famille", "programme", "montant"],
        ["2024", "Défense", "Soutien, logistique", "-20.25"],
        ["2024", "Défense", "Ligne\nsuivante", "0.1"],
    ]
    assert one_choice["rows"] == [
        [2024, "Défense", "Soutien, logistique", -20.25],
        [2024, "Défense", "Ligne\nsuivante", 0.1],
    ]
    assert again == first
    assert undone_rows == all_rows
    assert len(all_rows["rows"]) == 4


def test_the_file_follows_rfc_4180_for_a_quote_a_comma_a_line_break_and_a_missing_value(
    browser: Browser, download_site: Path
) -> None:
    with browsing(browser, download_site) as seen:
        _, text = taken(seen.open("depenses.html"))

    body = text[text.index("annee,famille") :]
    assert body == (
        "annee,famille,programme,montant\r\n"
        '2023,Défense,"Équipement ""spécial""",1234.5\r\n'
        '2024,Défense,"Soutien, logistique",-20.25\r\n'
        '2024,"Éducation, culture",École,\r\n'
        '2024,Défense,"Ligne\nsuivante",0.1\r\n'
    )


def test_a_page_with_no_filter_gives_all_its_rows(browser: Browser, free_site: Path) -> None:
    with browsing(browser, free_site) as seen:
        name, text = taken(seen.open("depenses.html"))

    _, rows = parsed(text)
    assert name == "depenses.csv"
    assert [row[2] for row in rows[1:]] == [
        'Équipement "spécial"',
        "Soutien, logistique",
        "École",
        "Ligne\nsuivante",
    ]


@pytest.mark.parametrize(
    "answer",
    [{"status": 404, "body": "not found"}, {"status": 200, "body": "not json"}],
    ids=["the data file is missing", "the data file is not a table"],
)
def test_a_data_file_that_cannot_be_read_gives_one_sentence_and_no_file(
    browser: Browser, download_site: Path, answer: dict[str, object]
) -> None:
    with browsing(browser, download_site) as seen:
        seen.context.route("**/depenses.data.json", lambda route: route.fulfill(**answer))
        page = seen.open("depenses.html")
        page.get_by_role("button", name="Télécharger les données (CSV)").click()
        error = page.locator(".download-error")
        error.wait_for()

        assert error.inner_text() == (
            "Le fichier n’a pas pu être préparé : les données de la page ne se sont pas chargées."
        )


def test_without_javascript_there_is_no_button_and_the_block_links_the_datasets(
    browser: Browser, download_site: Path
) -> None:
    with browsing(browser, download_site, java_script_enabled=False) as seen:
        page = seen.open("depenses.html")

        assert page.locator(".download:visible").count() == 0
        link = page.get_by_role("link", name="sam-bot/public-money-core")
        assert (
            link.get_attribute("href")
            == "https://huggingface.co/datasets/sam-bot/public-money-core"
        )


def test_the_button_is_a_target_of_24_px_with_a_visible_focus_and_asks_for_no_other_host(
    browser: Browser, download_site: Path
) -> None:
    with browsing(browser, download_site) as seen:
        page = seen.open("depenses.html")
        button = page.get_by_role("button", name="Télécharger les données (CSV)")
        box = button.bounding_box()
        button.focus()
        outline = button.evaluate("(b) => getComputedStyle(b).outlineStyle")

        assert box and box["width"] >= 24 and box["height"] >= 24
        assert outline == "solid"
        assert seen.foreign == []
        assert seen.problems == []
