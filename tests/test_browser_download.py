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
SPENDING_BUTTON = "Télécharger : Dépenses par programme (CSV)"
REVENUE_BUTTON = "Télécharger : Recettes de chaque année (CSV)"
SENTENCE = "Le fichier n’a pas pu être préparé : les données de la page ne se sont pas chargées."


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
        sentence_after = page.locator(".table-empty").inner_text()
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
    assert sentence_after == "4 lignes affichées."
    assert undone == everything
    assert again == first


def test_the_button_under_a_chart_gives_the_file_of_the_list_of_the_page(
    browser: Browser, download_site: Path
) -> None:
    with browsing(browser, download_site) as seen:
        page = seen.open("depenses.html")
        choose(page, "2024", "Défense")

        under_the_chart = taken(page, "Télécharger (CSV) : Dépenses par programme")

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


def test_a_table_is_boxed_only_while_the_choices_keep_more_than_40_rows(
    browser: Browser, tmp_path: Path
) -> None:
    keys = [{"annee": 2023 if n < 45 else 2024, "famille": "Défense"} for n in range(50)]
    table = Table(
        "Ligne",
        (Column("Montant", 1),),
        tuple(Row(f"ligne {n}", (float(n),), keys=key) for n, key in enumerate(keys)),
    )
    frame = (
        pd.DataFrame(keys).rename(columns={"famille": "mission"}).assign(programme="x", montant=1.0)
    )
    page_object = page_with(
        (bars(table, YEAR, FAMILY),), (Download("depenses", "Lignes", frame, (MART,), FILTERS),)
    )
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv(MARTS_DIR_ENV, str(tmp_path / "marts"))
        write_mart(tmp_path / "marts", MART, [AMECO, OPEN])
        site = build(tmp_path / "site", page_object)

    with browsing(browser, site) as seen:
        page = seen.open("depenses.html")
        box = page.locator(".table-scroll")
        sign = page.locator(".table-more")

        def state() -> tuple[str | None, bool, str]:
            return box.get_attribute("class"), sign.is_visible(), sign.inner_text()

        at_opening = state()
        page.select_option("#filtre-annee", "2024")
        small = state()
        page.select_option("#filtre-annee", "0")
        undone = state()

    scrolls = "50 lignes : faites défiler le tableau pour voir la suite."
    assert (at_opening, small, undone) == (
        ("table-scroll long", True, scrolls),
        ("table-scroll", False, "5 lignes : faites défiler le tableau pour voir la suite."),
        ("table-scroll long", True, scrolls),
    )


def test_a_table_with_no_choice_keeps_its_box_on_a_page_with_a_download(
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
        classes = page.locator(".table-scroll").first.get_attribute("class")

    assert classes == "table-scroll long"
