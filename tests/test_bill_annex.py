import re
from pathlib import Path

import pandas as pd
import pytest

from core.sources.manifest import load_manifest
from core.tables.bill_annex import (
    FILE_2015,
    NOMENCLATURE_FILE,
)
from core.tables.bill_annex import FILE_2016 as NAME_2016
from core.tables.bill_annex import FILE_2017 as NAME_2017
from core.tables.bill_annex import FILE_2018 as NAME_2018
from core.tables.bill_annex import FILE_2019 as NAME_2019
from core.tables.bill_sources import count_cells, load

FIXTURES = Path(__file__).parent / "fixtures"
RECORDS = FIXTURES / "voted_2010_2014" / "ba_2012.json"
FILE = FIXTURES / "bill_annex" / FILE_2015
NOMENCLATURE = FIXTURES / "bill_annex" / NOMENCLATURE_FILE
MANIFEST = load_manifest()
PATHS_2015 = {FILE.name: FILE, NOMENCLATURE.name: NOMENCLATURE}
FILE_2016, FILE_2017, FILE_2018, FILE_2019 = (
    FIXTURES / "bill_annex" / name for name in (NAME_2016, NAME_2017, NAME_2018, NAME_2019)
)
PATHS_2019 = {FILE_2019.name: FILE_2019}


def amounts(rows: pd.DataFrame) -> dict[tuple[str, str, str], float]:
    return {
        (r.programme_code, r.title_group, r.credit_type): r.amount_eur for r in rows.itertuples()
    }


def test_a_records_dataset_gives_the_bill_of_the_year_of_its_entry() -> None:
    ((rows, labels),) = load(MANIFEST["plf-2013-bill-ba"], {"records.json": RECORDS})
    assert set(zip(rows["year"], rows["stage"], rows["budget_part"], strict=True)) == {
        (2013, "bill", "BA")
    }
    assert amounts(rows)[("613", "T2", "AE")] == 1104687753
    assert amounts(rows)[("624", "other", "CP")] == 88953645
    assert labels["mission_label"].tolist() == [
        "Contrôle et exploitation aériens",
        "Publications officielles et information administrative",
    ]


def test_the_2015_file_gives_the_rows_and_the_nomenclature_file_gives_the_labels() -> None:
    rows_and_labels = load(MANIFEST["plf-2015-bill"], PATHS_2015)
    (rows, file_labels), (nomenclature_rows, labels) = rows_and_labels
    assert set(zip(rows["year"], rows["stage"], rows["budget_part"], strict=True)) == {
        (2015, "bill", "BA")
    }
    assert amounts(rows)[("613", "T2", "AE")] == 1144890832
    assert amounts(rows)[("624", "other", "CP")] == 50639658
    assert file_labels.empty
    assert nomenclature_rows.empty
    assert labels[["programme_code", "programme_label", "mission_label"]].values.tolist() == [
        ["612", "Navigation aérienne", "Contrôle et exploitation aériens"],
        ["613", "Soutien aux prestations de l'aviation civile", "Contrôle et exploitation aériens"],
        ["623", "Édition et diffusion", "Publications officielles et information administrative"],
        [
            "624",
            "Pilotage et ressources humaines",
            "Publications officielles et information administrative",
        ],
    ]


def test_each_non_empty_amount_cell_is_counted_once_for_the_totals_check() -> None:
    cells = count_cells(MANIFEST["plf-2015-bill"], PATHS_2015)
    assert cells.value_counts().to_dict() == {("BA", "AE"): 10, ("BA", "CP"): 10}
    records = count_cells(MANIFEST["plf-2013-bill-ba"], {"records.json": RECORDS})
    assert records.value_counts().to_dict() == {("BA", "AE"): 4, ("BA", "CP"): 4}


