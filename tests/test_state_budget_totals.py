from decimal import Decimal

import pandas as pd
import pytest

from core.parse.numbers import ScientificCell
from core.tables.state_budget_totals import (
    Cells,
    Result,
    Total,
    cells_by_total,
    check_totals,
    read_figures,
    total_of_cell,
)

G5_HEADER = "Mission;Programme;Titre;LFI;AE_Consommees"
CELL = ScientificCell(line=3, column_index=4, column="AE_Consommees", text="1,37324E+11")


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
        pytest.param("1002", 4, (), "passed", id="within-tolerance-at-the-limit"),
        pytest.param("1002.5", 4, (), "failed", id="just-over-tolerance"),
        pytest.param("1000", 4, (("f.csv", CELL),), "not comparable", id="scientific-cell"),
        pytest.param("5000", 4, (("f.csv", CELL),), "not comparable", id="scientific-over"),
    ],
)
def test_outcome_applies_half_a_euro_per_cell_and_skips_scientific_totals(
    table_sum, cells, scientific, outcome
):
    assert _result(table_sum, cells, scientific).outcome == outcome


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
    figures = [
        {
            "year": "2023",
            "stage": "executed",
            "budget_part": "BG",
            "credit_type": "AE",
            "amount_eur": "1000",
            "law": "law",
            "article": "4",
            "url": "https://example.org",
        }
    ]
    [result] = check_totals(table, cells, figures)
    assert (result.table_sum, result.difference, result.cells, result.outcome) == (
        Decimal("1000.00"),
        Decimal("0.00"),
        2,
        "passed",
    )


def test_law_figures_give_one_cited_figure_for_each_total_of_2023_to_2025():
    figures = read_figures()
    keys = {(f["year"], f["stage"], f["budget_part"], f["credit_type"]) for f in figures}
    assert len(figures) == len(keys) == 40
    assert all(f["law"] and f["article"] and f["url"].startswith("https://") for f in figures)
