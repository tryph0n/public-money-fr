"""The downloads of a page: what the build checks, and what it writes in the page and beside it."""

import dataclasses
import datetime
import json
import re
from decimal import Decimal
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from core.publish.reader import MARTS_DIR_ENV
from tests.download_support import (
    FAMILY,
    FILTERS,
    OTHER_MART,
    REVENUE,
    SPENDING,
    YEAR,
    bars,
    build,
    credit_of,
    page_with,
    plain_table,
    settings_of,
    spending_table,
    two_files,
    with_chart,
    with_text,
)
from tests.site_support import complete, read
from tests.sources_support import AMECO, MART, NOT_THERE, OPEN, PLAIN, write_mart
from web.download import DownloadError, whole_file, whole_files
from web.model import (
    Column,
    Content,
    Download,
    Filter,
    MartRef,
    MethodPage,
    Option,
    Page,
    Reading,
    Row,
    Select,
    Table,
)
from web.pages.budget_tests import VOTED_ORDER, rule_marts, rules_content
from web.pages.rules import BudgetTest, Part, commitments, debt_arithmetic, forecast_realism
from web.writer import opening_rows, table_rows

OF_EACH_YEAR = tuple(Reading("De 1 à 2.", keys={"annee": year}) for year in (0, 2023, 2024))


@pytest.fixture(autouse=True)
def marts_folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    folder = tmp_path / "marts"
    monkeypatch.setenv(MARTS_DIR_ENV, str(folder))
    write_mart(folder, MART, [AMECO, OPEN])
    write_mart(folder, OTHER_MART, [PLAIN])
    return folder


def test_the_credit_of_each_file_names_the_sources_of_its_own_marts_with_a_link_each(
    tmp_path: Path,
) -> None:
    site = build(tmp_path / "site", with_chart(*two_files()))

    spending = credit_of(site, "depenses")
    revenue = credit_of(site, "recettes")

    assert "# Identifiant : ameco-net-lending, https://" in spending
    assert "# Identifiant : open-file, https://" in spending
    assert "plain-file" not in spending
    assert (
        "# Licence : Creative Commons Attribution 4.0 International (CC BY 4.0), https://"
        in spending
    )
    assert "# Crédit : Commission européenne" in spending
    assert "# Modifications (en anglais) : Kept one series and wrote one row per year." in spending
    assert "# Licence : Licence Ouverte v2.0 (Etalab), https://" in spending
    assert "Les lignes sont celles que la page affiche avec les choix du lecteur." in spending
    assert "# Licence non déclarée par le producteur\n" in revenue
    assert (
        "# Identifiant et dates : plain-file (dernière mise à jour du producteur : 2026-03-01), "
        "https://" in revenue
    )
    assert "ameco-net-lending" not in revenue and "open-file" not in revenue
    assert "». Ce fichier ne dépend d’aucun choix de la page.\n" in revenue
    assert all(line.startswith("# ") for line in (spending + revenue).split("\n"))
    assert "\u00a0" not in spending + revenue and "'" not in spending + revenue


def test_each_download_has_its_own_data_file_with_its_rows_and_a_relative_address(
    tmp_path: Path,
) -> None:
    site = build(tmp_path / "site", with_chart(*two_files()))

    settings = settings_of((site / "depenses.html").read_text(encoding="utf-8"))
    spending = json.loads((site / "depenses.depenses.data.json").read_text(encoding="utf-8"))
    revenue = json.loads((site / "depenses.recettes.data.json").read_text(encoding="utf-8"))

    assert [d["data"] for d in settings["downloads"]] == [
        "depenses.depenses.data.json",
        "depenses.recettes.data.json",
    ]
    assert spending["columns"] == ["annee", "ligne", "programme", "budget_vote_eur"]
    assert spending["rows"][0] == [2023, "Défense", 'Équipement "spécial"', 1234.5]
    assert spending["rows"][2][3] is None
    assert revenue == {
        "columns": ["annee", "budget_execute_eur"],
        "rows": [[2022, 10.5], [2023, 11.0], [2024, 12.25]],
    }
    assert settings["controls"] == [
        {
            "name": "annee",
            "element": "filtre-annee",
            "numeric": True,
            "unfiltered": 0,
            "follows": None,
        },
        {
            "name": "famille",
            "element": "filtre-famille",
            "numeric": False,
            "unfiltered": "tous",
            "follows": None,
        },
    ]
    assert [d["filters"] for d in settings["downloads"]] == [
        [
            {"control": "annee", "column": "annee"},
            {"control": "famille", "column": "ligne"},
        ],
        [],
    ]


