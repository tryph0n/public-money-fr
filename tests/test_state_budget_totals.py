from decimal import Decimal
from pathlib import Path

import pandas as pd
import pytest

from core.fetch.lockfile import Lockfile
from core.parse.numbers import ScientificCell
from core.sources.manifest import load_manifest
from core.tables.build import (
    MissingRawError,
    builder_files,
    declared_manual_frames,
    load_builders,
)
from core.tables.state_budget_totals import (
    SOURCE_OF_YEAR,
    Cells,
    Result,
    Total,
    cells_by_total,
    check_totals,
    read_cells,
    read_figures,
    rounding_margin,
    run_check,
    total_of_cell,
)

RAW = Path("data/raw")
LOCK = Path("sources.lock.json")

G5_HEADER = "Mission;Programme;Titre;LFI;AE_Consommees"
CELL = ScientificCell(line=3, column_index=4, column="AE_Consommees", text="1,37324E+11")


def _figure(amount: str) -> dict[str, str]:
    return {
        "year": "2023",
        "stage": "executed",
        "budget_part": "BG",
        "credit_type": "AE",
        "amount_eur": amount,
        "law": "law",
        "article": "4",
        "url": "https://example.org",
    }


def _result(table_sum: str, cells: int, scientific=()) -> Result:
    return Result(
        Total(2023, "executed", "BG", "AE"),
        Decimal("1000"),
        "law",
        "4",
        "https://example.org",
        Decimal(table_sum),
        cells,
        tuple(scientific),
    )


@pytest.mark.parametrize(
    ("name", "year", "row", "column", "expected"),
    [
        pytest.param(
            "Annexe1-Etat_AE-2024.csv",
            2024,
            {},
            "LFI",
            Total(2024, "voted", "BG", "AE"),
            id="annex1-voted",
        ),
        pytest.param(
            "Annexe1-Etat_CP-2023.csv",
            2023,
            {},
            "Depenses_constatees",
            Total(2023, "executed", "BG", "CP"),
            id="annex1-executed-cp",
        ),
        pytest.param(
            "Annexe2-Etat_AE-2023.csv",
            2023,
            {"Programme": "Pgm - 833"},
            "AE_Consommees",
            Total(2023, "executed", "CCF", "AE"),
            id="annex2-part-by-programme-code",
        ),
        pytest.param("Annexe1-Etat_AE-2023.csv", 2023, {}, "LFI", None, id="no-voted-before-2024"),
        pytest.param(
            "Annexe1-Etat_AE-2023.csv",
            2023,
            {},
            "Total_AE_Ouvertes",
            None,
            id="stage-not-voted-nor-executed",
        ),
        pytest.param(
            "BACEA-Dev_AEN-2023.csv",
            2023,
            {"Programme": "150 - Fonds", "Libelle": "Titre 2 - Dépenses de personnel"},
            "Autorisations_consommees_nettes",
            Total(2023, "executed", "BA", "AE"),
            id="annex-budget-title-row-is-ba",
        ),
        pytest.param(
            "BAPOIA-Synt_CP-2024.csv",
            2024,
            {"Programme": "168 - Fonds", "Libelle": "Titre 3 - Autres"},
            "CP_Initiaux",
            Total(2024, "voted", "BA", "CP"),
            id="annex-budget-voted-2024",
        ),
        pytest.param(
            "BACEA-Dev_AEN-2023.csv",
            2023,
            {"Programme": "150 - Fonds", "Libelle": "Total"},
            "Autorisations_consommees_nettes",
            None,
            id="annex-budget-memo-line",
        ),
        pytest.param(
            "Annexe1-Etat_Mission-2023.csv", 2023, {}, "AE_Consommees", None, id="other-file"
        ),
    ],
)
def test_total_of_cell_maps_file_column_and_row_to_a_total(name, year, row, column, expected):
    assert total_of_cell(name, year, row, column) == expected


def test_scientific_cell_is_given_to_the_total_of_its_line_and_column():
    data = (
        f"{G5_HEADER}\n"
        "M;P1 - 200;Autres titres - Autres dépenses;5;1,37324E+11\n"
        "M;P2 - 201;Autres titres - Autres dépenses;6;12\n"
    ).encode()
    found = cells_by_total("Annexe1-Etat_AE-2023.csv", 2023, data)
    total = Total(2023, "executed", "BG", "AE")
    assert [(n, c.line, c.column, c.text) for n, c in found.scientific[total]] == [
        ("Annexe1-Etat_AE-2023.csv", 2, "AE_Consommees", "1,37324E+11")
    ]
    assert found.non_empty[total] == 2
    assert not found.elsewhere


def test_scientific_cell_of_a_column_outside_the_totals_is_kept_apart():
    data = (f"{G5_HEADER};Report\nM;P1 - 200;T;5;7;1,5E+3\n").encode()
    found = cells_by_total("Annexe1-Etat_AE-2023.csv", 2023, data)
    assert not found.scientific
    assert [(c.line, c.column) for _, c in found.elsewhere] == [(2, "Report")]


