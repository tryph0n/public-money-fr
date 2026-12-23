import json
import zipfile
from decimal import Decimal
from pathlib import Path

import pandas as pd
import pytest

from core.fetch.adapters import RECORDS_FILE
from core.parse.budget_rows import BudgetRowError
from core.parse.numbers import AmountError
from core.sources.manifest import load_manifest
from core.tables.build import BuildError
from core.tables.executed_staff import CSV_2017, RECORDS_2018, parse_sheet
from core.tables.staff_rows import StaffFileError, staff_cell_amount
from core.tables.state_employment import assemble
from core.tables.voted_staff_one_column import parse_staff_file
from tests.raw import RAW, require_pinned

MANIFEST = load_manifest()
HEADER_2017 = (
    'Année RAP;Type de Budget;Code Programme;"EXEC T2 (AE=CP)  2017\nRAP 2017";'
    '"EXEC ETPT\n 2017\nRAP 2017"'
)
FILE_2017 = f"""{HEADER_2017}
2017;Budget général;105;641 872 005;7 803
2017;Budget général;151;5;
2017;Budget général;127;5;0
2017;Budgets annexes;613;9;10 000
""".replace("\n", "\r\n")


def sheet(*rows: tuple) -> pd.DataFrame:
    return pd.DataFrame(
        rows,
        columns=["exercice", "loi", "typeBudget", "ministere", "mission", "programme", "ETPT EXEC"],
    ).astype(object)


def record(programme: object, budget: str, etpt: object, year: int = 2018) -> dict:
    return {
        "annee_rap": year,
        "type_de_budget": budget,
        "code_programme": programme,
        "exec_etpt_2018_rap_2018": etpt,
        "exec_ae_hors_t2_2018_rap_2018": 123456,
    }


def found(rows: pd.DataFrame) -> dict[tuple[str, str], float]:
    return {(r.budget_part, r.programme_code): float(r.fte) for r in rows.itertuples()}


def test_csv_2017_with_line_breaks_in_the_header_gives_executed_by_budget_part(
    tmp_path: Path,
) -> None:
    path = tmp_path / CSV_2017.file_name
    path.write_bytes(FILE_2017.encode("cp1252"))
    rows = parse_staff_file(path, CSV_2017, 2017, "execution-2017")
    assert found(rows) == {("BG", "105"): 7803.0, ("BG", "127"): 0.0, ("BA", "613"): 10000.0}
    assert set(rows["stage"]) == {"executed"}


def test_records_2018_give_executed_and_an_empty_value_or_special_account_gives_no_row(
    tmp_path: Path,
) -> None:
    records = [
        record(105.0, "Budget général", 7791),
        record(151.0, "Budget général", None),
        record(613.0, "Budgets annexes", 10000),
        record(731.0, "Comptes d'affectation spéciale", None),
    ]
    path = tmp_path / RECORDS_FILE
    path.write_text(json.dumps(records), encoding="utf-8")
    rows = parse_staff_file(path, RECORDS_2018, 2018, "execution-2018-staff")
    assert found(rows) == {("BG", "105"): 7791.0, ("BA", "613"): 10000.0}
    assert set(rows["stage"]) == {"executed"}
    assert set(rows["year"]) == {2018}


@pytest.mark.parametrize(
    ("year", "rows", "expected"),
    [
        pytest.param(
            2019,
            [
                ("2019", "PLR", "BG", "01", "AA", "105", 8113.79),
                ("2019", "PLR", "BG", "10", "JA", "107", 40863),
                ("2019", "PLR", "BG", "12", "CA", "126", None),
                ("2019", "PLR", "BA", "23", "XC", "613", 0),
            ],
            {("BG", "105"): 8113.79, ("BG", "107"): 40863.0, ("BA", "613"): 0.0},
            id="2019: text year, float and integer cells, empty cell, 0",
        ),
        pytest.param(
            2020,
            [
                (2020, "PLR", "BG                  ", "01", "AA", 105.0, 8122.41),
                (2020, "PLR", "BA                  ", "12", "XJ", 624.0, 495.39),
            ],
            {("BG", "105"): 8122.41, ("BA", "624"): 495.39},
            id="2020: integer year, padded budget, programme read as a number",
        ),
    ],
)
def test_workbook_gives_executed_with_the_exact_value_of_each_cell(
    year: int, rows: list, expected: dict
) -> None:
    result = parse_sheet(sheet(*rows), "PLR.xls", year)
    assert found(result) == expected
    assert set(result["stage"]) == {"executed"}