def test_a_row_with_keys_carries_them_for_the_script(tmp_path: Path) -> None:
    site = build(tmp_path / "site", with_chart(*two_files()))

    html = (site / "depenses.html").read_text(encoding="utf-8")

    assert """data-keys='{"annee": 2024, "famille": "Défense"}'""" in html


def test_a_numpy_number_as_a_key_is_accepted_and_written_as_a_plain_number(tmp_path: Path) -> None:
    table = Table(
        "Programme",
        (Column("Montant (M€)", 2),),
        (Row("Défense", (1.0,), keys={"annee": np.int16(2024)}),),
    )
    page = page_with((bars(table, YEAR, FAMILY),), (one(),))

    site = build(tmp_path / "site", page)

    assert """data-keys='{"annee": 2024}'""" in (site / "depenses.html").read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("readings", "message"),
    [
        ((Reading("Tout."),), "its readings name none"),
        ((Reading("Tout.", keys={"mois": 1}),), "key 'mois': no control"),
        (OF_EACH_YEAR[:-1], "0 readings for the choice {'annee': 2024}, not one"),
        ((*OF_EACH_YEAR, Reading("Tout.")), "2 readings for the choice {'annee': 0}, not one"),
    ],
    ids=["no choice named", "a control that the chart lacks", "a choice with none", "with two"],
)
def test_a_choice_with_no_reading_or_with_two_stops_the_build_and_names_the_chart(
    tmp_path: Path, readings: tuple[Reading, ...], message: str
) -> None:
    drawn = dataclasses.replace(bars(plain_table(), YEAR, FAMILY), readings=readings)

    with pytest.raises(DownloadError, match=f"chart 'Les barres'.*{re.escape(message)}"):
        build(tmp_path / "site", page_with((drawn,), (one(),)))


def test_values_of_every_kind_that_a_mart_holds_are_written_as_json(tmp_path: Path) -> None:
    rows = pd.DataFrame(
        {
            "month": pd.array([1, None], dtype="Int16"),
            "line_label": pd.array(["a", None], dtype="string"),
            "voted_eur": [float("nan"), 2.5],
            "executed_eur": [Decimal("12.50"), Decimal("0.10")],
            "document_date": [datetime.date(2024, 1, 2), None],
            "is_marked": [True, False],
        }
    )
    page = with_text(Download("depenses", "Tout", rows, (MART,)))

    site = build(tmp_path / "site", page)

    data = json.loads((site / "depenses.depenses.data.json").read_text(encoding="utf-8"))
    assert data["rows"] == [
        [1, "a", None, 12.5, "2024-01-02", "oui"],
        [None, None, 2.5, 0.1, None, "non"],
    ]


def test_a_page_with_no_published_mart_has_no_download_and_no_data_file(tmp_path: Path) -> None:
    page = page_with((bars(plain_table()),), (), (NOT_THERE,))

    site = build(tmp_path / "site", page)

    assert "download-settings" not in (site / "depenses.html").read_text(encoding="utf-8")
    assert [path.name for path in site.glob("*.data.json")] == []


def test_a_page_with_a_chart_and_no_mart_needs_no_download(tmp_path: Path) -> None:
    page = page_with((bars(plain_table()),), (), ())

    site = build(tmp_path / "site", page)

    assert (site / "depenses.html").exists()


