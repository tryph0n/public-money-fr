import re
from pathlib import Path

import pandas as pd
import pytest

from core.sources.manifest import load_manifest
from core.tables.bill_2019 import non_empty_cells, parse_bill_file
from core.tables.bill_sources import load
from core.tables.build import BuildError
from core.tables.schemas import LABEL_FRAME, LABEL_FRAME_KEY
from core.tables.writer import validate_table

FIXTURES = Path(__file__).parent / "fixtures" / "bill_2019"
BG = FIXTURES / "BG.csv"
CAS = FIXTURES / "CAS.csv"
BG_NAME = "PLF 2019 budget général par mission sur l’axe nature.csv"
SOURCE = load_manifest()["plf-2019-bill"]


def amounts(rows: pd.DataFrame) -> dict[tuple[str, str, str, str], float]:
    return {
        (r.budget_part, r.programme_code, r.title_group, r.credit_type): r.amount_eur
        for r in rows.itertuples()
    }


def test_a_file_gives_the_bill_by_title_group_and_no_row_for_an_empty_cell() -> None:
    rows, labels = parse_bill_file(BG, SOURCE)
    validate_table(rows, "state_budget_lines")
    validate_table(labels, "label_frame", schema=LABEL_FRAME, key=LABEL_FRAME_KEY)
    assert set(rows["stage"]) == {"bill"}
    assert set(rows["year"]) == {2019}
    assert amounts(rows) == {
        ("BG", "105", "T2", "AE"): 44090361 + 20896669,
        ("BG", "105", "T2", "CP"): 44090361 + 20896669,
        ("BG", "105", "other", "AE"): 30862362,
        ("BG", "105", "other", "CP"): 30862362 + 2783145,
        ("BG", "185", "other", "AE"): 0,
        ("BG", "185", "other", "CP"): 0,
    }


def test_the_programmes_of_the_special_accounts_come_with_their_labels_and_mission_code() -> None:
    rows, labels = parse_bill_file(CAS, SOURCE)
    assert set(rows["budget_part"]) == {"CAS"}
    assert labels[["programme_code", "mission_code", "mission_label"]].values.tolist() == [
        ["791", "YL", "Aides à l'acquisition de véhicules propres"],
        ["792", "YL", "Aides à l'acquisition de véhicules propres"],
    ]
    assert labels["programme_label"].tolist() == [
        "Contribution au financement de l'attribution d'aides à l'acquisition de véhicules propres",
        "Contribution au financement de l'attribution d'aides au retrait de véhicules polluants",
    ]


def test_each_non_empty_cell_is_counted_with_its_part_and_credit_type() -> None:
    cells = non_empty_cells(BG, SOURCE).value_counts().to_dict()
    assert cells == {("BG", "AE"): 4, ("BG", "CP"): 5}


@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        pytest.param(
            "Code Titre", "Titre code", r"no column \['Code Titre'\]", id="missing-column"
        ),
        pytest.param(
            ";105;", ";10;", r"line 2: programme '10' is not a three-digit code", id="bad-programme"
        ),
        pytest.param(
            ";44 090 361;",
            ";44 090 361 EUR;",
            r"line 2, column 'AE PLF 2019': Not an amount",
            id="bad-amount",
        ),
    ],
)
def test_a_wrong_file_stops_the_load_and_names_the_file_and_the_row(
    tmp_path: Path, old: str, new: str, message: str
) -> None:
    path = tmp_path / BG_NAME
    path.write_bytes(BG.read_bytes().replace(old.encode("cp1252"), new.encode("cp1252"), 1))
    with pytest.raises(BuildError, match=rf"^{re.escape(BG_NAME)}: .*{message}"):
        load(SOURCE, {BG_NAME: path})
