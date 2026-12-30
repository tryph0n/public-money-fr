"""The section of rule C on the pages of test 2 and test 3, from a mart of 1999 to 2025."""

import re
from pathlib import Path

import pandas as pd
import pytest

from core.publish.mart import Mart
from core.publish.reader import MARTS_DIR_ENV
from core.tables.writer import TableMetadata
from tests.form_support import drawn_levels
from tests.growth_forecasts_marts_support import YEARS, frame, publish
from tests.rule_part_support import flat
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
from web.pages.rules.forecast_realism import FORECASTS, downloads, part
from web.pages.rules.wording import VOTED_PAGE

MISSING = 2003


def forecast_mart(missing: tuple[int, ...] = ()) -> Mart:
    metadata = TableMetadata("budget_growth_forecasts", ("resf-plf-2025",), "2026-12-27", "abc")
    return Mart("finance", "budget_growth_forecasts", frame(missing), metadata)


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
    shown = flat(part({FORECASTS: forecast_mart()}, BudgetTest.VOTED_BUDGET))

    table = table_of(shown)
    assert [column.header for column in table.columns] == [
        "Écart (points de croissance)",
        "Croissance prévue, hors prix (%)",
        "Croissance observée, hors prix (%)",
        "Date de dépôt du projet",
    ]
    by_year = {row.name: row.values for row in table.rows}
    assert by_year["2025"] == (-0.3, 3.6, 3.3, "28\u00a0septembre\u00a02024")
    assert by_year["2001"] == (-1.1, 1.2, 0.1, "28\u00a0septembre\u00a02000")
    assert list(by_year) == [str(year) for year in reversed(YEARS)]


def test_the_chart_draws_the_error_and_not_the_growth_of_each_year() -> None:
    shown = flat(part({FORECASTS: forecast_mart()}, BudgetTest.VOTED_BUDGET))

    drawing = next(block for block in shown if isinstance(block, Chart))
    assert drawing.readings[0].beside == "en 2025, une croissance plus faible que prévu"
    drawn = drawn_levels(drawing.spec, "fill.growth.outturn")
    assert {year: drawn[year] for year in (1999, 2000, 2001)} == {
        1999: -1.3,
        2000: -1.2,
        2001: -1.1,
    }


def test_a_year_after_2025_in_the_mart_extends_the_chart_and_the_tables() -> None:
    rows = frame()
    later = rows.iloc[[-1]].assign(year=2026).astype({"year": "int16"})
    mart = Mart(
        "finance",
        "budget_growth_forecasts",
        pd.concat([rows, later], ignore_index=True),
        forecast_mart().metadata,
    )

    shown = flat(part({FORECASTS: mart}, BudgetTest.VOTED_BUDGET))

    assert [row.name for row in table_of(shown).rows][:2] == ["2026", "2025"]
    assert "En 2026, le projet de budget" in texts(shown)
    drawing = next(block for block in shown if isinstance(block, Chart))
    assert drawing.spec["layer"][0]["encoding"]["x"]["scale"]["domain"][-1] == 2026


def test_the_section_says_the_last_year_and_how_the_gap_stood_over_all_the_years() -> None:
    text = texts(flat(part({FORECASTS: forecast_mart()}, BudgetTest.VOTED_BUDGET)))

    assert "En 2025, le projet de budget comptait sur une croissance de 3,60 %" in text
    assert (
        "la croissance observée est de 3,30 %, soit un écart de −0,30 point de croissance" in text
    )
    assert "plus faible que prévu dans 14 d’entre elles" in text
    assert "l’écart le plus bas est de −1,30 point de croissance en 1999" in text
    assert "le plus haut de 1,20 point de croissance en 2024" in text
    assert "Non calculable" not in text


def test_a_year_with_no_row_is_not_computable_with_its_reason_and_not_zero() -> None:
    shown = flat(part({FORECASTS: forecast_mart((MISSING,))}, BudgetTest.VOTED_BUDGET))

    row = next(row for row in table_of(shown).rows if row.name == str(MISSING))
    assert row.values == (NOT_COMPUTABLE,) * 3 + (None,)
    text = texts(shown)
    assert "pour l’année 2003 : le site n’a pas à la fois la croissance prévue" in text
    assert "et la croissance observée" in text
    assert "plus faible que prévu dans 13 d’entre elles" in text