def test_the_page_of_a_test_collects_the_file_of_each_rule_with_its_own_credit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shown = complete(bars(plain_table()), "engagements")
    monkeypatch.setattr(commitments, "marts", lambda test: (MART,))
    monkeypatch.setattr(commitments, "part", lambda marts, test: Part("Le plan", (shown,)))
    monkeypatch.setattr(
        commitments,
        "downloads",
        lambda marts, test: (Download("engagements", "Engagements", SPENDING, (MART,)),),
    )
    monkeypatch.setattr(debt_arithmetic, "marts", lambda test: (OTHER_MART,))
    debt_table = Table(
        "Année", (Column("Dette (%)", 1),), (Row("2024", (110.0,)),), caption="La dette"
    )
    monkeypatch.setattr(
        debt_arithmetic, "part", lambda marts, test: Part("La dette", (debt_table,))
    )
    monkeypatch.setattr(forecast_realism, "part", lambda marts, test: Part("La croissance", ()))
    monkeypatch.setattr(
        debt_arithmetic,
        "downloads",
        lambda marts, test: (Download("dette", "Dette", SPENDING, (OTHER_MART,)),),
    )
    page = Page(
        "depenses.html",
        "Test 3",
        lambda marts: rules_content(marts, BudgetTest.EXECUTION, VOTED_ORDER),
        rule_marts(BudgetTest.EXECUTION),
        method=MethodPage.COMMON_RULES,
    )

    site = build(tmp_path / "site", page)

    assert "ameco-net-lending" in credit_of(site, "engagements")
    assert "plain-file" not in credit_of(site, "engagements")
    assert "plain-file" in credit_of(site, "dette")
    assert "ameco-net-lending" not in credit_of(site, "dette")
    assert forecast_realism.downloads({}, BudgetTest.EXECUTION) == ()


NO_COLUMN = Select("poste", "Poste", (Option("x", "x"),), "x")
TEXT_YEAR = Select("annee", "Année", (Option("2024", "2024"),), "2024")
BIG = pd.DataFrame({"year": [2**53 + 1], "line_label": ["Défense"]})


VIEW = Select(
    "vue", "Montrer", (Option("total", "Total"), Option("mois", "Mois")), "total", view=True
)


def one(name: str = "x", **fields: object) -> Download:
    return dataclasses.replace(Download(name, "Titre", SPENDING, (MART,), FILTERS), **fields)


@pytest.mark.parametrize(
    ("downloads", "controls", "message"),
    [
        (
            (one(filters=(Filter(NO_COLUMN),)),),
            (NO_COLUMN,),
            "download 'x', filter 'poste': the rows of the download have no column",
        ),
        (
            (one(filters=(Filter(YEAR, unfiltered=0, column="exercice"),)),),
            (YEAR,),
            "page 'depenses.html', download 'x', filter 'annee': the rows of the download have "
            "no column 'exercice'",
        ),
        (
            (one(filters=(FILTERS[0],)),),
            (YEAR, FAMILY),
            "page 'depenses.html', filter 'famille': a chart shows this control and no download "
            "declares it",
        ),
        (
            (one(),),
            (YEAR,),
            "page 'depenses.html', download 'x', filter 'famille': no chart of the page shows this "
            "control",
        ),
        (
            (one(filters=(Filter(TEXT_YEAR, column="year"),)),),
            (TEXT_YEAR,),
            "download 'x', filter 'annee': its options are texts and the column holds 2023",
        ),
        (
            (one(filters=(Filter(YEAR, unfiltered=1999, column="year"), FILTERS[1])),),
            (YEAR, FAMILY),
            "download 'x', filter 'annee': 1999 is not one of its options",
        ),
        (
            (one(filters=(FILTERS[0], FILTERS[0])),),
            (YEAR,),
            "download 'x', filter 'annee': declared twice",
        ),
        (
            (
                one("a"),
                one("b", filters=(Filter(YEAR, unfiltered=2024, column="year"), FILTERS[1])),
            ),
            (YEAR, FAMILY),
            "filter 'annee': two downloads give it a different `unfiltered`",
        ),
        (
            (one("a"), one("a")),
            (YEAR, FAMILY),
            "page 'depenses.html': two downloads are named 'a'",
        ),
        (
            (one(rows=BIG),),
            (YEAR, FAMILY),
            "column 'year': 9007199254740993 is larger than 2**53",
        ),
        (
            (one("Dépenses 2024"),),
            (YEAR, FAMILY),
            "page 'depenses.html': the download name 'Dépenses 2024'",
        ),
        (
            (one(title=" "),),
            (YEAR, FAMILY),
            "download 'x': the title is empty",
        ),
        (
            (one(marts=()),),
            (YEAR, FAMILY),
            "download 'x': it names no mart",
        ),
        (
            (one(marts=(MartRef("core", "other", ("a",)),)),),
            (YEAR, FAMILY),
            "download 'x': the mart 'other' is not one of the marts of the page",
        ),
        (
            (one(rows=SPENDING.assign(new_column=1)),),
            (YEAR, FAMILY),
            "page 'depenses.html', download 'x': the column 'new_column' has no French name",
        ),
        (
            (one(rows=SPENDING[["year", "line_label", "year"]]),),
            (YEAR, FAMILY),
            "download 'x': the column 'year' and another one have the French name 'annee'",
        ),
        (
            (one(rows=SPENDING.assign(unit="usd")),),
            (YEAR, FAMILY),
            "page 'depenses.html', download 'x', column 'unit': the code 'usd' has no French words",
        ),
    ],
    ids=[
        "a filter on a column that the rows lack",
        "a filter that names a column that the rows lack, on a control whose name is a column",
        "a control of a chart that no download declares",
        "a filter that no chart shows",
        "options of another kind than the column",
        "an unfiltered value that is not an option",
        "a filter declared twice",
        "two downloads that give one control two unfiltered values",
        "two downloads with one name",
        "an integer that the browser would round",
        "a name that is not ASCII",
        "an empty title",
        "a download with no mart",
        "a download of a mart that the page does not read",
        "a column with no French name",
        "two columns with one French name",
        "a code with no French words",
    ],
)
def test_a_download_that_the_script_could_not_apply_stops_the_build_and_names_its_place(
    tmp_path: Path,
    downloads: tuple[Download, ...],
    controls: tuple[Select, ...],
    message: str,
) -> None:
    page = page_with((bars(plain_table(), *controls),), downloads)

    with pytest.raises(DownloadError, match=message.replace("*", r"\*").replace("`", ".")):
        build(tmp_path / "site", page)

    assert not (tmp_path / "site").exists()


