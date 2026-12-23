import json
from pathlib import Path

import pandas as pd
import pytest

from core.parse.numbers import AmountError
from core.parse.pivot import PivotError
from core.sources.manifest import load_manifest
from core.tables.staff_rows import StaffFileError
from core.tables.state_employment import assemble
from core.tables.voted_staff_2016_2017 import LAW_CEILING, parse_staff_file
from core.tables.writer import TableError, write_table
from tests.raw import RAW, require_pinned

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


def test_columns_map_to_stages_and_the_year_before_gives_voted_and_empty_cells_give_no_row(
    tmp_path: Path,
) -> None:
    path = write_files(tmp_path)["voted-2016"][0]
    rows = parse_staff_file(path, load_manifest()["voted-2016"], "BG")
    amounts = {(year, code, stage, int(fte)) for year, _, code, stage, fte in rows_of(rows)}
    assert amounts == {
        (2016, "105", "bill", 732),
        (2016, "105", "amendments", 0),
        (2016, "105", "voted", 732),
        (2016, "105", "bill", 1123),
        (2016, "105", "amendments", -2),
        (2016, "105", "voted", 1121),
        (2016, "111", "bill", 5),
        (2016, "111", "amendments", 0),
        (2016, "111", "voted", 5),
        (2015, "105", "voted", 732),
        (2015, "105", "voted", 1123),
        (2015, "105", "voted", 9),
        (2015, "111", "voted", 5),
    }
    assert set(rows["budget_part"]) == {"BG"}


def test_an_etpt_cell_with_3_decimals_is_read_exactly_in_the_columns_that_give_a_row(
    tmp_path: Path,
) -> None:
    row = "Action extérieure;105;1;1101;Titulaires;732,125;732,125;0;732,125"
    bg = BG_2016.replace("Action extérieure;105;1;1101;Titulaires;732;732;0;732", row)
    path = write_files(tmp_path, bg=bg)["voted-2016"][0]
    rows = parse_staff_file(path, load_manifest()["voted-2016"], "BG")
    one = rows[(rows["programme_code"] == "105") & (rows["fte"] == 732.125)]
    assert sorted(zip(one["year"], one["stage"], strict=True)) == [
        (2015, "voted"),
        (2016, "bill"),
        (2016, "voted"),
    ]


def test_an_empty_year_before_cell_gives_no_2015_row(tmp_path: Path) -> None:
    files = write_files(tmp_path, bg=BG_2016.replace("Titulaires;5;5;0;5", "Titulaires;;5;0;5"))
    rows = parse_staff_file(files["voted-2016"][0], load_manifest()["voted-2016"], "BG")
    assert rows[(rows["programme_code"] == "111") & (rows["year"] == 2015)].empty


def test_a_file_with_no_column_of_the_year_before_stops_the_parser_and_names_the_file(
    tmp_path: Path,
) -> None:
    files = write_files(tmp_path, bg=BG_2016.replace(HEADER, HEADER.replace("ETPLF 2015", "Autre")))
    with pytest.raises(PivotError, match=r"LFI2016-ETP-BG-Programme\.csv: .*expected one `etplf"):
        parse_staff_file(files["voted-2016"][0], load_manifest()["voted-2016"], "BG")