@pytest.mark.parametrize(
    ("source_id", "original", "old", "new", "message"),
    [
        pytest.param(
            "plf-2013-bill-ba",
            RECORDS,
            '"programme"',
            '"program"',
            r"programme",
            id="records-field",
        ),
        pytest.param(
            "plf-2013-bill-ba",
            RECORDS,
            '"programme":"624"',
            '"programme":"62"',
            r"record 2: programme '62'",
            id="records-programme",
        ),
        pytest.param(
            "plf-2013-bill-ba",
            RECORDS,
            '"programme":"624"',
            '"programme":null',
            r"record 2: programme None",
            id="records-programme-null",
        ),
        pytest.param(
            "plf-2013-bill-ba",
            RECORDS,
            '"total_cp":88953645',
            '"total_cp":88953646',
            r"total differs from the sum of its columns in 1 records, first records \[2\]",
            id="records-total",
        ),
        pytest.param(
            "plf-2013-bill-ba",
            RECORDS,
            '"ae_titre_2":0',
            '"ae_titre_2":"x"',
            r"ae_titre_2",
            id="records-amount",
        ),
        pytest.param(
            "plf-2015-bill", FILE, "AE Titre 2", "AE Titre 3", r"no column", id="file-column"
        ),
        pytest.param("plf-2015-bill", FILE, ";613;", ";61;", r"'61'", id="file-programme"),
        pytest.param(
            "plf-2015-bill",
            FILE,
            "564 856 959;0;547",
            "564 856 960;0;547",
            r"plf-2015-bill: total differs from the sum of its columns in 1 lines, "
            r"first lines \[5\]",
            id="file-total",
        ),
        pytest.param(
            "plf-2015-bill",
            FILE,
            "564 856 959;564",
            "564 856 959 EUR;564",
            r"line 5, column 'ae autres titres': Not an amount",
            id="file-amount",
        ),
        pytest.param(
            "plf-2015-bill",
            NOMENCLATURE,
            "Code Programme",
            "Programme code",
            r"no column",
            id="nomenclature-column",
        ),
        pytest.param(
            "plf-2015-bill", NOMENCLATURE, ";613;", ";61;", r"'61'", id="nomenclature-programme"
        ),
        pytest.param(
            "plf-2015-bill",
            NOMENCLATURE,
            "Budgets annexes",
            "Budgets inconnus",
            r"plf-2015-bill: line 3: Unknown budget part: 'Budgets inconnus'",
            id="nomenclature-budget-part",
        ),
    ],
)
def test_a_wrong_annex_file_stops_the_load_and_names_the_file(
    tmp_path: Path, source_id: str, original: Path, old: str, new: str, message: str
) -> None:
    name = "records.json" if original == RECORDS else original.name
    path = tmp_path / name
    path.write_bytes(original.read_bytes().replace(old.encode(), new.encode()))
    with pytest.raises(ValueError, match=rf"^{re.escape(name)}: .*{message}"):
        load(MANIFEST[source_id], {name: path})


@pytest.mark.parametrize(
    ("source_id", "file", "expected", "cells"),
    [
        pytest.param(
            "plf-2016-bill",
            FILE_2016,
            {
                ("613", "T2", "AE"): 0,
                ("613", "other", "AE"): 1696376987,
                ("624", "T2", "CP"): 631890,
            },
            10,
            id="2016-trailing-separator-and-zero-title-2",
        ),
        pytest.param(
            "plf-2017-bill",
            FILE_2017,
            {("613", "T2", "CP"): 0, ("623", "other", "CP"): 54539000},
            10,
            id="2017-lower-case-column-names",
        ),
        pytest.param(
            "plf-2018-bill",
            FILE_2018,
            {("613", "T2", "AE"): 1199115721, ("624", "T2", "CP"): 69694856},
            7,
            id="2018-empty-title-2-cells",
        ),
    ],
)
def test_the_annex_file_of_2016_to_2018_gives_the_bill_rows_of_its_year(
    source_id: str, file: Path, expected: dict[tuple[str, str, str], float], cells: int
) -> None:
    paths = {file.name: file}
    ((rows, labels),) = load(MANIFEST[source_id], paths)
    year = int(source_id.split("-")[1])
    assert set(zip(rows["year"], rows["stage"], rows["budget_part"], strict=True)) == {
        (year, "bill", "BA")
    }
    found = amounts(rows)
    assert {key: found[key] for key in expected} == expected
    assert labels.empty
    assert len(count_cells(MANIFEST[source_id], paths)) == 2 * cells