def test_a_chart_that_names_a_file_that_the_page_lacks_stops_the_build(tmp_path: Path) -> None:
    drawing = dataclasses.replace(bars(plain_table(), YEAR, FAMILY), file="recettes")

    with pytest.raises(DownloadError, match="chart 'Les barres': `file` is 'recettes', which is"):
        build(tmp_path / "site", page_with((drawing,), (one(),)))


@pytest.mark.parametrize(
    ("keys", "message"),
    [
        ({"mois": 1}, "key 'mois': no control of the page has this name"),
        ({"annee": "2024"}, "key 'annee': the options of the control are numbers, not '2024'"),
        ({"annee": 2030}, "key 'annee': 2030 is not one of the options of the control"),
        ({"vue": "total"}, "key 'vue': no control of the page has this name"),
    ],
    ids=[
        "a control that the page lacks",
        "a key of another kind",
        "a value that is no option",
        "a view, which chooses no row",
    ],
)
def test_a_key_of_a_row_that_no_control_can_choose_stops_the_build(
    tmp_path: Path, keys: dict[str, object], message: str
) -> None:
    table = Table("Programme", (Column("Montant (M€)", 2),), (Row("Défense", (1.0,), keys=keys),))
    page = page_with((bars(table, YEAR, FAMILY, VIEW),), (one(),))

    with pytest.raises(DownloadError, match=message):
        build(tmp_path / "site", page)


def test_a_table_where_only_some_rows_have_keys_is_refused() -> None:
    with pytest.raises(ValueError, match="table 'Programme': some rows have `keys`"):
        Table(
            "Programme",
            (Column("Montant (M€)", 2),),
            (Row("A", (1.0,), keys={"annee": 2024}), Row("B", (2.0,))),
        )


def test_a_download_with_none_of_its_marts_published_stops_the_build(tmp_path: Path) -> None:
    page = page_with(
        (bars(plain_table(), YEAR, FAMILY),), (one(marts=(NOT_THERE,)),), (MART, NOT_THERE)
    )

    with pytest.raises(DownloadError, match="download 'x': none of its marts is published"):
        build(tmp_path / "site", page)


def test_a_download_on_a_page_with_no_block_of_sources_stops_the_build(tmp_path: Path) -> None:
    page = with_text(one(filters=()), marts=())

    with pytest.raises(DownloadError, match="page 'depenses.html' declares a download and has no"):
        build(tmp_path / "site", page)


