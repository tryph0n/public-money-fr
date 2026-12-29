"""The page « Patrimoine et dettes de l’État » on fixture marts, and on marts not published yet."""

from pathlib import Path

import pytest

from core.publish.reader import MARTS_DIR_ENV
from core.tables.writer import write_table
from projects.public_finance import assets_and_debt
from tests.state_stock_marts_support import SOURCES, frames, publish
from web.build import read_marts
from web.model import Chart, Content
from web.pages.ce_que_l_etat_possede_et_doit import (
    PAGE,
    MonthValue,
    YearValue,
    debt_point,
    interest_point,
)


def page_on(tables: set[str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Content:
    publish(tmp_path, tables)
    monkeypatch.setenv(MARTS_DIR_ENV, str(tmp_path))
    return PAGE.content(read_marts(PAGE))


def charts(content: Content) -> list[Chart]:
    return [
        block
        for section in content.sections
        for block in section.blocks
        if isinstance(block, Chart)
    ]


def words(content: Content) -> str:
    texts = []
    for section in content.sections:
        for block in section.blocks:
            texts.extend(part for part in getattr(block, "parts", ()) if isinstance(part, str))
    return " ".join(texts)


def test_each_chart_names_its_accounts_or_its_series(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    content = page_on(set(SOURCES), tmp_path, monkeypatch)

    assert {drawn.file: drawn.system for drawn in charts(content)} == {
        "bilan": "comptabilité générale de l’État",
        "dette-negociable": "série de l’Agence France Trésor",
        "charge-de-la-dette": "comptabilité budgétaire de l’État",
        "taux-long-terme": "série d’Eurostat",
    }


def test_the_page_says_that_the_power_to_levy_tax_is_not_on_the_balance_sheet(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    content = page_on(set(SOURCES), tmp_path, monkeypatch)

    assert "Le droit de prélever l’impôt n’est pas un actif du bilan" in words(content)


def test_each_mart_has_its_own_download_with_its_own_rows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    content = page_on(set(SOURCES), tmp_path, monkeypatch)

    by_name = {download.name: download for download in content.downloads}

    assert list(by_name) == ["bilan", "dette-negociable", "charge-de-la-dette", "taux-long-terme"]
    assert [ref.table for d in by_name.values() for ref in d.marts] == list(SOURCES)
    assert by_name["bilan"].rows["amount_eur"].tolist()[-1] == -2e12
    assert by_name["dette-negociable"].rows["amount_eur"].tolist() == [2500e9, 2600e9]
    assert by_name["charge-de-la-dette"].rows["amount_eur"].tolist() == [35e9, 49e9]
    assert by_name["taux-long-terme"].rows["rate_pct"].tolist() == [3.34, 3.51]


def test_the_chart_tables_show_the_mart_values_in_billions_of_euros(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    content = page_on(set(SOURCES), tmp_path, monkeypatch)

    balance, debt, interest, rate = (drawn.table for drawn in charts(content))

    assert [row.values for row in balance.rows][-1] == (1300.0, 3300.0, -2000.0)
    assert charts(content)[0].readings[0].beside == (
        "fin 2024, situation nette, un passif plus grand que l’actif"
    )
    records = [
        row
        for rows in charts(content)[0].spec["datasets"].values()
        for row in rows
        if "series" in row
    ]
    assert {(row["series"], row["amount"]) for row in records if row["year"] == 2024} == {
        ("Actif", 1300.0),
        ("Passif", 3300.0),
        ("Situation nette", -2000.0),
    }
    assert [row.name for row in debt.rows] == ["décembre 2023", "décembre 2024"]
    assert [row.values for row in debt.rows] == [(2500.0,), (2600.0,)]
    assert [row.values for row in interest.rows] == [(35.0,), (49.0,)]
    assert [(row.name, row.values) for row in rate.rows] == [("février 2006", (3.51,))]


def test_a_page_with_no_mart_published_has_no_figure_no_download_and_still_builds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    content = page_on(set(), tmp_path, monkeypatch)

    assert charts(content) == []
    assert content.downloads == ()
    assert content.key_figures == ()
    assert content.key_points == ()
    assert "Le droit de prélever l’impôt n’est pas un actif du bilan" in words(content)
    assert "Le tableau donne" not in words(content)


def test_a_page_with_one_mart_published_shows_only_that_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    content = page_on({"long_term_rate_monthly"}, tmp_path, monkeypatch)

    assert [drawn.table.header for drawn in charts(content)] == ["Dernier mois de l’année"]
    assert [download.name for download in content.downloads] == ["taux-long-terme"]
    assert len(content.key_figures) == 1
    assert len(content.key_points) == 1


def test_the_interest_sentence_names_the_lowest_the_highest_and_the_last_year(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    content = page_on(set(SOURCES), tmp_path, monkeypatch)
    drawn = charts(content)[2]
    years = [
        YearValue(2010, 40e9),
        YearValue(2012, 30e9),
        YearValue(2015, 55e9),
        YearValue(2025, 50e9),
    ]

    parts = interest_point(years, drawn).parts

    assert parts[0] == (
        "La charge de la dette dans le budget exécuté (programme 117) est de 50,0 Md€ en 2025. "
        "Depuis 2010, le plus bas est 30,0 Md€ en 2012 et le plus haut 55,0 Md€ en 2015 ("
    )


@pytest.mark.parametrize(
    ("months", "expected"),
    [
        (
            [MonthValue(2024, 12, 2800e9), MonthValue(2025, 12, 2900e9)],
            "En 2025, la dette négociable de l’État a augmenté de 100,0 Md€ (",
        ),
        (
            [MonthValue(2024, 12, 2900e9), MonthValue(2025, 12, 2800e9)],
            "En 2025, la dette négociable de l’État a diminué de 100,0 Md€ (",
        ),
        (
            [
                MonthValue(2024, 12, 2800e9),
                MonthValue(2025, 12, 2900e9),
                MonthValue(2026, 10, 3000e9),
            ],
            "En 2025, la dette négociable de l’État a augmenté de 100,0 Md€ (",
        ),
        ([MonthValue(2024, 11, 2800e9), MonthValue(2025, 12, 2900e9)], None),
        ([MonthValue(2025, 10, 2800e9), MonthValue(2026, 10, 2900e9)], None),
    ],
    ids=[
        "up",
        "down",
        "months after the last December are ignored",
        "no previous December",
        "no December",
    ],
)
def test_the_debt_sentence_compares_the_last_two_decembers(
    months: list[MonthValue],
    expected: str | None,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    content = page_on(set(SOURCES), tmp_path, monkeypatch)
    drawn = charts(content)[1]

    point = debt_point(months, drawn)

    if expected is None:
        assert point is None
    else:
        assert point is not None
        assert point.parts[0] == expected


def test_the_page_shows_the_same_debt_whether_the_published_column_is_decimal_or_float(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    decimal_page = page_on(set(SOURCES), tmp_path / "decimal", monkeypatch)
    publish(tmp_path / "float", set(SOURCES) - {"state_negotiable_debt"})
    float_schema = assets_and_debt.NEGOTIABLE_DEBT_SCHEMA.update_column(
        "amount_eur", dtype="float64"
    )
    float_debt = frames()["state_negotiable_debt"].astype({"amount_eur": "float64"})
    (tmp_path / "float" / "finance").mkdir(parents=True, exist_ok=True)
    write_table(
        float_debt,
        "state_negotiable_debt",
        tmp_path / "float" / "finance" / "state_negotiable_debt.parquet",
        SOURCES["state_negotiable_debt"],
        schema=float_schema,
        key=assets_and_debt.NEGOTIABLE_DEBT_KEY,
    )
    monkeypatch.setenv(MARTS_DIR_ENV, str(tmp_path / "float"))

    float_page = PAGE.content(read_marts(PAGE))

    def debt_download(content: Content) -> list[list[float]]:
        (download,) = (d for d in content.downloads if d.name == "dette-negociable")
        return download.rows.values.tolist()

    assert debt_download(float_page) == debt_download(decimal_page)
    assert charts(float_page)[1].table == charts(decimal_page)[1].table
    assert float_page.key_figures == decimal_page.key_figures
