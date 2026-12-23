import dataclasses
import json
from pathlib import Path

import pandas as pd
import pytest

from core.fetch.adapters import RECORDS_FILE
from core.sources.manifest import load_manifest
from core.tables.staff_rows import StaffFileError
from core.tables.state_employment import assemble
from core.tables.voted_staff_records import (
    FILES,
    parse_staff_records,
    read_staff_records,
    staff_rows,
)
from tests.raw import RAW, require_pinned

MANIFEST = load_manifest()

ETP_FIELDS = ("etpplf", "etpamt", "etplf", "etplf_2010")
ETPT_FIELDS = ("etpt_plf", "etpt_amt", "etpt_lf", "etpt_lf_2013")
ETP_2013_FIELDS = ("etpplf", "etpamt", "etplf", "etplf_2012")


def record(fields: tuple[str, ...], programme, bill, amendments, voted, previous=999, **more):
    names = dict(zip(fields, (bill, amendments, voted, previous), strict=True))
    return {
        "mission": "Mission",
        "programme": programme,
        "action": "1",
        "categorie_d_emploi": "1009",
        "emploi": "Label",
        **names,
        **more,
    }


def write(tmp_path: Path, records: list[dict]) -> Path:
    path = tmp_path / RECORDS_FILE
    path.write_text(json.dumps(records), encoding="utf-8")
    return path


def found(rows: pd.DataFrame) -> dict[tuple[str, str, str], float]:
    return {(r.budget_part, r.programme_code, r.stage): float(r.fte) for r in rows.itertuples()}


@pytest.mark.parametrize(
    ("source_id", "fields", "part"),
    [
        pytest.param("voted-2011-staff", ETP_FIELDS, "BG", id="etp family"),
        pytest.param("voted-2014-staff-ba", ETPT_FIELDS, "BA", id="etpt family"),
    ],
)
def test_each_field_gives_its_stage_a_zero_gives_a_row_and_previous_year_and_totals_give_none(
    tmp_path: Path, source_id: str, fields: tuple[str, ...], part: str
) -> None:
    path = write(
        tmp_path,
        [
            record(fields, "143", 10, 2, 12),
            record(fields, "151", 0, 0, 0),
            record(fields, None, 500, 5, 505, mission="Total Mission"),
        ],
    )
    assert found(parse_staff_records(path, MANIFEST[source_id])) == {
        (part, "143", "bill"): 10.0,
        (part, "143", "amendments"): 2.0,
        (part, "143", "voted"): 12.0,
        (part, "151", "bill"): 0.0,
        (part, "151", "amendments"): 0.0,
        (part, "151", "voted"): 0.0,
    }


def test_two_records_of_one_programme_give_one_row_a_stage_with_their_sum(tmp_path: Path) -> None:
    path = write(
        tmp_path,
        [
            record(ETP_FIELDS, "143", 10, 1, 11),
            record(ETP_FIELDS, "143", 20, -2, 18, categorie_d_emploi="1010"),
        ],
    )
    table = assemble({"voted-2012-staff-bg": [path]}, MANIFEST)
    assert {(r.stage, r.fte, r.source_id) for r in table.itertuples()} == {
        ("bill", 30.0, "voted-2012-staff-bg"),
        ("amendments", -1.0, "voted-2012-staff-bg"),
        ("voted", 29.0, "voted-2012-staff-bg"),
    }


def test_a_record_whose_vote_is_not_bill_plus_amendments_stops_naming_source_and_programme(
    tmp_path: Path,
) -> None:
    path = write(
        tmp_path,
        [record(ETP_FIELDS, "143", 10, 1, 11), record(ETP_FIELDS, "215", 10, 1, 110)],
    )
    with pytest.raises(StaffFileError) as error:
        parse_staff_records(path, MANIFEST["voted-2011-staff"])
    message = str(error.value)
    assert "voted-2011-staff" in message
    assert "programme 215" in message
    assert "programme 143" not in message


def test_a_record_with_no_programme_and_no_total_mission_stops(tmp_path: Path) -> None:
    path = write(tmp_path, [record(ETPT_FIELDS, None, 1, 0, 1)])
    with pytest.raises(StaffFileError, match="no programme and not a total"):
        parse_staff_records(path, MANIFEST["voted-2014-staff-bg"])


def test_a_record_dropped_before_the_rows_step_does_not_shift_the_number_that_an_error_names(
    tmp_path: Path,
) -> None:
    source = MANIFEST["voted-2014-staff-bg"]
    path = write(
        tmp_path,
        [record(ETPT_FIELDS, "143", 1, 0, 1), record(ETPT_FIELDS, None, 1, 0, 1)],
    )
    table = read_staff_records(path, source).drop(index=1)
    with pytest.raises(StaffFileError, match=r"voted-2014-staff-bg: record 2 \(programme None\)"):
        staff_rows(table, source)


def test_a_record_with_the_three_values_empty_gives_no_row_and_one_or_two_empty_stop(
    tmp_path: Path,
) -> None:
    source = MANIFEST["voted-2011-staff"]
    empty = record(ETP_FIELDS, "143", None, None, None)
    assert found(parse_staff_records(write(tmp_path, [empty]), source)) == {}
    one_null = record(ETP_FIELDS, "215", 10, None, 10)
    absent = record(ETP_FIELDS, "151", 10, 0, 10)
    del absent["etpamt"]
    for bad, programme in ((one_null, "215"), (absent, "151")):
        with pytest.raises(StaffFileError, match=f"programme {programme}.*empty value"):
            parse_staff_records(write(tmp_path, [empty, bad]), source)


