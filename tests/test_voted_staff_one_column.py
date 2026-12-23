import json
from pathlib import Path

import pandas as pd
import pytest

from core.sources.manifest import load_manifest
from core.tables.build import BuildError
from core.tables.staff_file import parse_staff_file
from core.tables.staff_rows import StaffFileError
from core.tables.state_employment import SOURCES, assemble
from core.tables.voted_staff_one_column import FILES, LAW_CEILING, changes
from tests.raw import RAW, require_pinned

HEADER_2018 = (
    "Année LFI;Type de Budget;Code Mission;Mission;Code Programme;Programme;"
    "T2 AE=CP  LFI 2018; AE HORS T2 LFI 2018; CP HORS T2 LFI 2018;"
    "AE (T2 + HORS T2)  LFI2018;CP (T2 + HORS T2)  LFI 2018;ETPT LFI 2018;"
    "Code Ministère;Ministère"
)
FILE_2018 = f"""{HEADER_2018}
2018;Budget général;AA;Action extérieure;105;Europe;622 163 978;1;2;3;4;7 793;MIN01;Affaires
2018;Budget général;AA;Action extérieure;151;Consulaire;5;1;2;3;4;;MIN01;Affaires
2018;Comptes de concours financiers;CF;Prêts;851;Prêts;9;1;2;3;4;;MIN02;Économie
2018;Budgets annexes;BA;Contrôle aérien;613;Soutien;7;1;2;3;4;10 000;MIN03;Transports
"""
HEADER_2021 = "Exercice;loi;typeBudget;ministere;mission;programme;ETPT LFI 2021"
FILE_2021 = f"""{HEADER_2021}
2021;LFI;BG                  ;01;AA;105;8 068
2021;LFI;BG                  ;12;CA;126;
2021;LFI;BG                  ;12;DC;127;0
2021;LFI;BA;40;CO;613;10 985,5
"""


def source_id(year: int) -> str:
    return "voted-2019-staff" if year == 2019 else f"voted-{year}"


def record_2019(part: str, programme: str, etpt, year: int = 2019) -> dict:
    return {
        "annee_lfi": str(year),
        "type_de_budget": part,
        "code_mission": "AA",
        "mission": "Mission",
        "code_programme": programme,
        "programme": "Label",
        "t2_ae_cp_lfi_2019": 622163978,
        "ae_hors_t2_lfi_2019": 1,
        "etpt_lfi_2019": etpt,
        "code_ministere": "MIN01",
        "ministere": "Ministère",
    }


def parse_2019(tmp_path: Path, records: list[dict]) -> pd.DataFrame:
    path = tmp_path / FILES[2019].file_name
    path.write_text(json.dumps(records), encoding="utf-8")
    return parse_staff_file(path, FILES[2019], 2019, "voted-2019-staff")


def parse(tmp_path: Path, year: int, text: str, encoding: str = "cp1252") -> pd.DataFrame:
    path = tmp_path / FILES[year].file_name
    path.write_bytes(text.encode(encoding))
    return parse_staff_file(path, FILES[year], year, source_id(year))


def found(rows: pd.DataFrame) -> dict[tuple[str, str], float]:
    return {(r.budget_part, r.programme_code): float(r.fte) for r in rows.itertuples()}


@pytest.mark.parametrize(
    ("year", "text", "expected"),
    [
        pytest.param(
            2018,
            FILE_2018,
            {("BG", "105"): 7793.0, ("BA", "613"): 10000.0},
            id="2018 shape: label of the budget, special account and empty cells give no row",
        ),
        pytest.param(
            2021,
            FILE_2021,
            {("BG", "105"): 8068.0, ("BG", "127"): 0.0, ("BA", "613"): 10985.5},
            id="2020 shape: padded BG, decimal comma, 0 gives a row, empty cell gives no row",
        ),
        pytest.param(
            2021,
            FILE_2021.replace("8 068", "8 068,125"),
            {("BG", "105"): 8068.125, ("BG", "127"): 0.0, ("BA", "613"): 10985.5},
            id="an ETPT cell with 3 decimals is kept, it is not euros",
        ),
    ],
)
def test_etpt_column_gives_voted_by_budget_part_and_credit_columns_give_no_row(
    tmp_path: Path, year: int, text: str, expected: dict
) -> None:
    rows = parse(tmp_path, year, text)
    assert found(rows) == expected
    assert set(rows["stage"]) == {"voted"}
    assert set(rows["year"]) == {year}
    assert len(rows) == len(expected)


def test_records_of_2019_give_voted_by_budget_part_empty_values_and_credit_fields_give_no_row(
    tmp_path: Path,
) -> None:
    rows = parse_2019(
        tmp_path,
        [
            record_2019("Budget général", "105", 7793),
            record_2019("Budget général", "151", None),
            record_2019("Comptes d'affectation spéciale", "731", None),
            record_2019("Budgets annexes", "613", 10545),
            record_2019("Budget général", "127", 0),
        ],
    )
    assert found(rows) == {("BG", "105"): 7793.0, ("BA", "613"): 10545.0, ("BG", "127"): 0.0}
    assert set(rows["stage"]) == {"voted"}
    assert set(rows["year"]) == {2019}


