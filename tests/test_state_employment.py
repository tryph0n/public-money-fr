import json
from pathlib import Path

import pandas as pd
import pytest

from core.parse.pivot import PivotError
from core.sources.manifest import load_manifest
from core.tables.staff_rows import StaffFileError
from core.tables.state_employment import assemble
from core.tables.voted_staff_2016_2017 import LAW_CEILING, parse_staff_file
from core.tables.writer import TableError, write_table

RAW = Path("data/raw")
HEADER = (
    "Mission;Programme;Action;Code catégorie d'emploi;Catégorie Emploi;"
    "ETPLF 2015;ETPPLF;ETPAMT; ETPLF"
)
BG_2016 = f"""Gestion;2016;;;;;;;
Type Budget;Budget général;;;;;;;
;;;;;Données;;;
{HEADER}
Action extérieure;105;1;1101;Titulaires;732;732;0;732
Action extérieure;105;1;1103;CDD;1 123;1 123;-2;1 121
Action extérieure;105;2;1101;Titulaires;9;;;
Total Action extérieure;;;;;1 864;1 855;-2;1 853
Travail;111;1;1101;Titulaires;5;5;0;5
"""
BA_2016 = f"""Gestion;2016;;;;;;;
Type Budget;Budgets annexes;;;;;;;
;;;;;Données;;;
{HEADER}
Contrôle aérien;613;1;1200;Cadres;2 914;2 845;0;2 845
"""


def write_files(tmp_path: Path, bg: str = BG_2016, ba: str = BA_2016) -> dict[str, list[Path]]:
    paths = []
    for part, text in (("BG", bg), ("BA", ba)):
        path = tmp_path / f"LFI2016-ETP-{part}-Programme.csv"
        path.write_bytes(text.encode("cp1252"))
        paths.append(path)
    return {"voted-2016": paths}


def rows_of(frame: pd.DataFrame) -> set[tuple]:
    return set(frame.itertuples(index=False, name=None))


def test_columns_map_to_stages_and_totals_previous_year_and_empty_cells_give_no_row(
    tmp_path: Path,
) -> None:
    path = write_files(tmp_path)["voted-2016"][0]
    rows = parse_staff_file(path, load_manifest()["voted-2016"], "BG")
    amounts = {(code, stage, int(fte)) for _, _, code, stage, fte in rows_of(rows)}
    assert amounts == {
        ("105", "bill", 732),
        ("105", "amendments", 0),
        ("105", "voted", 732),
        ("105", "bill", 1123),
        ("105", "amendments", -2),
        ("105", "voted", 1121),
        ("111", "bill", 5),
        ("111", "amendments", 0),
        ("111", "voted", 5),
    }
    assert set(rows["year"]) == {2016}
    assert set(rows["budget_part"]) == {"BG"}


def test_assemble_sums_actions_and_job_categories_by_programme_and_stage(tmp_path: Path) -> None:
    files = write_files(tmp_path)
    table = assemble(files, load_manifest())
    found = {
        (row.budget_part, row.programme_code, row.stage): row.fte for row in table.itertuples()
    }
    assert found == {
        ("BG", "105", "bill"): 1855.0,
        ("BG", "105", "amendments"): -2.0,
        ("BG", "105", "voted"): 1853.0,
        ("BG", "111", "bill"): 5.0,
        ("BG", "111", "amendments"): 0.0,
        ("BG", "111", "voted"): 5.0,
        ("BA", "613", "bill"): 2845.0,
        ("BA", "613", "amendments"): 0.0,
        ("BA", "613", "voted"): 2845.0,
    }
    assert set(table["source_id"]) == {"voted-2016"}
    assert table["fte"].dtype == "float64"


def test_budget_part_of_the_preamble_must_be_the_one_of_the_file(tmp_path: Path) -> None:
    path = write_files(tmp_path)["voted-2016"][1]
    with pytest.raises(PivotError, match="budget part 'BA', expected 'BG'"):
        parse_staff_file(path, load_manifest()["voted-2016"], "BG")


def test_missing_stage_column_fails(tmp_path: Path) -> None:
    files = write_files(tmp_path, bg=BG_2016.replace("ETPAMT", "ETPXXX"))
    with pytest.raises(PivotError, match="etpamt"):
        parse_staff_file(files["voted-2016"][0], load_manifest()["voted-2016"], "BG")


@pytest.mark.parametrize(
    ("row", "message"),
    [
        ("Travail;111;1;1101;Titulaires;5;5;1;5", "bill 5 plus amendments 1 is not voted 5"),
        ("Travail;111;1;1101;Titulaires;5;5;;5", "cannot run on an empty value"),
    ],
    ids=["bill plus amendments is not the vote", "an empty amendments cell"],
)
def test_a_row_where_bill_plus_amendments_is_not_the_vote_stops_the_parser(
    tmp_path: Path, row: str, message: str
) -> None:
    files = write_files(tmp_path, bg=BG_2016.replace("Travail;111;1;1101;Titulaires;5;5;0;5", row))
    where = r"LFI2016-ETP-BG-Programme\.csv: data row 4, .* \(programme 111\)"
    with pytest.raises(StaffFileError, match=f"{where}: .*{message}"):
        parse_staff_file(files["voted-2016"][0], load_manifest()["voted-2016"], "BG")


FULL_FILE_SUMS = {
    (2016, "BG"): {"bill": 1904768, "amendments": 3465, "voted": 1908233},
    (2016, "BA"): {"bill": 11511, "amendments": 0, "voted": 11511},
    (2017, "BG"): {"bill": 1933705, "amendments": -822, "voted": 1932883},
    (2017, "BA"): {"bill": 11442, "amendments": 0, "voted": 11442},
}


@pytest.mark.skipif(
    not all((RAW / f"voted-{year}").exists() for year in (2016, 2017)),
    reason="raw files not downloaded",
)
def test_full_files_give_156_rows_a_year_and_sums_that_equal_the_finance_law() -> None:
    manifest = load_manifest()
    files = {
        source_id: sorted((RAW / source_id).glob("LFI*-ETP-*-Programme.csv"))
        for source_id in ("voted-2016", "voted-2017")
    }
    table = assemble(files, manifest)
    assert table.groupby("year").size().to_dict() == {2016: 156, 2017: 156}
    sums = table.groupby(["year", "budget_part", "stage"])["fte"].sum()
    for (year, part), stages in FULL_FILE_SUMS.items():
        assert {stage: sums[year, part, stage] for stage in stages} == stages
    voted = table[table["stage"] == "voted"].groupby("year")["fte"].sum()
    assert voted.to_dict() == LAW_CEILING


def test_a_row_with_no_programme_code_is_not_dropped_and_stops_the_write(tmp_path: Path) -> None:
    record = {
        "annee": 2023.0,
        "budget": "BG",
        "code_programme": None,
        "code_categorie_d_emploi": 1200.0,
        "etpt_plf_2023": 1.0,
        "etpt_amendements_2023": 0.0,
        "etpt_lfi_2023": 1.0,
    }
    path = tmp_path / "records.json"
    path.write_text(json.dumps([record]), encoding="utf-8")
    table = assemble({"voted-2023-staff": [path]}, load_manifest())
    assert len(table) == 3
    with pytest.raises(TableError):
        write_table(table, "state_employment", tmp_path / "out.parquet", ["voted-2023-staff"])
