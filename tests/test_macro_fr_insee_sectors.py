from pathlib import Path

import pandas as pd
import pytest

from core.tables.build import BuildError
from core.tables.macro_fr_insee_sectors import (
    DEBT_ID,
    DEFICIT_ID,
    SHEETS,
    Sheet,
    column_letters,
    insee_sector_rows,
    parse_sheet,
)
from core.tables.manual import DEFAULT_ROWS_DIR, rows_path

FILE = Path("econ-fin-pub-deficit-secteur.xlsx")
BILLIONS, POINTS = SHEETS


def sheet_cells(unit_line: str = "en milliards d'euros", **changes: object) -> pd.DataFrame:
    """A sheet with the years 1958 to 1960 in row 4 and the six labels in rows 5 to 10."""
    cells: list[list[object]] = [
        ["title", None, None, None],
        [None, None, None, None],
        [unit_line, None, None, None],
        ["Administrations publiques", 1958, 1959, 1960],
        ["Administration publique centrale ", -1.5, -2.5, 3.0],
        ["État", "nd", -2.0, 1.25],
        ["Organismes divers d'administration centrale", "nd", -0.5, 0.5],
        ["Administrations publiques locales", 0.5, 0.25, 0.5],
        ["Administrations de sécurité sociale", 0.1, 0.1, 0.1],
        ["Ensemble ", -0.9, -2.1, 3.6],
    ]
    frame = pd.DataFrame(cells, dtype=object)
    for place, value in changes.items():
        row, column = place.removeprefix("r").split("c")
        frame.iat[int(row) - 1, int(column)] = value
    return frame


def read(frame: pd.DataFrame, sheet: Sheet = BILLIONS) -> list[tuple[int, str | None, float, str]]:
    rows = parse_sheet(frame, sheet, FILE, DEFICIT_ID)
    assert {(r.month, r.indicator, r.is_forecast, r.source_id) for r in rows} == {
        (None, "net_lending", False, DEFICIT_ID)
    }
    return [(r.year, r.sector, r.value, r.unit) for r in rows]


def test_a_sheet_in_billions_gives_euros_with_the_sign_and_no_row_for_nd_or_the_odac() -> None:
    rows = read(sheet_cells())
    assert (1958, "S1311", -1.5e9, "eur") in rows
    assert (1960, "S13", 3.6e9, "eur") in rows
    assert not [r for r in rows if r[1] == "state" and r[0] == 1958]
    assert [r[0] for r in rows if r[1] == "state"] == [1959, 1960]
    assert len(rows) == 3 * 4 + 2


def test_a_sheet_in_points_of_gdp_keeps_the_values_as_pct_gdp() -> None:
    frame = sheet_cells("en % du PIB")
    assert (1959, "S1313", 0.25, "pct_gdp") in read(frame, POINTS)


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"r3c0": "en millions d'euros"}, r"sheet Figure 1, cell A3: the unit line"),
        ({"r4c2": 1960}, r"sheet Figure 1, cell C4: year 1960 does not follow 1958"),
        ({"r4c2": 1959.5}, r"sheet Figure 1, cell C4: 1959.5 is not a whole year"),
        ({"r4c2": "1959"}, r"sheet Figure 1, cell C4: '1959' is not a whole year"),
        ({"r6c0": "Etat"}, r"sheet Figure 1, cell A6: the label is 'Etat'"),
        ({"r10c0": None}, r"sheet Figure 1, cell A10: the label is None"),
        (
            {"r7c0": "État", "r6c0": "Organismes divers d'administration centrale"},
            r"sheet Figure 1, cell A6",
        ),
        ({"r5c3": "n.d."}, r"sheet Figure 1, cell D5: 'n.d.' is neither a number nor nd"),
        ({"r8c1": None}, r"sheet Figure 1, cell B8: None is neither a number nor nd"),
    ],
    ids=[
        "other unit",
        "years not consecutive",
        "year with decimals",
        "year as text",
        "label spelled otherwise",
        "label missing",
        "labels swapped",
        "amount as text",
        "amount empty",
    ],
)
def test_a_sheet_that_breaks_the_layout_stops_with_the_file_the_sheet_and_the_cell(
    changes: dict[str, object], message: str
) -> None:
    with pytest.raises(BuildError, match=rf"^{FILE}, {message}"):
        parse_sheet(sheet_cells(**changes), BILLIONS, FILE, DEFICIT_ID)


@pytest.mark.parametrize(
    ("index", "name"), [(0, "A"), (1, "B"), (25, "Z"), (26, "AA"), (77, "BZ"), (702, "AAA")]
)
def test_column_letters_name_the_columns_of_a_sheet(index: int, name: str) -> None:
    assert column_letters(index) == name


def test_the_committed_rows_give_the_published_values_of_both_files_in_euros_and_points() -> None:
    files = {s: [rows_path(DEFAULT_ROWS_DIR, s, "macro_fr")] for s in (DEFICIT_ID, DEBT_ID)}
    rows = {(r.source_id, r.year, r.sector, r.unit): r.value for r in insee_sector_rows(files)}
    assert rows[(DEFICIT_ID, 2025, "S13", "eur")] == -151.592e9
    assert rows[(DEFICIT_ID, 2025, "state", "pct_gdp")] == -4.3
    assert rows[(DEBT_ID, 2025, "S1311", "eur")] == 2891.7e9
    assert rows[(DEBT_ID, 1978, "S13", "pct_gdp")] == 21.6
    assert (DEFICIT_ID, 1958, "state", "eur") not in rows
    assert (DEFICIT_ID, 1959, "state", "eur") in rows