def test_assemble_names_the_source_id_in_the_error_of_the_records_of_2019(tmp_path: Path) -> None:
    path = tmp_path / FILES[2019].file_name
    path.write_text(json.dumps([record_2019("Comptes d'affectation spéciale", "731", 5)]))
    with pytest.raises(
        BuildError, match=f"^{path.name}: voted-2019-staff: record 1: budget part CAS"
    ):
        assemble({"voted-2019-staff": [path]}, load_manifest())


def test_records_without_the_etpt_field_fail_naming_the_source_and_the_field(
    tmp_path: Path,
) -> None:
    path = tmp_path / FILES[2019].file_name
    path.write_text(json.dumps([{"annee_lfi": "2019", "type_de_budget": "Budget général"}]))
    with pytest.raises(StaffFileError, match=r"^voted-2019-staff: no field .*code_programme"):
        parse_staff_file(path, FILES[2019], 2019, "voted-2019-staff")


def test_change_note_of_2019_names_the_field_the_unit_and_the_missing_stages() -> None:
    note = changes(2019)
    assert "the field 'etpt_lfi_2019' gives voted" in note
    assert "these records those of the annex budgets" in note
    assert "no bill and no amendments" in note
    assert "ETPT LFI 2019" in note
    assert "ceiling" not in note


def test_a_special_account_with_an_etpt_value_fails(tmp_path: Path) -> None:
    text = FILE_2018.replace("9;1;2;3;4;;MIN02", "9;1;2;3;4;5;MIN02")
    with pytest.raises(StaffFileError, match="budget part .*CCF"):
        parse(tmp_path, 2018, text)


def test_a_row_of_another_year_fails(tmp_path: Path) -> None:
    with pytest.raises(StaffFileError, match="expected 2021"):
        parse(tmp_path, 2021, FILE_2021.replace("2021;LFI;BA", "2020;LFI;BA"))


@pytest.mark.parametrize(
    ("old", "new", "line", "message"),
    [
        ("8 068", "8x068", 2, "column 'ETPT LFI 2021': Not an amount"),
        ("2021;LFI;BA", "2020;LFI;BA", 5, "year 2020, expected 2021"),
        ("2021;LFI;BA", "2021;LFI;XX", 5, "XX"),
    ],
    ids=["bad ETPT cell", "another year", "unknown budget part"],
)
def test_an_error_of_a_row_of_a_csv_file_names_the_file_the_line_and_the_column(
    tmp_path: Path, old: str, new: str, line: int, message: str
) -> None:
    path = tmp_path / FILES[2021].file_name
    path.write_bytes(FILE_2021.replace(old, new).encode("cp1252"))
    with pytest.raises(BuildError, match=rf"^{path.name}: voted-2021: line {line}.*{message}"):
        assemble({"voted-2021": [path]}, load_manifest())


def test_missing_etpt_column_fails(tmp_path: Path) -> None:
    with pytest.raises(StaffFileError, match="ETPT LFI 2021"):
        parse(tmp_path, 2021, FILE_2021.replace("ETPT LFI 2021", "ETP LFI 2021"))


def test_assemble_loads_the_file_of_each_layout_under_its_source_id(tmp_path: Path) -> None:
    files = {}
    for year, text in ((2018, FILE_2018), (2021, FILE_2021)):
        path = tmp_path / FILES[year].file_name
        path.write_bytes(text.encode("cp1252"))
        files[f"voted-{year}"] = [path]
    path_2019 = tmp_path / "2019" / FILES[2019].file_name
    path_2019.parent.mkdir()
    path_2019.write_text(json.dumps([record_2019("Budget général", "105", 7793)]))
    files["voted-2019-staff"] = [path_2019]
    table = assemble(files, load_manifest())
    assert {(r.source_id, r.year, r.budget_part, r.programme_code) for r in table.itertuples()} == {
        ("voted-2018", 2018, "BG", "105"),
        ("voted-2018", 2018, "BA", "613"),
        ("voted-2019-staff", 2019, "BG", "105"),
        ("voted-2021", 2021, "BG", "105"),
        ("voted-2021", 2021, "BG", "127"),
        ("voted-2021", 2021, "BA", "613"),
    }
    assert {source_id(year) for year in FILES} <= set(SOURCES)


FULL_FILE_SUMS = {
    (2018, "BG"): (49, 1_948_952),
    (2018, "BA"): (2, 11_381),
    (2019, "BG"): (49, 1_942_308),
    (2019, "BA"): (2, 11_208),
    (2020, "BG"): (49, 1_931_959),
    (2020, "BA"): (2, 11_149),
    (2021, "BG"): (48, 1_934_021),
    (2021, "BA"): (2, 11_108),
    (2022, "BG"): (49, 1_930_484.82),
    (2022, "BA"): (2, 10_985),
}


def test_full_files_give_the_rows_and_sums_of_the_finance_law() -> None:
    require_pinned(*(f"{source_id(year)}/{FILES[year].file_name}" for year in FILES))
    files = {source_id(year): [RAW / source_id(year) / FILES[year].file_name] for year in FILES}
    table = assemble(files, load_manifest())
    grouped = table.groupby(["year", "budget_part"])["fte"].agg(["size", "sum"])
    for key, (count, total) in FULL_FILE_SUMS.items():
        assert grouped.loc[key, "size"] == count
        assert grouped.loc[key, "sum"] == pytest.approx(total, abs=0.005)
    by_year = table.groupby("year")["fte"].sum()
    for year, ceiling in LAW_CEILING.items():
        assert abs(by_year[year] - ceiling) <= 0.5 * (grouped.loc[year, "size"].sum())