def test_a_page_with_a_chart_or_a_table_and_sources_but_no_download_stops_the_build(
    tmp_path: Path,
) -> None:
    page = page_with((bars(plain_table()),), ())

    with pytest.raises(DownloadError, match="page 'depenses.html' shows a chart or a table"):
        build(tmp_path / "site", page)


@pytest.mark.parametrize(
    ("opening", "hidden"),
    [
        ({"annee": (0, 0), "famille": ("tous", "tous")}, [False, False, False, False]),
        ({"annee": (2024, 0), "famille": ("tous", "tous")}, [True, False, False, False]),
        ({"annee": (2024, 0), "famille": ("Défense", "tous")}, [True, False, True, False]),
        ({}, [False, False, False, False]),
    ],
    ids=["every-row", "one-year", "one-year-and-one-family", "no-control"],
)
def test_a_table_hides_the_rows_that_the_choices_at_opening_drop(
    opening: dict[str, tuple[str | float, str | float | None]], hidden: list[bool]
) -> None:
    rows = table_rows(spending_table(), opening)

    assert [off for _, _, off in rows] == hidden


@pytest.mark.parametrize(
    ("year", "family", "cited", "expected"),
    [
        (2024, "tous", True, (("Année : 2024",), "Dépenses par programme")),
        (2024, "Défense", False, (("Année : 2024", "Famille : Défense"), None)),
        (0, "tous", True, None),
    ],
    ids=["one-choice-and-a-file", "two-choices-and-no-file", "every-row"],
)
def test_a_table_names_the_choices_that_hide_its_rows_at_opening_and_the_file_with_every_row(
    year: int, family: str, cited: bool, expected: tuple[tuple[str, ...], str | None] | None
) -> None:
    table = spending_table()
    controls = (
        dataclasses.replace(YEAR, chosen=year),
        dataclasses.replace(FAMILY, chosen=family),
    )
    shown = bars(table if cited else plain_table(), *controls)
    content = Content(
        blocks=(dataclasses.replace(shown, file="depenses"),), downloads=two_files()[:1]
    )

    found = opening_rows(
        table, content, content.blocks, {"annee": (year, 0), "famille": (family, "tous")}
    )

    assert (found and (found.shown, found.file and found.file.title)) == expected


def test_without_javascript_a_page_names_the_file_of_every_row_and_not_its_filtered_twin() -> None:
    filtered = one()
    chosen_year = one("annee-choisie", rows=REVENUE, filters=FILTERS[:1])
    every_year = one("toutes-les-annees", rows=REVENUE.copy(), filters=())
    content = Content(downloads=(filtered, chosen_year, every_year))

    assert whole_files(content) == (filtered, every_year)
    assert whole_file(content, chosen_year) is every_year


def test_the_caption_of_a_table_says_at_opening_the_choice_that_narrows_it_and_not_the_other(
    tmp_path: Path,
) -> None:
    family = dataclasses.replace(FAMILY, chosen="Défense")
    file = one(filters=(FILTERS[0], Filter(family, unfiltered="tous", column="line_label")))
    shown = bars(spending_table(), YEAR, family)

    site = build(tmp_path / "site", page_with((shown,), (file,)))

    html = (site / "depenses.html").read_text(encoding="utf-8")
    assert re.findall(r'<span class="caption-choices">(.*?)</span></caption>', html) == [
        ", Défense"
    ]


@pytest.mark.parametrize(("count", "folds"), [(10, False), (11, True)], ids=["at-limit", "over"])
def test_a_table_of_more_rows_than_it_shows_first_says_so_in_its_box(
    tmp_path: Path, count: int, folds: bool
) -> None:
    rows = tuple(Row(f"r{n}", (1.0,)) for n in range(count))
    table = Table("Ligne", (Column("Montant", 1),), rows, caption="Lignes")

    site = build(tmp_path / "site", page_with((table,), (), marts=()))

    box = next(
        a for a in read(site, "depenses.html").attrs_of("div") if "table-scroll" in a["class"]
    )
    assert box.get("data-first") == ("10" if folds else None)
    assert all("hidden" not in tr for tr in read(site, "depenses.html").attrs_of("tr"))
