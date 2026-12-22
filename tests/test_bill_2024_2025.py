import json
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from core.sources.manifest import load_manifest
from core.tables.bill_2024_2025 import CHANGES, non_empty_cells, parse_bill_records
from core.tables.bill_sources import load
from core.tables.build import BuildError
from core.tables.schemas import LABEL_FRAME, LABEL_FRAME_KEY
from core.tables.writer import validate_table

SOURCE = load_manifest()["plf-2024-bill"]
RECORD: dict[str, Any] = {
    "ae_plf": 100.0,
    "cp_plf": 90.0,
    "ae_prev_fdc_adp": 5.0,
    "cp_prev_fdc_adp": 6.0,
    "categorie": 31.0,
    "code_mission": "EB",
    "code_titre": "3",
    "libelle_programme": "Programme A",
    "mission": "Mission A",
    "programme": 344.0,
    "type_mission": "BG",
}
RECORDS = [
    RECORD,
    {**RECORD, "ae_plf": 1.0, "cp_plf": None},
    {**RECORD, "categorie": 21.0, "code_titre": "2", "ae_plf": 20.0, "cp_plf": 20.0},
    {
        **RECORD,
        "type_mission": "CAS",
        "programme": 791.0,
        "libelle_programme": "Programme B",
        "mission": "Mission B",
        "code_mission": "YB",
        "ae_plf": 7.0,
        "cp_plf": 7.0,
    },
]


def write(folder: Path, records: list[dict[str, Any]]) -> Path:
    path = folder / "records.json"
    path.write_text(json.dumps(records), encoding="utf-8")
    return path


def amounts(rows: pd.DataFrame) -> dict[tuple[str, str, str, str], float]:
    return {
        (r.budget_part, r.programme_code, r.title_group, r.credit_type): r.amount_eur
        for r in rows.itertuples()
    }


def test_the_records_give_the_bill_by_title_group_and_no_forecast_of_attached_funds(
    tmp_path: Path,
) -> None:
    rows, labels = parse_bill_records(write(tmp_path, RECORDS), SOURCE)
    validate_table(rows, "state_budget_lines")
    validate_table(labels, "label_frame", schema=LABEL_FRAME, key=LABEL_FRAME_KEY)
    assert set(rows["stage"]) == {"bill"}
    assert set(rows["year"]) == {2024}
    assert amounts(rows) == {
        ("BG", "344", "other", "AE"): 101,
        ("BG", "344", "other", "CP"): 90,
        ("BG", "344", "T2", "AE"): 20,
        ("BG", "344", "T2", "CP"): 20,
        ("CAS", "791", "other", "AE"): 7,
        ("CAS", "791", "other", "CP"): 7,
    }
    columns = ["budget_part", "programme_code", "programme_label", "mission_code", "mission_label"]
    assert labels[columns].values.tolist() == [
        ["BG", "344", "Programme A", "EB", "Mission A"],
        ["CAS", "791", "Programme B", "YB", "Mission B"],
    ]


def test_each_non_empty_amount_is_counted_with_its_part_and_credit_type(tmp_path: Path) -> None:
    cells = non_empty_cells(write(tmp_path, RECORDS), SOURCE).value_counts().to_dict()
    assert cells == {("BG", "AE"): 3, ("BG", "CP"): 2, ("CAS", "AE"): 1, ("CAS", "CP"): 1}


@pytest.mark.parametrize(
    ("records", "message"),
    [
        pytest.param(
            [{k: v for k, v in record.items() if k != "code_titre"} for record in RECORDS],
            r"no column \['code_titre'\]",
            id="missing-field",
        ),
        pytest.param(
            [RECORD, {**RECORD, "programme": 344.5}],
            r"record 2: programme '344\.5' is not a three-digit",
            id="programme-not-whole",
        ),
        pytest.param(
            [RECORD, {**RECORD, "ae_plf": "n/a"}],
            r"record 2, field 'ae_plf': Not an amount",
            id="amount-not-a-number",
        ),
    ],
)
def test_a_wrong_record_stops_the_load_and_names_the_file_and_the_record(
    tmp_path: Path, records: list[dict[str, Any]], message: str
) -> None:
    path = write(tmp_path, records)
    with pytest.raises(BuildError, match=rf"^records\.json: .*{message}"):
        load(SOURCE, {"records.json": path})


def test_the_change_note_of_2024_names_the_last_update_of_the_manifest() -> None:
    date = SOURCE.last_update.date
    assert f"of its last update ({date.day} {date:%B} {date.year})" in CHANGES["plf-2024-bill"]
