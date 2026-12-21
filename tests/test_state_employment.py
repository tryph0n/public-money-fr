from pathlib import Path

import pandas as pd
import pytest

from core.parse.pivot import PivotError
from core.sources.manifest import load_manifest
from core.tables import state_employment
from core.tables.build import BuildError
from core.tables.state_employment import assemble
from core.tables.voted_staff_2016_2017 import LAW_CEILING, parse_staff_file
from core.tables.writer import read_metadata, write_table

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
Travail;111;1;1101;Titulaires;5;5;;5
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


def test_source_without_parser_fails_the_build(tmp_path: Path) -> None:
    with pytest.raises(BuildError, match="voted-2018: no parser"):
        assemble({"voted-2018": []}, load_manifest())


def test_builder_notes_are_accepted_by_write_table(tmp_path: Path) -> None:
    (builder,) = state_employment.builders()
    table = assemble(write_files(tmp_path), load_manifest())
    path = tmp_path / "state_employment.parquet"
    write_table(table, builder.table, path, list(builder.source_ids), changes=builder.changes)
    assert set(read_metadata(path).changes) == set(builder.source_ids)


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
