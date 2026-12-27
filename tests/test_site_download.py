"""The download of a page: what the build checks, and what it writes in the page and beside it."""

import dataclasses
import datetime
import json
from decimal import Decimal
from pathlib import Path

import pandas as pd
import pytest

from core.publish.reader import MARTS_DIR_ENV
from tests.download_support import FAMILY, FILTERS, ROWS, YEAR, build, page_of, settings_of
from tests.sources_support import AMECO, MART, OPEN, PLAIN, fixture_manifest, write_mart
from web.build import build_site
from web.download import DownloadError
from web.model import Download, Filter, Option, Select, Site
from web.pages import home


@pytest.fixture(autouse=True)
def marts_folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    folder = tmp_path / "marts"
    monkeypatch.setenv(MARTS_DIR_ENV, str(folder))
    write_mart(folder, MART, [AMECO, OPEN, PLAIN])
    return folder


def test_the_credit_lines_give_each_source_its_licence_its_change_and_its_date(
    tmp_path: Path,
) -> None:
    site = build(tmp_path / "site", Download("depenses", ROWS))

    credit = settings_of((site / "depenses.html").read_text(encoding="utf-8"))["credit"]

    assert all(line.startswith("# ") for line in credit)
    text = "\n".join(credit)
    assert (
        "# Licence : Creative Commons Attribution 4.0 International (CC BY 4.0), https://" in text
    )
    assert "# Crédit : Commission européenne" in text
    assert (
        "# Modifications faites par ce site : Kept one series and wrote one row per year." in text
    )
    assert "# Identifiant : ameco-net-lending\n" in text
    assert "# Identifiants" not in text
    assert "# Licence non déclarée par le producteur\n" in text
    assert (
        "# Identifiant et dates : plain-file (dernière mise à jour du producteur : 2026-03-01)"
        in text
    )
    assert "# Licence : Licence Ouverte v2.0 (Etalab), https://" in text
    assert "\u00a0" not in text


def test_the_data_file_holds_the_rows_as_they_are_next_to_the_page_with_a_relative_address(
    tmp_path: Path,
) -> None:
    site = build(tmp_path / "site", Download("depenses", ROWS, FILTERS), YEAR, FAMILY)

    found = settings_of((site / "depenses.html").read_text(encoding="utf-8"))
    data = json.loads((site / "depenses.data.json").read_text(encoding="utf-8"))

    assert found["data"] == "depenses.data.json"
    assert data["columns"] == ["annee", "famille", "programme", "montant"]
    assert data["rows"][0] == [2023, "Défense", 'Équipement "spécial"', 1234.5]
    assert data["rows"][1][3] == -20.25
    assert data["rows"][2][3] is None
    assert data["rows"][3][2] == "Ligne\nsuivante"


def test_values_of_every_kind_that_a_mart_holds_are_written_as_json(tmp_path: Path) -> None:
    rows = pd.DataFrame(
        {
            "entier": pd.array([1, None], dtype="Int16"),
            "texte": pd.array(["a", None], dtype="string"),
            "float": [float("nan"), 2.5],
            "montant": [Decimal("12.50"), Decimal("0.10")],
            "jour": [datetime.date(2024, 1, 2), None],
            "vrai": [True, False],
        }
    )
    site = build(tmp_path / "site", Download("depenses", rows))

    data = json.loads((site / "depenses.data.json").read_text(encoding="utf-8"))

    assert data["rows"] == [
        [1, "a", None, 12.5, "2024-01-02", True],
        [None, None, 2.5, 0.1, None, False],
    ]


def test_a_page_with_no_published_mart_has_no_download_and_no_data_file(tmp_path: Path) -> None:
    page, _ = page_of(None)
    empty = dataclasses.replace(page, marts=(dataclasses.replace(MART, table="absent"),))

    build_site(Site(home.PAGE, (empty,)), tmp_path / "site", fixture_manifest())

    html = (tmp_path / "site" / "depenses.html").read_text(encoding="utf-8")
    assert "download-settings" not in html and 'class="download"' not in html
    assert not (tmp_path / "site" / "depenses.data.json").exists()


def test_the_block_links_the_datasets_for_a_reader_without_javascript(tmp_path: Path) -> None:
    site = build(tmp_path / "site", Download("depenses", ROWS))

    html = (site / "depenses.html").read_text(encoding="utf-8")

    noscript = html[html.index("<noscript>") : html.index("</noscript>")]
    assert 'href="https://huggingface.co/datasets/sam-bot/public-money-core"' in noscript


NO_COLUMN = Select("mission", "Mission", (Option("x", "x"),), "x")
TEXT_YEAR = Select("annee", "Année", (Option("2024", "2024"),), "2024")
BIG = pd.DataFrame({"annee": [2**53 + 1], "famille": ["Défense"]})


@pytest.mark.parametrize(
    ("download", "controls", "message"),
    [
        (
            Download("depenses", ROWS, (Filter(NO_COLUMN),)),
            (NO_COLUMN,),
            "page 'depenses.html', filter 'mission': the rows of the download have no column",
        ),
        (
            Download("depenses", ROWS, (FILTERS[0],)),
            (YEAR, FAMILY),
            "page 'depenses.html', filter 'famille': a chart shows this control and the download "
            "leaves it out",
        ),
        (
            Download("depenses", ROWS, FILTERS),
            (YEAR,),
            "page 'depenses.html', filter 'famille': no chart of the page shows this control",
        ),
        (
            Download("depenses", ROWS, (Filter(TEXT_YEAR),)),
            (TEXT_YEAR,),
            "page 'depenses.html', filter 'annee': its options are texts and the column holds 2023",
        ),
        (
            Download("depenses", ROWS, (Filter(YEAR, unfiltered=1999), FILTERS[1])),
            (YEAR, FAMILY),
            "page 'depenses.html', filter 'annee': 1999 is not one of its options",
        ),
        (
            Download("depenses", ROWS, (FILTERS[0], FILTERS[0])),
            (YEAR,),
            "page 'depenses.html', filter 'annee': declared twice",
        ),
        (
            Download("depenses", BIG, FILTERS),
            (YEAR, FAMILY),
            "page 'depenses.html', column 'annee': 9007199254740993 is larger than 2**53",
        ),
        (
            Download("Dépenses 2024", ROWS),
            (),
            "page 'depenses.html': the download name 'Dépenses 2024'",
        ),
    ],
    ids=[
        "a filter on a column that the rows lack",
        "a control of a chart that the download leaves out",
        "a filter that no chart shows",
        "options of another kind than the column",
        "an unfiltered value that is not an option",
        "a filter declared twice",
        "an integer that the browser would round",
        "a name that is not ASCII",
    ],
)
def test_a_download_that_the_script_could_not_apply_stops_the_build_and_names_page_and_filter(
    tmp_path: Path, download: Download, controls: tuple[Select, ...], message: str
) -> None:
    with pytest.raises(DownloadError, match=message.replace("(", r"\(").replace("*", r"\*")):
        build(tmp_path / "site", download, *controls)

    assert not (tmp_path / "site").exists()


def test_a_download_on_a_page_with_no_block_of_sources_stops_the_build(tmp_path: Path) -> None:
    with pytest.raises(DownloadError, match="page 'depenses.html' declares a download and has no"):
        build(tmp_path / "site", Download("depenses", ROWS), marts=False)
