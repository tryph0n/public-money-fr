"""The section of rule C on the pages of test 2 and test 3, from a mart of 1999 to 2025."""

import datetime
import re
from pathlib import Path

import pandas as pd
import pytest

from core.publish.mart import Mart
from core.publish.reader import MARTS_DIR_ENV
from core.tables.writer import TableMetadata, write_table
from projects.public_finance.growth_forecasts import SCHEMA
from web.build import build_site
from web.catalog import SITE
from web.marts import NOT_PUBLISHED
from web.model import (
    NOT_COMPUTABLE,
    Chart,
    Download,
    Link,
    Marts,
    PageLink,
    Paragraph,
    Table,
)
from web.pages.rules import BudgetTest
from web.pages.rules.forecast_realism import FORECASTS, blocks, downloads

YEARS = list(range(1999, 2026))
MISSING = 2003


def error_of(year: int) -> float:
    """The error of a year: from -1.30 in 1999 up to 1.30 in 2025, except 2025 (-0.30)."""
    return -0.3 if year == 2025 else round((year - 2012) / 10, 2)


def forecast_frame(missing: tuple[int, ...] = ()) -> pd.DataFrame:
    years = [year for year in YEARS if year not in missing]
    forecast = [round(1 + (year - 1999) / 10, 2) for year in years]
    error = [error_of(year) for year in years]
    return pd.DataFrame(
        {
            "year": pd.Series(years, dtype="int16"),
            "document": pd.Series([f"Rapport pour {year}" for year in years], dtype="string"),
            "document_date": [
                datetime.date(1998, 10, 8) if year == 1999 else datetime.date(year - 1, 9, 28)
                for year in years
            ],
            "reference": pd.Series(["p. 4"] * len(years), dtype="string"),
            "forecast_growth": forecast,
            "realised_growth": [round(f + e, 6) for f, e in zip(forecast, error, strict=True)],
            "growth_error": error,
            "source_id": pd.Series(
                ["plf-2000-bill" if year == 2000 else f"resf-plf-{year}" for year in years],
                dtype="string",
            ),
        }
    )


def forecast_mart(missing: tuple[int, ...] = ()) -> Mart:
    metadata = TableMetadata("budget_growth_forecasts", ("resf-plf-2025",), "2026-12-27", "abc")
    return Mart("finance", "budget_growth_forecasts", forecast_frame(missing), metadata)


def texts(content: tuple[object, ...]) -> str:
    return " ".join(
        part if isinstance(part, str) else getattr(part, "text", "")
        for block in content
        if isinstance(block, Paragraph)
        for part in block.parts
    )


def table_of(content: tuple[object, ...]) -> Table:
    drawing = next(block for block in content if isinstance(block, Chart))
    assert drawing.table is not None
    return drawing.table


def test_the_section_gives_the_forecast_the_growth_and_the_error_of_each_year() -> None:
    shown = blocks({FORECASTS: forecast_mart()}, BudgetTest.EXECUTION)

    table = table_of(shown)
    assert [column.header for column in table.columns] == [
        "Écart (points de croissance)",
        "Croissance prévue, hors prix (%)",
        "Croissance observée, hors prix (%)",
        "Date de dépôt du projet",
    ]
    by_year = {row.name: row.values for row in table.rows}
    assert by_year["2025"] == (-0.3, 3.6, 3.3, "28 septembre 2024")
    assert by_year["2001"] == (-1.1, 1.2, 0.1, "28 septembre 2000")
    assert list(by_year) == [str(year) for year in YEARS]


def test_the_chart_draws_the_error_and_not_the_growth_of_each_year() -> None:
    shown = blocks({FORECASTS: forecast_mart()}, BudgetTest.EXECUTION)

    bars = next(block for block in shown if isinstance(block, Chart)).spec["layer"][0]
    assert bars["encoding"]["y"]["field"] == "growth_error"
    drawn = next(
        iter(next(block for block in shown if isinstance(block, Chart)).spec["datasets"].values())
    )
    assert [(row["year"], row["growth_error"]) for row in drawn[:3]] == [
        (1999, -1.3),
        (2000, -1.2),
        (2001, -1.1),
    ]


def test_a_year_after_2025_in_the_mart_extends_the_chart_and_the_tables() -> None:
    frame = forecast_frame()
    later = frame.iloc[[-1]].assign(year=2026).astype({"year": "int16"})
    mart = Mart(
        "finance",
        "budget_growth_forecasts",
        pd.concat([frame, later], ignore_index=True),
        forecast_mart().metadata,
    )

    shown = blocks({FORECASTS: mart}, BudgetTest.EXECUTION)

    assert [row.name for row in table_of(shown).rows][-2:] == ["2025", "2026"]
    assert "En 2026, le projet de budget" in texts(shown)
    drawing = next(block for block in shown if isinstance(block, Chart))
    assert drawing.spec["layer"][0]["encoding"]["x"]["scale"]["domain"][-1] == 2026


