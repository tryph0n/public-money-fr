"""The page « Ce que l’État possède et doit » on fixture marts, and on marts not published yet."""

from decimal import Decimal
from pathlib import Path

import pandas as pd
import pytest

from core.publish.reader import MARTS_DIR_ENV
from core.tables.writer import write_table
from projects.public_finance import assets_and_debt as builders
from web.build import read_marts
from web.model import Chart, Content
from web.pages.ce_que_l_etat_possede_et_doit import PAGE

SOURCES = {
    "state_balance_totals": ["state-balance-sheet"],
    "state_negotiable_debt": ["insee-state-debt"],
    "state_debt_interest": ["execution-2025"],
    "long_term_rate_monthly": ["eurostat-long-term-rate"],
}


def fixture_frames() -> dict[str, pd.DataFrame]:
    totals = [
        (2023, "assets", "TOTAL ACTIF (I)", "1000000000000.00"),
        (2023, "liabilities", "TOTAL PASSIF (II)", "3000000000000.00"),
        (2023, "net_position", "SITUATION NETTE (III)", "-2000000000000.00"),
        (2024, "assets", "TOTAL ACTIF (I)", "1300000000000.00"),
        (2024, "liabilities", "TOTAL PASSIF (II)", "3300000000000.00"),
        (2024, "net_position", "SITUATION NETTE (III)", "-2000000000000.00"),
    ]
    balance = pd.DataFrame(totals, columns=["year", "section", "line_label", "amount_eur"])
    balance["year"] = balance["year"].astype("int16")
    balance["amount_eur"] = balance["amount_eur"].map(Decimal)
    balance["source_id"] = "state-balance-sheet"
    debt = pd.DataFrame(
        {
            "year": pd.array([2023, 2024], dtype="int16"),
            "month": pd.array([12, 12], dtype="int8"),
            "amount_eur": [2500e9, 2600e9],
            "source_id": "insee-state-debt",
        }
    )
    interest = pd.DataFrame(
        {
            "year": pd.array([2020, 2024], dtype="int16"),
            "amount_eur": [Decimal("35000000000.00"), Decimal("49000000000.00")],
            "source_id": "execution-2025",
        }
    )
    rate = pd.DataFrame(
        {
            "year": pd.array([2006, 2006], dtype="int16"),
            "month": pd.array([1, 2], dtype="int8"),
            "rate_pct": [3.34, 3.51],
            "source_id": "eurostat-long-term-rate",
        }
    )
    return {
        "state_balance_totals": balance,
        "state_negotiable_debt": debt,
        "state_debt_interest": interest,
        "long_term_rate_monthly": rate,
    }


def publish(folder: Path, tables: set[str]) -> None:
    """Write the fixture marts of `tables` where the site reads them."""
    (folder / "finance").mkdir(parents=True)
    for builder in builders.builders():
        if builder.table in tables:
            write_table(
                fixture_frames()[builder.table],
                builder.table,
                folder / "finance" / f"{builder.table}.parquet",
                SOURCES[builder.table],
                schema=builder.schema,
                key=builder.key,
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


def test_each_chart_names_its_world_in_its_caption(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    content = page_on(set(SOURCES), tmp_path, monkeypatch)

    titles = [drawn.title for drawn in charts(content)]

    assert len(titles) == 4
    assert "(comptabilité générale de l’État)" in titles[0]
    assert "Dette négociable de l’État, en valeur nominale" in titles[1]
    assert "(série hors des comptabilités)" in titles[1]
    assert "(comptabilité budgétaire de l’État)" in titles[2]
    assert "Taux de marché à long terme" in titles[3]
    assert "(série hors des comptabilités)" in titles[3]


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
    assert [row.name for row in debt.rows] == ["décembre 2023", "décembre 2024"]
    assert [row.values for row in debt.rows] == [(2500.0,), (2600.0,)]
    assert [row.values for row in interest.rows] == [(35.0,), (49.0,)]
    assert [row.values for row in rate.rows] == [(3.34,), (3.51,)]


def test_a_page_with_no_mart_published_has_no_figure_no_download_and_still_builds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    content = page_on(set(), tmp_path, monkeypatch)

    assert charts(content) == []
    assert content.downloads == ()
    assert content.key_figures == ()
    assert content.key_points == ()
    assert "Le droit de prélever l’impôt n’est pas un actif du bilan" in words(content)


def test_a_page_with_one_mart_published_shows_only_that_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    content = page_on({"long_term_rate_monthly"}, tmp_path, monkeypatch)

    assert [drawn.table.header for drawn in charts(content)] == ["Mois"]
    assert [download.name for download in content.downloads] == ["taux-long-terme"]
    assert len(content.key_figures) == 1
    assert len(content.key_points) == 1
