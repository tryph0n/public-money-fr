import json
from pathlib import Path

import pandas as pd
import pytest

from core.fetch.adapters import RECORDS_FILE
from core.sources.manifest import load_manifest
from core.tables.state_employment import assemble
from core.tables.voted_staff_2023 import StaffRecordError, parse_staff_records

RAW = Path("data/raw")
SOURCE = load_manifest()["voted-2023-staff"]


def record(programme: float, category: float, bill, amendments, voted, **more) -> dict:
    return {
        "annee": 2023.0,
        "budget": "BG",
        "code_programme": programme,
        "code_categorie_d_emploi": category,
        "code_categorie_d_emploi0": "Label",
        "etpt_plf_2023": bill,
        "etpt_amendements_2023": amendments,
        "etpt_lfi_2023": voted,
        **more,
    }


def write(tmp_path: Path, records: list[dict]) -> Path:
    path = tmp_path / RECORDS_FILE
    path.write_text(json.dumps(records), encoding="utf-8")
    return path


def found(rows: pd.DataFrame) -> dict[tuple[str, str, str], float]:
    return {(r.budget_part, r.programme_code, r.stage): float(r.fte) for r in rows.itertuples()}


def test_each_field_gives_its_stage_and_an_empty_value_gives_no_row(tmp_path: Path) -> None:
    path = write(
        tmp_path,
        [
            record(105.0, 1200.0, 10.5, 2.0, 12.5),
            record(613.0, 1200.0, 7.0, 0.0, 7.0, budget="BA"),
            record(151.0, 1200.0, None, None, None),
        ],
    )
    assert found(parse_staff_records(path, SOURCE)) == {
        ("BG", "105", "bill"): 10.5,
        ("BG", "105", "amendments"): 2.0,
        ("BG", "105", "voted"): 12.5,
        ("BA", "613", "bill"): 7.0,
        ("BA", "613", "amendments"): 0.0,
        ("BA", "613", "voted"): 7.0,
    }


def test_two_job_categories_of_one_programme_give_one_row_a_stage_with_their_sum(
    tmp_path: Path,
) -> None:
    path = write(tmp_path, [record(105.0, 1200.0, 10, 1, 11), record(105.0, 1300.0, 20, 2, 22)])
    table = assemble({"voted-2023-staff": [path]}, load_manifest())
    assert {(r.stage, r.fte, r.source_id) for r in table.itertuples()} == {
        ("bill", 30.0, "voted-2023-staff"),
        ("amendments", 3.0, "voted-2023-staff"),
        ("voted", 33.0, "voted-2023-staff"),
    }


def test_a_record_where_bill_plus_amendments_differs_from_voted_names_the_record(
    tmp_path: Path,
) -> None:
    path = write(tmp_path, [record(105.0, 1200.0, 10, 1, 11), record(113.0, 1300.0, 20, 2, 23)])
    with pytest.raises(StaffRecordError, match=r"record 2 \(programme 113, category 1300"):
        parse_staff_records(path, SOURCE)


@pytest.mark.parametrize(
    ("bad", "message"),
    [
        pytest.param({"annee": 2022.0}, "year 2022", id="another year"),
        pytest.param({"budget": "CAS"}, "budget part CAS", id="special account"),
    ],
)
def test_a_record_of_another_year_or_part_fails(tmp_path: Path, bad: dict, message: str) -> None:
    path = write(tmp_path, [record(105.0, 1200.0, 1, 0, 1, **bad)])
    with pytest.raises(StaffRecordError, match=message):
        parse_staff_records(path, SOURCE)


def test_a_number_with_an_exponent_fails(tmp_path: Path) -> None:
    text = json.dumps([record(105.0, 1200.0, 1, 0, 1)]).replace(
        '"etpt_plf_2023": 1,', '"etpt_plf_2023": 1e3,'
    )
    path = tmp_path / RECORDS_FILE
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match="exponent"):
        parse_staff_records(path, SOURCE)


FULL_FILE_SUMS = {
    ("BG", "bill"): 1_949_886.27,
    ("BG", "amendments"): 283.1,
    ("BG", "voted"): 1_950_169.37,
    ("BA", "bill"): 10_944.33,
    ("BA", "amendments"): -20.0,
    ("BA", "voted"): 10_924.33,
}


@pytest.mark.skipif(not (RAW / "voted-2023-staff").exists(), reason="raw files not downloaded")
def test_full_file_gives_a_row_a_programme_and_stage_and_the_sums_of_the_export() -> None:
    files = {"voted-2023-staff": [RAW / "voted-2023-staff" / RECORDS_FILE]}
    table = assemble(files, load_manifest())
    assert len(table) == 150
    sums = table.groupby(["budget_part", "stage"])["fte"].sum()
    for key, total in FULL_FILE_SUMS.items():
        assert sums.loc[key] == pytest.approx(total)