def test_the_section_says_the_last_year_and_how_the_gap_stood_over_all_the_years() -> None:
    text = texts(blocks({FORECASTS: forecast_mart()}, BudgetTest.EXECUTION))

    assert "En 2025, le projet de budget comptait sur une croissance de 3,60 %" in text
    assert (
        "la croissance observée est de 3,30 %, soit un écart de −0,30 point de croissance" in text
    )
    assert "plus faible que prévu dans 14 d’entre elles" in text
    assert "l’écart le plus bas est de −1,30 point de croissance en 1999" in text
    assert "le plus haut de 1,20 point de croissance en 2024" in text
    assert "Non calculable" not in text


def test_a_year_with_no_row_is_not_computable_with_its_reason_and_not_zero() -> None:
    shown = blocks({FORECASTS: forecast_mart((MISSING,))}, BudgetTest.EXECUTION)

    row = next(row for row in table_of(shown).rows if row.name == str(MISSING))
    assert row.values == (NOT_COMPUTABLE,) * 3 + (None,)
    text = texts(shown)
    assert "pour l’année 2003 : le site n’a pas à la fois la croissance prévue" in text
    assert "et la croissance observée" in text
    assert "plus faible que prévu dans 13 d’entre elles" in text


def test_the_built_pages_of_both_tests_show_non_calculable_for_the_missing_year(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    marts = tmp_path / "marts"
    (marts / "finance").mkdir(parents=True)
    frame = forecast_frame((MISSING,))
    write_table(
        frame,
        "budget_growth_forecasts",
        marts / "finance" / "budget_growth_forecasts.parquet",
        sorted(set(frame["source_id"])),
        schema=SCHEMA,
        key=("year",),
    )
    monkeypatch.setenv(MARTS_DIR_ENV, str(marts))

    build_site(SITE, tmp_path / "site")

    for name in ("budget-vote.html", "budget-execute.html"):
        html = (tmp_path / "site" / name).read_text(encoding="utf-8")
        assert "réalisme des prévisions" in html
        assert "Non calculable</strong> pour l’année 2003" in html
        assert re.search(r'<th scope="row">2003</th>\s*(<td[^>]*>non calculable</td>\s*){3}', html)


def test_the_date_of_1999_is_given_as_an_upper_bound_next_to_it() -> None:
    shown = blocks({FORECASTS: forecast_mart()}, BudgetTest.EXECUTION)

    dates = {row.name: row.values[-1] for row in table_of(shown).rows}
    assert dates["1999"] == "au plus tard le 8 octobre 1998"
    assert dates["2000"] == "28 septembre 1999"
    assert "le 8 octobre 1998 est la date la plus tardive possible" in texts(shown)
    links = [part for block in shown if isinstance(block, Paragraph) for part in block.parts]
    assert (
        Link(
            "rapport n° 1111 de l’Assemblée nationale",
            "https://www.assemblee-nationale.fr/budget/plf99/1111a1.pdf",
        )
        in links
    )


def test_the_section_says_that_the_growth_is_the_latest_release_of_ameco() -> None:
    shown = blocks({FORECASTS: forecast_mart()}, BudgetTest.EXECUTION)

    text = texts(shown)
    assert "calculée avec le PIB en volume de la dernière publication de la" in text
    assert "non avec la première estimation de l’année" in text
    assert "l’écart de cette année change aussi, sans que la prévision ait changé" in text


def test_the_section_says_the_midpoints_the_source_of_the_forecast_and_that_a_gap_is_no_fault() -> (
    None
):
    text = texts(blocks({FORECASTS: forecast_mart()}, BudgetTest.EXECUTION))

    assert "pour 2000, elle vient du projet de loi lui-même" in text
    assert "la prévision est son milieu : 2,80 % pour 2000 (de 2,6 % à 3 %)" in text
    assert "2,25 % pour 2006 et 2007 (de 2 % à 2,5 %)" in text
    assert "le gouvernement peut la changer pendant le débat" in text
    assert "Un écart n’est pas une faute" in text


def test_the_section_links_the_page_of_the_revenue_with_no_anchor() -> None:
    shown = blocks({FORECASTS: forecast_mart()}, BudgetTest.EXECUTION)

    links = [part for block in shown if isinstance(block, Paragraph) for part in block.parts]
    assert PageLink("Recettes et solde", "recettes-et-solde.html") in links


def test_the_two_tests_show_the_same_section() -> None:
    marts: Marts = {FORECASTS: forecast_mart()}

    assert blocks(marts, BudgetTest.VOTED_BUDGET) == blocks(marts, BudgetTest.EXECUTION)
    assert [d.name for d in downloads(marts, BudgetTest.VOTED_BUDGET)] == [
        d.name for d in downloads(marts, BudgetTest.EXECUTION)
    ]


def test_a_mart_not_published_gives_its_message_and_no_file() -> None:
    marts: Marts = {FORECASTS: None}

    assert blocks(marts, BudgetTest.EXECUTION) == (NOT_PUBLISHED,)
    assert downloads(marts, BudgetTest.EXECUTION) == ()


def test_the_file_holds_the_rows_of_the_mart_by_year() -> None:
    (download,) = downloads({FORECASTS: forecast_mart((MISSING,))}, BudgetTest.EXECUTION)

    assert isinstance(download, Download)
    assert MISSING not in list(download.rows["year"])
    assert {"document", "reference"} <= set(download.rows.columns)
    assert list(download.rows["year"]) == sorted(download.rows["year"])
