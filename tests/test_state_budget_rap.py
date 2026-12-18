import dataclasses
import shutil
from decimal import Decimal
from pathlib import Path

import pytest

from core.fetch.lockfile import Lockfile
from core.sources.manifest import load_manifest
from core.tables.build import BuildError, build_tables, load_builders
from core.tables.state_budget import assemble_with_labels, builders

SOURCE = "rap-synthese-2021"
ROWS_DIR = Path("core/sources/rows")


def test_committed_rows_of_both_files_load_through_the_builder_with_the_published_totals():
    manifest = load_manifest()
    ids = ("rap-synthese-2021", "rap-synthese-2022")
    files = {
        i: [ROWS_DIR / i / f"{name}.jsonl" for name in ("state_budget_lines", "label_frame")]
        for i in ids
    }

    rows, labels = assemble_with_labels(files, manifest)

    assert set(zip(labels["year"], labels["programme_code"], strict=True)) == set(
        zip(rows["year"], rows["programme_code"], strict=True)
    )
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


def test_every_source_of_the_state_budget_lines_is_a_source_of_the_nomenclature():
    [state_budget] = builders()
    [nomenclature] = [b for b in load_builders() if b.table == "nomenclature"]

    assert set(state_budget.source_ids) <= set(nomenclature.source_ids)


@pytest.mark.parametrize("builder_name", ["state_budget_lines", "nomenclature"])
def test_a_missing_label_file_stops_the_build_and_names_the_file_and_extract(
    tmp_path: Path, builder_name: str
) -> None:
    rows_dir = tmp_path / "rows"
    for source_id in ("rap-synthese-2021", "rap-synthese-2022"):
        (rows_dir / source_id).mkdir(parents=True)
        shutil.copy(
            ROWS_DIR / source_id / "state_budget_lines.jsonl",
            rows_dir / source_id / "state_budget_lines.jsonl",
        )
    registered = load_builders()
    rap_only = ("rap-synthese-2021", "rap-synthese-2022")
    chosen = [
        dataclasses.replace(b, source_ids=rap_only) for b in registered if b.table == builder_name
    ]

    with pytest.raises(BuildError, match=r"label_frame\.jsonl.*run extract state_budget_lines"):
        build_tables(
            chosen, Lockfile(), tmp_path / "raw", tmp_path / "build",
            load_manifest(), rows_dir, registered,
        )  # fmt: skip