def test_assemble_sums_actions_and_job_categories_by_programme_and_stage(tmp_path: Path) -> None:
    files = write_files(tmp_path)
    table = assemble(files, load_manifest())
    found = {
        (row.year, row.budget_part, row.programme_code, row.stage): row.fte
        for row in table.itertuples()
    }
    assert found == {
        (2015, "BG", "105", "voted"): 1864.0,
        (2015, "BG", "111", "voted"): 5.0,
        (2015, "BA", "613", "voted"): 2914.0,
        (2016, "BG", "105", "bill"): 1855.0,
        (2016, "BG", "105", "amendments"): -2.0,
        (2016, "BG", "105", "voted"): 1853.0,
        (2016, "BG", "111", "bill"): 5.0,
        (2016, "BG", "111", "amendments"): 0.0,
        (2016, "BG", "111", "voted"): 5.0,
        (2016, "BA", "613", "bill"): 2845.0,
        (2016, "BA", "613", "amendments"): 0.0,
        (2016, "BA", "613", "voted"): 2845.0,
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
    where = r"LFI2016-ETP-BG-Programme\.csv: line 9 \(programme 111\)"
    with pytest.raises(StaffFileError, match=f"{where}: .*{message}"):
        parse_staff_file(files["voted-2016"][0], load_manifest()["voted-2016"], "BG")


@pytest.mark.parametrize(
    ("old", "new"),
    [
        pytest.param(
            "\nAction extérieure;105;1;1101;", "\n\nAction extérieure;105;1;1101;", id="blank"
        ),
        pytest.param(
            "\nAction extérieure;105;1;1101;",
            '\n"Action\nextérieure";105;1;1101;',
            id="quoted-break",
        ),
    ],
)
def test_the_vote_check_of_2016_names_the_line_after_a_blank_line_or_a_quoted_break(
    tmp_path: Path, old: str, new: str
) -> None:
    bg = BG_2016.replace(
        "Travail;111;1;1101;Titulaires;5;5;0;5", "Travail;111;1;1101;Titulaires;5;5;1;5"
    )
    files = write_files(tmp_path, bg=bg.replace(old, new, 1))
    where = r"LFI2016-ETP-BG-Programme\.csv: line 10 \(programme 111\)"
    with pytest.raises(StaffFileError, match=f"{where}: .*bill 5 plus amendments 1 is not voted 5"):
        parse_staff_file(files["voted-2016"][0], load_manifest()["voted-2016"], "BG")


@pytest.mark.parametrize(
    ("row", "column"),
    [
        ("Action extérieure;105;1;1101;Titulaires;732;7a2;0;732", "etpplf"),
        ("Action extérieure;105;1;1101;Titulaires;732;732;0x;732", "etpamt"),
        ("Action extérieure;105;1;1101;Titulaires;732;732;0;7b2", "etplf"),
        ("Action extérieure;105;1;1101;Titulaires;7c2;732;0;732", "etplf 2015"),
    ],
    ids=["bill", "amendments", "vote", "year before"],
)
def test_a_bad_etpt_cell_names_the_file_the_line_and_the_column_of_each_column_read(
    tmp_path: Path, row: str, column: str
) -> None:
    bg = BG_2016.replace("Action extérieure;105;1;1101;Titulaires;732;732;0;732", row)
    files = write_files(tmp_path, bg=bg)
    with pytest.raises(
        AmountError,
        match=rf"^LFI2016-ETP-BG-Programme\.csv: line 5, column '{column}': Not an amount",
    ):
        assemble(files, load_manifest())


FULL_FILE_SUMS = {
    (2015, "BG"): {"voted": 1889227},
    (2015, "BA"): {"voted": 11609},
    (2016, "BG"): {"bill": 1904768, "amendments": 3465, "voted": 1908233},
    (2016, "BA"): {"bill": 11511, "amendments": 0, "voted": 11511},
    (2017, "BG"): {"bill": 1933705, "amendments": -822, "voted": 1932883},
    (2017, "BA"): {"bill": 11442, "amendments": 0, "voted": 11442},
}


def test_full_files_give_the_rows_and_the_sums_of_each_year() -> None:
    require_pinned("voted-2016", "voted-2017")
    manifest = load_manifest()
    files = {
        source_id: sorted((RAW / source_id).glob("LFI*-ETP-*-Programme.csv"))
        for source_id in ("voted-2016", "voted-2017")
    }
    table = assemble(files, manifest)
    assert table.groupby("year").size().to_dict() == {2015: 52, 2016: 156, 2017: 156}
    sums = table.groupby(["year", "budget_part", "stage"])["fte"].sum()
    for (year, part), stages in FULL_FILE_SUMS.items():
        assert {stage: sums[year, part, stage] for stage in stages} == stages
    voted = table[table["stage"] == "voted"].groupby("year")["fte"].sum()
    assert voted.to_dict() == {**LAW_CEILING, 2015: 1889227 + 11609}
    assert set(table[table["year"] == 2015]["stage"]) == {"voted"}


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