def test_workbook_float_noise_is_read_as_the_value_that_the_cell_shows() -> None:
    cells = ((165, 4113.8099999999995), (166, 33612.729999999996), (216, 11377.999999999998))
    rows = sheet(*((2020, "PLR", "BG", "01", "AA", code, value) for code, value in cells))
    result = parse_sheet(rows, "PLR.xls", 2020)
    assert list(result["fte"]) == [Decimal("4113.81"), Decimal("33612.73"), Decimal("11378")]


@pytest.mark.parametrize(
    ("row", "error", "message"),
    [
        pytest.param(
            (2019, "PLR", "CAS", "01", "AA", "731", 5.0),
            StaffFileError,
            "budget part CAS",
            id="special account with a value",
        ),
        pytest.param(
            (2018, "PLR", "BG", "01", "AA", "105", 5.0),
            StaffFileError,
            "expected 2019",
            id="another year",
        ),
        pytest.param(
            (2019, "PLR", "BG", "01", "AA", "105", 1e22),
            BudgetRowError,
            "exponent",
            id="number with an exponent",
        ),
    ],
)
def test_workbook_row_that_cannot_be_loaded_as_published_fails(
    row: tuple, error: type, message: str
) -> None:
    with pytest.raises(error, match=message):
        parse_sheet(sheet(row), "PLR.xls", 2019)


@pytest.mark.parametrize(
    ("rows", "error", "message"),
    [
        pytest.param(
            [
                (2019, "PLR", "BG", "01", "AA", "105", 5.0),
                (2019, "PLR", "BG", "01", "AA", "106", "5x"),
            ],
            AmountError,
            "^PLR.xls: row 3, column 'ETPT EXEC': Not an amount",
            id="bad text ETPT cell",
        ),
        pytest.param(
            [(2018, "PLR", "BG", "01", "AA", "105", 5.0)],
            StaffFileError,
            "^PLR.xls: row 2: year 2018, expected 2019",
            id="another year",
        ),
        pytest.param(
            [(2019, "PLR", "XX", "01", "AA", "105", 5.0)],
            BudgetRowError,
            "^PLR.xls: row 2: .*XX",
            id="unknown budget part",
        ),
    ],
)
def test_an_error_of_a_row_of_a_workbook_names_the_file_the_row_and_the_column(
    rows: list, error: type, message: str
) -> None:
    with pytest.raises(error, match=message):
        parse_sheet(sheet(*rows), "PLR.xls", 2019)


def write_workbook(path: Path, rows: dict[int, list[str]]) -> None:
    """Write a one-sheet workbook whose cells are text, each row at the sheet row of its key."""
    cells = "".join(
        f'<row r="{number}">'
        + "".join(
            f'<c r="{chr(65 + column)}{number}" t="inlineStr"><is><t>{text}</t></is></c>'
            for column, text in enumerate(row)
        )
        + "</row>"
        for number, row in rows.items()
    )
    ns = "http://schemas.openxmlformats.org"
    ct = "application/vnd.openxmlformats"
    sheet_ct = f"{ct}-officedocument.spreadsheetml"
    parts = {
        "[Content_Types].xml": f'<Types xmlns="{ns}/package/2006/content-types">'
        f'<Default Extension="rels" ContentType="{ct}-package.relationships+xml"/>'
        f'<Override PartName="/xl/workbook.xml" ContentType="{sheet_ct}.sheet.main+xml"/>'
        f'<Override PartName="/xl/worksheets/sheet1.xml" ContentType="{sheet_ct}.worksheet+xml"/>'
        "</Types>",
        "_rels/.rels": f'<Relationships xmlns="{ns}/package/2006/relationships">'
        '<Relationship Id="rId1" Target="xl/workbook.xml" '
        f'Type="{ns}/officeDocument/2006/relationships/officeDocument"/></Relationships>',
        "xl/workbook.xml": f'<workbook xmlns="{ns}/spreadsheetml/2006/main" '
        f'xmlns:r="{ns}/officeDocument/2006/relationships">'
        '<sheets><sheet name="S" sheetId="1" r:id="rId1"/></sheets></workbook>',
        "xl/_rels/workbook.xml.rels": f'<Relationships xmlns="{ns}/package/2006/relationships">'
        '<Relationship Id="rId1" Target="worksheets/sheet1.xml" '
        f'Type="{ns}/officeDocument/2006/relationships/worksheet"/></Relationships>',
        "xl/worksheets/sheet1.xml": f'<worksheet xmlns="{ns}/spreadsheetml/2006/main">'
        f"<sheetData>{cells}</sheetData></worksheet>",
    }
    with zipfile.ZipFile(path, "w") as archive:
        for name, text in parts.items():
            archive.writestr(name, text)


