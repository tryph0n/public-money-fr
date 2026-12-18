from decimal import Decimal
from pathlib import Path

from core.sources.manifest import load_manifest
from core.tables.state_budget import LABEL_SOURCE_IDS, SOURCE_IDS, assemble_with_labels, builders

SOURCE = "rap-synthese-2021"
ROWS_DIR = Path("core/sources/rows")


def test_committed_rows_of_both_files_load_through_the_builder_with_the_published_totals():
    manifest = load_manifest()
    ids = ("rap-synthese-2021", "rap-synthese-2022")
    files = {i: [ROWS_DIR / i / "state_budget_lines.jsonl"] for i in ids}

    rows, labels = assemble_with_labels(files, manifest)

    assert labels.empty
    assert rows.groupby("year").size().to_dict() == {2021: 449, 2022: 454}
    totals = rows.groupby(["year", "budget_part", "credit_type"])["amount_eur"].sum()
    assert totals.to_dict() == {
        (2021, "BA", "AE"): Decimal("2366304298.61"),
        (2021, "BA", "CP"): Decimal("2352210436.50"),
        (2021, "BG", "AE"): Decimal("608373092930.05"),
        (2021, "BG", "CP"): Decimal("557118847151.06"),
        (2021, "CAS", "AE"): Decimal("67973115731.44"),
        (2021, "CAS", "CP"): Decimal("68256783125.65"),
        (2021, "CCF", "AE"): Decimal("124063090332.34"),
        (2021, "CCF", "CP"): Decimal("123941106734.28"),
        (2022, "BA", "AE"): Decimal("2557385129.05"),
        (2022, "BA", "CP"): Decimal("2544518114.88"),
        (2022, "BG", "AE"): Decimal("777990262909.87"),
        (2022, "BG", "CP"): Decimal("578433721098.91"),
        (2022, "CAS", "AE"): Decimal("77124184108.51"),
        (2022, "CAS", "CP"): Decimal("77137802810.77"),
        (2022, "CCF", "AE"): Decimal("129037024987.88"),
        (2022, "CCF", "CP"): Decimal("128743257424.21"),
    }


def test_change_notes_of_the_two_sources_say_where_each_limit_comes_from():
    [builder] = builders()
    notes = builder.changes

    for code in ("XC", "XJ", "612", "613", "614", "623", "624", "624-04"):
        assert code in notes["rap-synthese-2021"]
    assert "Source error (Direction du budget, file RAP_synthese_2021.xls)" in notes[SOURCE]
    assert "Project choice: the other titles of these rows are rebuilt" in notes[SOURCE]
    assert "Source error" not in notes["rap-synthese-2022"]
    for source_id, name in (
        (SOURCE, "RAP_synthese_2021.xls"),
        ("rap-synthese-2022", "RAP2022_synthese_chiffres.xls"),
    ):
        assert (
            f"Source limit (Direction du budget, budget.gouv.fr): the site does not serve {name}"
            in notes[source_id]
        )
        assert "Project choice: only the executed block" in notes[source_id]


def test_nomenclature_does_not_read_the_manual_sources():
    assert set(SOURCE_IDS) - set(LABEL_SOURCE_IDS) == {SOURCE, "rap-synthese-2022"}