@pytest.mark.parametrize(
    ("table_sum", "cells", "scientific", "outcome"),
    [
        pytest.param("1002", 4, (), "passed", id="above-the-law-at-the-tolerance"),
        pytest.param("1002.5", 4, (), "failed", id="above-the-law-over-the-tolerance"),
        pytest.param("998", 4, (), "passed", id="below-the-law-at-the-tolerance"),
        pytest.param("997.5", 4, (), "failed", id="below-the-law-over-the-tolerance"),
        pytest.param("501000", 4, (("f.csv", CELL),), "not comparable", id="above-at-margin"),
        pytest.param("501001", 4, (("f.csv", CELL),), "failed", id="above-over-margin"),
        pytest.param("-499000", 4, (("f.csv", CELL),), "not comparable", id="below-at-margin"),
        pytest.param("-499001", 4, (("f.csv", CELL),), "failed", id="below-over-margin"),
    ],
)
def test_outcome_applies_the_tolerance_or_the_rounding_margin_of_scientific_cells(
    table_sum, cells, scientific, outcome
):
    assert _result(table_sum, cells, scientific).outcome == outcome


def test_rounding_margin_is_half_a_unit_of_the_last_digit_shown():
    assert rounding_margin("1,37324E+11") == Decimal("500000")
    assert rounding_margin("1,728E+11") == Decimal("50000000")


def test_check_totals_passes_the_scientific_cells_of_the_total_to_its_result():
    found = cells_by_total(
        "Annexe1-Etat_AE-2023.csv",
        2023,
        f"{G5_HEADER}\nM;P1 - 200;T;5;1,37324E+11\nM;P2 - 201;T;6;12\n".encode(),
    )
    table = pd.DataFrame(
        {
            "year": [2023, 2023],
            "stage": ["executed", "executed"],
            "budget_part": ["BG", "BG"],
            "credit_type": ["AE", "AE"],
            "amount_eur": [Decimal("137324000000"), Decimal("12")],
        }
    )
    [result] = check_totals(table, found, [_figure("137324000012")])
    assert [(n, c.line, c.column, c.text) for n, c in result.scientific] == [
        ("Annexe1-Etat_AE-2023.csv", 2, "AE_Consommees", "1,37324E+11")
    ]
    assert (result.cells, result.outcome) == (2, "not comparable")


def test_check_totals_sums_the_table_by_total_and_ignores_other_stages():
    table = pd.DataFrame(
        {
            "year": [2023, 2023, 2023, 2024],
            "stage": ["executed", "executed", "opened", "executed"],
            "budget_part": ["BG", "BG", "BG", "BG"],
            "credit_type": ["AE", "AE", "AE", "AE"],
            "amount_eur": [Decimal("400.25"), Decimal("599.75"), Decimal("9"), Decimal("7")],
        }
    )
    cells = Cells()
    cells.non_empty[Total(2023, "executed", "BG", "AE")] = 2
    [result] = check_totals(table, cells, [_figure("1000")])
    assert (result.table_sum, result.difference, result.cells, result.outcome) == (
        Decimal("1000.00"),
        Decimal("0.00"),
        2,
        "passed",
    )


def test_law_figures_give_one_cited_figure_for_each_total_of_2023_to_2025():
    figures = read_figures()
    keys = [(int(f["year"]), f["stage"], f["budget_part"], f["credit_type"]) for f in figures]
    expected = {
        (year, stage, part, credit)
        for year, stage in [
            (2024, "voted"),
            (2025, "voted"),
            (2023, "executed"),
            (2024, "executed"),
            (2025, "executed"),
        ]
        for part in ("BG", "BA", "CAS", "CCF")
        for credit in ("AE", "CP")
    }
    assert len(keys) == 40
    assert set(keys) == expected
    assert all(f["law"] and f["article"] and f["url"].startswith("https://") for f in figures)


def test_no_total_of_the_built_table_fails_against_the_laws():
    if not LOCK.exists():
        pytest.skip("raw files not downloaded")
    lock = Lockfile.load(LOCK)
    manifest = load_manifest()
    registered = load_builders()
    (builder,) = (b for b in registered if b.table == "state_budget_lines")
    try:
        files = builder_files(builder, lock, RAW, manifest, declared_manual_frames(registered))
    except MissingRawError as error:
        pytest.skip(f"raw files not downloaded: {error}")
    results, _ = run_check(builder.build(files, manifest), RAW, lock)
    assert len(results) == 40
    assert [r.total for r in results if r.outcome == "failed"] == []
    assert {r.total.year for r in results if r.outcome == "not comparable"} == {2023}


@pytest.mark.parametrize("cache", ["no-entry", "file-not-in-cache"])
def test_read_cells_raises_missing_raw_error_naming_the_source_to_fetch(
    tmp_path: Path, cache: str
) -> None:
    lock = Lockfile.load(LOCK)
    year = min(SOURCE_OF_YEAR)
    source_id = SOURCE_OF_YEAR[year]
    if cache == "no-entry":
        lock.entries.pop(source_id)
    with pytest.raises(MissingRawError, match=rf"source {source_id} .*run fetch {source_id}"):
        read_cells(tmp_path, lock, [year])