def test_a_blank_row_of_a_workbook_keeps_its_place_in_the_row_that_an_error_names(
    tmp_path: Path,
) -> None:
    header = list(sheet().columns)
    path = tmp_path / "PLR.xlsx"
    good = ["2019", "PLR", "BG", "01", "AA", "105", "5"]
    bad = ["2019", "PLR", "BG", "01", "AA", "106", "5x"]
    write_workbook(path, {1: header, 2: good, 4: bad})
    table = pd.read_excel(path, dtype=object, engine="calamine")
    with pytest.raises(AmountError, match="^PLR.xlsx: row 4, column 'ETPT EXEC': Not an amount"):
        parse_sheet(table, path.name, 2019)


def test_a_bad_etpt_cell_of_the_csv_of_2017_names_the_file_the_line_and_the_column(
    tmp_path: Path,
) -> None:
    path = tmp_path / CSV_2017.file_name
    path.write_bytes(FILE_2017.replace("7 803", "7x803").encode("cp1252"))
    with pytest.raises(
        BuildError,
        match=rf"^{path.name}: execution-2017: line 5, column 'EXEC ETPT 2017 RAP 2017': Not an",
    ):
        assemble({"execution-2017": [path]}, MANIFEST)


def test_workbook_without_the_executed_column_fails() -> None:
    with pytest.raises(StaffFileError, match="ETPT EXEC"):
        parse_sheet(sheet().rename(columns={"ETPT EXEC": "ETP EXEC"}), "PLR.xls", 2019)


def test_assemble_loads_the_csv_of_2017_under_its_source_id(tmp_path: Path) -> None:
    path = tmp_path / CSV_2017.file_name
    path.write_bytes(FILE_2017.encode("cp1252"))
    table = assemble({"execution-2017": [path]}, MANIFEST)
    assert {(r.source_id, r.year, r.stage, r.programme_code) for r in table.itertuples()} == {
        ("execution-2017", 2017, "executed", "105"),
        ("execution-2017", 2017, "executed", "127"),
        ("execution-2017", 2017, "executed", "613"),
    }


def test_assemble_names_the_source_id_in_the_error_of_the_records_of_2018(tmp_path: Path) -> None:
    path = tmp_path / RECORDS_FILE
    path.write_text(json.dumps([record(731.0, "Comptes d'affectation spéciale", 5)]))
    with pytest.raises(
        BuildError, match=f"^{RECORDS_FILE}: execution-2018-staff: record 1: budget part CAS"
    ):
        assemble({"execution-2018-staff": [path]}, MANIFEST)


FULL_SOURCES = ("execution-2017", "execution-2018-staff", "execution-2019", "execution-2020")
FULL_FILE_SUMS = {
    (2017, "BG"): (49, 1_900_105),
    (2017, "BA"): (2, 11_087),
    (2018, "BG"): (49, 1_912_239),
    (2018, "BA"): (2, 11_010),
    (2019, "BG"): (49, 1_919_313.81),
    (2019, "BA"): (2, 10_967.18),
    (2020, "BG"): (50, 1_912_401.07),
    (2020, "BA"): (2, 10_916.39),
}


def test_full_files_give_the_rows_and_sums_of_the_raw_files() -> None:
    require_pinned(*FULL_SOURCES)
    files = {source: sorted((RAW / source).iterdir()) for source in FULL_SOURCES}
    table = assemble(files, MANIFEST)
    grouped = table.groupby(["year", "budget_part"])["fte"].agg(["size", "sum"])
    for key, (count, total) in FULL_FILE_SUMS.items():
        assert grouped.loc[key, "size"] == count
        assert grouped.loc[key, "sum"] == pytest.approx(total, abs=0.005)


@pytest.mark.parametrize("cell", [1234.567, "1234,567"], ids=["float", "text"])
def test_an_fte_cell_with_3_decimals_is_read_with_its_3_decimals(cell: object) -> None:
    assert staff_cell_amount(cell, "x") == Decimal("1234.567")