def test_the_built_pages_show_the_missing_year_as_non_calculable_on_test_2_and_keep_the_old_id(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    marts = tmp_path / "marts"
    publish(marts, (MISSING,))
    monkeypatch.setenv(MARTS_DIR_ENV, str(marts))

    build_site(SITE, tmp_path / "site")

    voted, executed = (
        (tmp_path / "site" / name).read_text(encoding="utf-8")
        for name in ("budget-vote.html", "budget-execute.html")
    )
    assert "Non calculable</strong> pour l’année 2003" in voted
    assert re.search(r'<th scope="row">2003</th>\s*(<td[^>]*>non calculable</td>\s*){3}', voted)
    assert "non calculable</td>" not in executed
    for html in (voted, executed):
        assert 'id="regle-c-le-realisme-des-previsions"' in html


def test_the_date_of_1999_is_given_as_an_upper_bound_next_to_it() -> None:
    shown = flat(part({FORECASTS: forecast_mart()}, BudgetTest.VOTED_BUDGET))

    dates = {row.name: row.values[-1] for row in table_of(shown).rows}
    assert dates["1999"] == "au plus tard le 8\u00a0octobre\u00a01998"
    assert dates["2000"] == "28\u00a0septembre\u00a01999"
    assert "le 8\u00a0octobre\u00a01998 est la date la plus tardive possible" in texts(shown)
    links = [piece for block in shown if isinstance(block, Paragraph) for piece in block.parts]
    assert (
        Link(
            "rapport n° 1111 de l’Assemblée nationale",
            "https://www.assemblee-nationale.fr/budget/plf99/1111a1.pdf",
        )
        in links
    )


def test_the_section_says_that_the_growth_is_the_latest_release_of_ameco() -> None:
    shown = flat(part({FORECASTS: forecast_mart()}, BudgetTest.VOTED_BUDGET))

    text = texts(shown)
    assert "calculée avec le PIB en volume de la dernière publication de la" in text
    assert "non avec la première estimation de l’année" in text
    assert "l’écart de cette année change aussi, sans que la prévision ait changé" in text


def test_the_section_says_the_midpoints_the_source_of_the_forecast_and_that_a_gap_is_no_fault() -> (
    None
):
    text = texts(flat(part({FORECASTS: forecast_mart()}, BudgetTest.VOTED_BUDGET)))

    assert "pour 2000, elle vient du projet de loi lui-même" in text
    assert "la prévision est son milieu : 2,80 % pour 2000 (de 2,6 % à 3 %)" in text
    assert "2,25 % pour 2006 et 2007 (de 2 % à 2,5 %)" in text
    assert "le gouvernement peut la changer pendant le débat" in text
    assert "Un écart n’est pas une faute" in text


def test_the_section_links_the_page_of_the_revenue_with_no_anchor() -> None:
    shown = flat(part({FORECASTS: forecast_mart()}, BudgetTest.VOTED_BUDGET))

    links = [piece for block in shown if isinstance(block, Paragraph) for piece in block.parts]
    assert PageLink("Recettes et solde budgétaire", "recettes-et-solde.html") in links


def test_test_3_gives_the_last_value_and_the_link_to_the_chart_of_test_2_and_no_file() -> None:
    marts: Marts = {FORECASTS: forecast_mart()}

    executed = part(marts, BudgetTest.EXECUTION)

    assert not any(isinstance(block, Chart) for block in flat(executed))
    assert "En 2025, le projet de budget comptait sur une croissance de 3,60 %" in texts(
        flat(executed)
    )
    assert VOTED_PAGE in [
        piece for block in executed.blocks if isinstance(block, Paragraph) for piece in block.parts
    ]
    assert downloads(marts, BudgetTest.EXECUTION) == ()
    assert [d.name for d in downloads(marts, BudgetTest.VOTED_BUDGET)] == ["regle-c-previsions"]


def test_a_mart_not_published_gives_its_message_in_the_section_and_the_fold_and_no_file() -> None:
    marts: Marts = {FORECASTS: None}

    for test in BudgetTest:
        missing = part(marts, test)
        assert missing.blocks == (NOT_PUBLISHED,)
        (fold,) = missing.folds
        assert fold.blocks == (NOT_PUBLISHED,)
        assert fold.id == "regle-c-le-realisme-des-previsions"
        assert downloads(marts, test) == ()


def test_the_file_holds_the_rows_of_the_mart_by_year() -> None:
    (download,) = downloads({FORECASTS: forecast_mart((MISSING,))}, BudgetTest.VOTED_BUDGET)

    assert isinstance(download, Download)
    assert MISSING not in list(download.rows["year"])
    assert {"document", "reference"} <= set(download.rows.columns)
    assert list(download.rows["year"]) == sorted(download.rows["year"])
