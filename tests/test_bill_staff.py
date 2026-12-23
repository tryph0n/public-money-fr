from pathlib import Path

import pytest

from core.sources.manifest import load_manifest
from core.tables.bill_staff import FILES, SOURCE_IDS, changes, load_staff
from core.tables.build import BuildError
from core.tables.state_employment import assemble
from tests.raw import RAW, require_pinned

MANIFEST = load_manifest()
HEADER_2019 = "PHASE;Type de Budget;Code Programme;Programme;T2 AE=CP  PLF 2019;ETPT PLF 2019"
FILE_2019 = f"""{HEADER_2019}
PLF 2019;Budget général;105;Europe;660 989 072;8 094
PLF 2019;Budget général;146;Equipement;;
PLF 2019;Budgets annexes;613;Soutien;5;10 686
"""
HEADER_2021 = "Exercice;loi;typeBudget;ministere;mission;programme;ETPT PLF;;"
FILE_2021 = f"""{HEADER_2021}
2021;PLF;BG;06;EC;139;133 787;;
2021;PLF;BG;12;DC;192;0;;
2021;PLF;BG;12;DC;193;;;
2021;PLF;BA;23;XC;613;10 544;;
;;;;;;;;
;;;;;;;;
"""


def load(tmp_path: Path, year: int, text: str):
    source = MANIFEST[f"plf-{year}-bill"]
    path = tmp_path / FILES[year].file_name
    path.write_bytes(text.encode("cp1252"))
    return load_staff(source, {path.name: path})


@pytest.mark.parametrize(
    ("year", "text", "expected"),
    [
        pytest.param(
            2019,
            FILE_2019,
            {("BG", "105"): 8094.0, ("BA", "613"): 10686.0},
            id="year in the phase cell, empty cells give no row",
        ),
        pytest.param(
            2021,
            FILE_2021,
            {("BG", "139"): 133787.0, ("BG", "192"): 0.0, ("BA", "613"): 10544.0},
            id="a published 0 gives a row, an empty cell and separator-only lines give none",
        ),
    ],
)
def test_the_bill_staff_gives_one_row_for_each_filled_cell_in_the_stage_bill(
    tmp_path: Path, year: int, text: str, expected: dict
) -> None:
    rows = load(tmp_path, year, text)
    assert {(r.budget_part, r.programme_code): float(r.fte) for r in rows.itertuples()} == expected
    assert set(rows["stage"]) == {"bill"}
    assert set(rows["year"]) == {year}


@pytest.mark.parametrize(
    ("text", "message"),
    [
        pytest.param(
            FILE_2021.replace("typeBudget", "type"),
            r"PLF_2021_emplois\.csv: .*no column \['typeBudget'\]",
            id="missing column",
        ),
        pytest.param(
            FILE_2021.replace(";192;", ";19;"),
            r"PLF_2021_emplois\.csv: .*line 3: programme '19' is not a three-digit code",
            id="programme code of two digits",
        ),
        pytest.param(
            FILE_2021.replace("133 787", "n/a"),
            r"PLF_2021_emplois\.csv: .*line 2, column 'ETPT PLF': Not an amount: 'n/a'",
            id="staff figure that is not a number",
        ),
    ],
)
def test_a_bad_file_stops_the_build_and_the_message_names_the_file_and_the_row(
    tmp_path: Path, text: str, message: str
) -> None:
    with pytest.raises(BuildError, match=message):
        load(tmp_path, 2021, text)


FULL_FILE_SUMS = {
    (2019, "BG"): (49, 1_953_311),
    (2019, "BA"): (2, 11_349),
    (2020, "BG"): (49, 1_939_264),
    (2020, "BA"): (2, 11_164),
    (2021, "BG"): (49, 1_934_410),
    (2021, "BA"): (2, 11_138),
    (2022, "BG"): (49, 1_938_621),
    (2022, "BA"): (2, 11_066),
}


def test_full_files_give_the_rows_and_sums_of_the_bill_files() -> None:
    require_pinned(*(f"{SOURCE_IDS[year]}/{FILES[year].file_name}" for year in FILES))
    files = {SOURCE_IDS[year]: [RAW / SOURCE_IDS[year] / FILES[year].file_name] for year in FILES}
    table = assemble(files, MANIFEST)
    grouped = table.groupby(["year", "budget_part"])["fte"].agg(["size", "sum"])
    assert set(table["stage"]) == {"bill"}
    assert {key: (row["size"], row["sum"]) for key, row in grouped.iterrows()} == FULL_FILE_SUMS


@pytest.mark.parametrize("phase", ["LFI 2019", "PLF", "PLF 2019 bis"])
def test_a_phase_cell_that_is_not_plf_and_a_year_stops_the_build_and_names_the_row(
    tmp_path: Path, phase: str
) -> None:
    text = FILE_2019.replace("PLF 2019;Budgets annexes", f"{phase};Budgets annexes")
    with pytest.raises(BuildError, match=rf"line 4: phase '{phase}', expected PLF and a year"):
        load(tmp_path, 2019, text)


@pytest.mark.parametrize(
    ("year", "unit"),
    [
        (2019, "the column name says ETPT."),
        (2020, "the column is named etp, not ETPT."),
        (2021, "the column name says ETPT."),
        (2022, "the column name says ETPT."),
    ],
)
def test_the_change_note_names_the_staff_column_only_when_it_is_not_called_etpt(
    year: int, unit: str
) -> None:
    assert f"Unit: {unit} The sums" in changes(year)