def test_a_records_file_without_a_stage_field_or_of_another_year_is_refused(
    tmp_path: Path,
) -> None:
    records = [record(ETP_FIELDS, "143", 10, 0, 10)]
    with pytest.raises(StaffFileError, match="no field"):
        parse_staff_records(write(tmp_path, records), MANIFEST["voted-2014-staff-bg"])
    other_year = dataclasses.replace(MANIFEST["voted-2011-staff"], last_year=2014)
    with pytest.raises(StaffFileError, match="the layout is of 2011"):
        parse_staff_records(write(tmp_path, records), other_year)


def test_general_budget_2013_voted_is_bill_plus_amendments_not_the_field_etplf_and_totals_give_none(
    tmp_path: Path,
) -> None:
    ten_times = [
        record(ETP_2013_FIELDS, "143", 1_900_000, -300, 19_000_000),
        record(ETP_2013_FIELDS, "151", 3_453, -92, 34_610),
        record(ETP_2013_FIELDS, None, 1_903_453, -392, 19_030_610, mission="Total Mission"),
    ]
    rows = parse_staff_records(write(tmp_path, ten_times), MANIFEST["voted-2013-staff-bg"])
    assert found(rows) == {
        ("BG", "143", "bill"): 1_900_000.0,
        ("BG", "143", "amendments"): -300.0,
        ("BG", "143", "voted"): 1_899_700.0,
        ("BG", "151", "bill"): 3_453.0,
        ("BG", "151", "amendments"): -92.0,
        ("BG", "151", "voted"): 3_361.0,
    }


def test_annex_budgets_2013_values_with_a_fractional_part_are_thousands_and_whole_values_stay(
    tmp_path: Path,
) -> None:
    annex = [
        record(ETP_2013_FIELDS, "613", 3.016, 0, 3.016),
        record(ETP_2013_FIELDS, "623", 8.84, 0, 8.84),
        record(ETP_2013_FIELDS, "624", 4.0, 0, 4.0),
    ]
    rows = parse_staff_records(write(tmp_path, annex), MANIFEST["voted-2013-staff-ba"])
    assert {(r.programme_code, r.stage): float(r.fte) for r in rows.itertuples()} == {
        ("613", "bill"): 3016.0,
        ("613", "amendments"): 0.0,
        ("613", "voted"): 3016.0,
        ("623", "bill"): 8840.0,
        ("623", "amendments"): 0.0,
        ("623", "voted"): 8840.0,
        ("624", "bill"): 4.0,
        ("624", "amendments"): 0.0,
        ("624", "voted"): 4.0,
    }


@pytest.mark.parametrize(
    ("bill", "amendments"),
    [pytest.param(None, 0, id="empty bill"), pytest.param(10, None, id="empty amendments")],
)
def test_general_budget_2013_record_with_an_empty_bill_or_amendments_stops(
    tmp_path: Path, bill: int | None, amendments: int | None
) -> None:
    records = [record(ETP_2013_FIELDS, "215", bill, amendments, 100)]
    with pytest.raises(StaffFileError, match="programme 215.*empty value"):
        parse_staff_records(write(tmp_path, records), MANIFEST["voted-2013-staff-bg"])


@pytest.mark.parametrize(
    ("source_id", "records", "message"),
    [
        pytest.param(
            "voted-2013-staff-bg",
            [record(ETP_2013_FIELDS, "143", 1_903_453, -391, 0)],
            r"amendments: sum -391, producer's total -392; voted: sum 1903062, "
            r"producer's total 1903061",
            id="general budget, two stages differ",
        ),
        pytest.param(
            "voted-2013-staff-ba",
            [
                record(ETP_2013_FIELDS, "613", 2.0, 0, 2.0),
                record(ETP_2013_FIELDS, "624", 9.859, 0, 9.859),
            ],
            r"bill: sum 9861, producer's total 11860; .*voted: sum 9861, producer's total 11860",
            id="annex budgets, a whole value of thousands missed",
        ),
    ],
)
def test_2013_sums_that_differ_from_the_producers_totals_stop_with_both_numbers(
    tmp_path: Path, source_id: str, records: list[dict], message: str
) -> None:
    with pytest.raises(StaffFileError, match=message):
        parse_staff_records(write(tmp_path, records), MANIFEST[source_id])


def test_each_layout_names_the_dataset_of_its_manifest_entry() -> None:
    assert {key: layout.dataset for key, layout in FILES.items()} == {
        key: MANIFEST[key].access["dataset_id"] for key in FILES
    }


FULL_FILE = {
    # source id: (programmes, bill, amendments, voted) as published on 27 November 2026
    "voted-2011-staff": (52, 1_962_905, -562, 1_962_343),
    "voted-2012-staff-bg": (52, 1_923_336, -831, 1_922_505),
    "voted-2012-staff-ba": (3, 11_985, 0, 11_985),
    "voted-2013-staff-bg": (54, 1_903_453, -392, 1_903_061),
    "voted-2013-staff-ba": (3, 11_860, 0, 11_860),
    "voted-2014-staff-bg": (56, 1_894_253, 417, 1_894_670),
    "voted-2014-staff-ba": (3, 11_754, 0, 11_754),
}


@pytest.mark.parametrize("source_id", list(FULL_FILE))
def test_full_file_gives_a_row_a_programme_and_stage_and_the_published_sums(
    source_id: str,
) -> None:
    require_pinned(f"{source_id}/{RECORDS_FILE}")
    programmes, *sums = FULL_FILE[source_id]
    table = assemble({source_id: [RAW / source_id / RECORDS_FILE]}, MANIFEST)
    assert len(table) == 3 * programmes
    by_stage = table.groupby("stage")["fte"].sum()
    assert [by_stage[stage] for stage in ("bill", "amendments", "voted")] == sums