def test_the_title_2_file_of_2019_gives_only_the_rows_of_the_annex_budgets() -> None:
    ((rows, labels),) = load(MANIFEST["plf-2019-bill"], PATHS_2019)
    assert set(zip(rows["year"], rows["stage"], rows["budget_part"], strict=True)) == {
        (2019, "bill", "BA")
    }
    found = amounts(rows)
    assert found[("613", "T2", "AE")] == found[("613", "T2", "CP")] == 1212396147
    assert found[("613", "other", "AE")] == found[("613", "other", "CP")] == 293748340
    assert found[("624", "other", "CP")] == 47559000
    assert {code for code, title, _ in found if title == "T2"} == {"613", "624"}
    assert labels.empty
    assert count_cells(MANIFEST["plf-2019-bill"], PATHS_2019).value_counts().to_dict() == {
        ("BA", "AE"): 7,
        ("BA", "CP"): 7,
    }


@pytest.mark.parametrize(
    ("source_id", "file", "old", "new", "message"),
    [
        pytest.param(
            "plf-2019-bill",
            FILE_2019,
            "CP HORS T2 PLF2019",
            "CP HORS PLF2019",
            r"no column",
            id="2019-column",
        ),
        pytest.param(
            "plf-2019-bill",
            FILE_2019,
            ";613;",
            ";61;",
            r"line 6: programme '61' is not a three-digit code",
            id="2019-programme",
        ),
        pytest.param(
            "plf-2019-bill",
            FILE_2019,
            ";613;",
            ";;",
            r"line 6: programme nan \(null or missing\) is not a three-digit code",
            id="2019-programme-empty",
        ),
        pytest.param(
            "plf-2019-bill",
            FILE_2019,
            "293 748 340;293 748 340",
            "293 748 EUR;293 748 340",
            r"line \d+, column 'AE HORS T2 PLF 2019': Not an amount",
            id="2019-amount",
        ),
        pytest.param(
            "plf-2019-bill",
            FILE_2019,
            "1 212 396 147;293 748 340;293 748 340",
            "1 212 396 147,001;293 748 339,999;293 748 339,999",
            r"line 6, column 'T2 AE=CP PLF 2019': .* more than 2 decimals",
            id="2019-three-decimals",
        ),
        pytest.param(
            "plf-2019-bill",
            FILE_2019,
            "1 506 144 487",
            "1 506 144 488",
            r"total differs from the sum of its columns in 1 lines, first lines \[6\]",
            id="2019-total",
        ),
        pytest.param(
            "plf-2019-bill",
            FILE_2019,
            "Budgets annexes",
            "Budget général",
            r"no row of the annex budgets",
            id="2019-no-annex-row",
        ),
        pytest.param(
            "plf-2019-bill",
            FILE_2019,
            ";Budgets annexes;MIN12",
            ";Foo;MIN12",
            r"plf-2019-bill: line 4: Unknown budget part: 'Foo'",
            id="2019-unknown-part",
        ),
        pytest.param(
            "plf-2019-bill",
            FILE_2019,
            "PLF 2019;Budgets",
            "PLF 2018;Budgets",
            r"year '2018', expected 2019",
            id="2019-year",
        ),
    ],
)
def test_a_wrong_annex_file_of_2016_to_2019_stops_the_load_and_names_the_file(
    tmp_path: Path, source_id: str, file: Path, old: str, new: str, message: str
) -> None:
    path = tmp_path / file.name
    path.write_bytes(file.read_bytes().replace(old.encode("cp1252"), new.encode("cp1252")))
    with pytest.raises(ValueError, match=rf"^{re.escape(file.name)}: .*{message}"):
        load(MANIFEST[source_id], {file.name: path})
