"""The page « Patrimoine et dettes de l’État » on fixture marts, and on marts not published yet."""

from pathlib import Path

import pytest

from core.publish.reader import MARTS_DIR_ENV
from core.tables.writer import write_table
from projects.public_finance import assets_and_debt
from tests.state_stock_marts_support import SOURCES, frames, publish
from web.build import read_marts
from web.model import BeforeComparing, Chart, Content, Fold, Table
from web.pages.ce_que_l_etat_possede_et_doit import PAGE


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


def table_of(drawn: Chart) -> Table:
    assert drawn.table is not None
    return drawn.table


def questions(content: Content) -> list[str]:
    return [
        caveat.question
        for block in content.closing
        if isinstance(block, BeforeComparing)
        for caveat in block.caveats
    ]


def words(content: Content) -> str:
    texts: list[object] = []
    blocks = [block for section in content.sections for block in section.blocks]
    for block in (*blocks, *content.closing):
        if isinstance(block, BeforeComparing):
            for caveat in block.caveats:
                texts.extend(part for each in caveat.answer for part in getattr(each, "parts", ()))
        texts.extend(part for part in getattr(block, "parts", ()) if isinstance(part, str))
    return " ".join(part for part in texts if isinstance(part, str))


def test_each_chart_names_its_accounts_or_its_series_and_the_two_of_the_balance_share_a_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    content = page_on(set(SOURCES), tmp_path, monkeypatch)

    assert [(drawn.file, drawn.system) for drawn in charts(content)] == [
        ("bilan", "comptabilité générale de l’État"),
        ("bilan", "comptabilité générale de l’État"),
        ("dette-negociable", "série de l’Agence France Trésor"),
        ("charge-de-la-dette", "comptabilité budgétaire de l’État"),
        ("taux-long-terme", "série d’Eurostat"),
    ]


def test_the_caveats_say_that_the_power_to_levy_tax_is_not_on_the_balance_sheet(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    content = page_on(set(SOURCES), tmp_path, monkeypatch)

    assert questions(content) == [
        "Une situation nette négative se lit-elle comme celle d’une entreprise ?",
        "La dette négociable est-elle la dette publique ?",
        "Le taux de marché est-il le taux que l’État paie sur sa dette ?",
    ]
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


def test_the_chart_tables_show_the_mart_values_in_billions_of_euros_newest_year_first(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    content = page_on(set(SOURCES), tmp_path, monkeypatch)

    owes, net, debt, interest, rate = charts(content)

    assert owes.table is net.table
    assert table_of(owes).caption is not None
    assert [(row.name, row.values) for row in table_of(owes).rows] == [
        ("2024", (1300.0, 3300.0, -2000.0)),
        ("2023", (1000.0, 3000.0, -2000.0)),
    ]
    assert [(row.name, row.values) for row in table_of(debt).rows] == [
        ("décembre 2024", (2600.0,)),
        ("décembre 2023", (2500.0,)),
    ]
    assert [(row.name, row.values) for row in table_of(interest).rows] == [
        ("2024", (49.0,)),
        ("2020", (35.0,)),
    ]
    assert [(row.name, row.values) for row in table_of(rate).rows] == [("février 2006", (3.51,))]


def test_the_balance_sheet_readings_name_the_debts_the_assets_and_the_net_position(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    content = page_on(set(SOURCES), tmp_path, monkeypatch)

    owes, net, *_ = charts(content)

    assert owes.readings[0].figure == "3\u202f300,0 Md€"
    assert owes.readings[0].beside == "fin 2024, passif"
    assert "Fin 2024, l’actif est de 1\u202f300,0 Md€." in owes.readings[0].sentence
    assert net.readings[0].beside == "fin 2024, situation nette, un passif plus grand que l’actif"


def test_the_balance_sheet_table_is_in_a_fold_that_the_two_charts_link_to(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    content = page_on(set(SOURCES), tmp_path, monkeypatch)

    owes, *_ = charts(content)
    folded = [each for fold in content.closing if isinstance(fold, Fold) for each in fold.blocks]

    assert any(each is owes.table for each in folded if isinstance(each, Table))


def test_the_summary_gives_the_last_balance_sheet_and_says_that_it_is_not_the_budget(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    content = page_on(set(SOURCES), tmp_path, monkeypatch)

    assert content.summary is not None
    assert content.summary.answer.startswith("Fin 2024, l’État possède 1\u202f300,0 Md€ et doit")
    assert "3\u202f300,0 Md€" in content.summary.answer
    assert "non du budget" in content.summary.answer
    assert content.summary.exhibits == (charts(content)[0],)
    (drawing,) = content.summary.drawings
    assert drawing.last == "3\u202f300,0 Md€ dus fin 2024"
    assert "Trait épais : ce que l’État doit. Trait fin : ce qu’il possède." in drawing.notes


def test_a_page_with_no_mart_published_has_no_figure_no_download_no_summary_and_still_builds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    content = page_on(set(), tmp_path, monkeypatch)

    assert charts(content) == []
    assert content.downloads == ()
    assert content.summary is None
    assert content.closing == ()


def test_a_page_with_one_mart_published_shows_only_that_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    content = page_on({"long_term_rate_monthly"}, tmp_path, monkeypatch)

    assert [table_of(drawn).header for drawn in charts(content)] == ["Dernier mois de l’année"]
    assert [download.name for download in content.downloads] == ["taux-long-terme"]
    assert questions(content) == ["Le taux de marché est-il le taux que l’État paie sur sa dette ?"]
    assert content.summary is None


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
    assert charts(float_page)[2].table == charts(decimal_page)[2].table
