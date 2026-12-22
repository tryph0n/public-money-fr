import re
from pathlib import Path

import pandas as pd
import pytest

from core.sources.manifest import load_manifest
from core.tables.bill_annex import FILE_2015, NOMENCLATURE_FILE
from core.tables.bill_sources import count_cells, load

FIXTURES = Path(__file__).parent / "fixtures"
RECORDS = FIXTURES / "voted_2010_2014" / "ba_2012.json"
FILE = FIXTURES / "bill_annex" / FILE_2015
NOMENCLATURE = FIXTURES / "bill_annex" / NOMENCLATURE_FILE
MANIFEST = load_manifest()
PATHS_2015 = {FILE.name: FILE, NOMENCLATURE.name: NOMENCLATURE}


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
