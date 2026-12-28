import json
from pathlib import Path

import pytest

from core.cli import main
from core.sources.manifest import load_manifest
from core.tables import nomenclature_builder, writer
from core.tables.build import (
    check_builders,
    load_builders,
    select_builders,
)
from core.tables.nomenclature import read_reviewed_files
from core.tables.nomenclature_builder import build_from_files
from core.tables.state_budget import SOURCE_IDS
from tests.raw import LOCK, RAW, downloaded, require_pinned
from tests.test_nomenclature import budget, labels, law_labels, missions, programmes

PAGE = Path("docs/nomenclature_changes.md")


def test_the_dataset_core_gives_the_state_budget_lines_and_the_nomenclature() -> None:
    builders = load_builders()
    check_builders(builders)
    tables = {builder.table for builder in select_builders(builders, ["core"])}
    assert {"state_budget_lines", "nomenclature"} <= tables
    manifest = load_manifest()
    (nomenclature,) = (b for b in builders if b.table == "nomenclature")
    assert set(nomenclature.source_ids) <= set(manifest)


def test_the_build_fills_the_mission_code_from_a_bill_and_from_a_list(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rows = budget((2011, "BG", "101", "executed", "x"), (2024, "BG", "101", "executed", "x"))
    stub = labels(
        (2011, "BG", "101", "P", None, "Mission A", "x"),
        (2024, "BG", "101", "P", None, None, "x"),
        (2024, "BG", "101", "P", "AA", "Mission A", "plf-2024-bill"),
    )
    monkeypatch.setattr(
        nomenclature_builder, "assemble_with_labels", lambda files, manifest: (rows, stub)
    )
    monkeypatch.setattr(
        nomenclature_builder,
        "read_reviewed_files",
        lambda: {
            "mission_families": missions(("Mission A", "Family A")),
            "programme_families": programmes(),
        },
    )
    monkeypatch.setattr(nomenclature_builder, "law_labels", lambda files, manifest: law_labels())
    files: dict[str, list[Path]] = dict.fromkeys(SOURCE_IDS, [])
    records = {
        "nomenclature-2011": [
            {
                "annee": "2011",
                "code_de_programme": "101",
                "mission": "Mission A",
                "code_de_mission": "AA",
            }
        ],
        "nomenclature-2012": [
            {
                "annee": "2012",
                "code_de_programme": "102",
                "mission": "Mission B",
                "code_de_mission": "BB",
            }
        ],
    }
    for source_id, content in records.items():
        path = tmp_path / source_id / "records.json"
        path.parent.mkdir()
        path.write_text(json.dumps(content), encoding="utf-8")
        files[source_id] = [path]
    result = build_from_files(files, load_manifest())
    assert result.table[["year", "mission_code", "mission_label"]].astype(str).values.tolist() == [
        ["2011", "AA", "Mission A"],
        ["2024", "AA", "Mission A"],
    ]
    assert set(result.dataset_codes["source_id"]) == {"nomenclature-2011", "plf-2024-bill"}


def test_build_then_the_page_with_the_default_folders_gives_the_page(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    registered = load_builders()
    (builder,) = (b for b in registered if b.table == "nomenclature")
    require_pinned(*downloaded(builder.source_ids))
    raw, lock, committed = RAW.resolve(), LOCK.resolve(), PAGE.resolve()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(writer, "current_commit", lambda: "0" * 40)
    assert main(["build", "nomenclature", "--raw-dir", str(raw), "--lock", str(lock)]) == 0
    assert main(["nomenclature-page", "--output", str(tmp_path / "page.md")]) == 0
    page = (tmp_path / "page.md").read_text(encoding="utf-8")
    assert page == committed.read_text(encoding="utf-8"), (
        "the committed page of programme and mission changes is stale; write it again with "
        "`uv run python -m core build nomenclature`, then "
        "`uv run python -m core nomenclature-page`, and commit docs/nomenclature_changes.md"
    )


@pytest.mark.parametrize("source_id", sorted(nomenclature_builder.MISSION_LISTS))
def test_the_change_note_of_a_mission_list_says_it_takes_only_the_mission_code(
    source_id: str,
) -> None:
    (builder,) = nomenclature_builder.builders()
    note = builder.changes[source_id]
    assert "takes from this source" in note
    assert "only the mission code. A code is taken only where" in note
    assert "bill also gives" not in note


def test_the_change_note_names_the_settlement_law_of_each_reviewed_family() -> None:
    families = read_reviewed_files()["programme_families"]
    of_year = families["year"].value_counts()
    links = families["source"].str.extract(r"(https://\S+)$")[0].unique()
    (builder,) = nomenclature_builder.builders()
    notes = [builder.changes[source_id] for source_id in SOURCE_IDS]
    assert all(link in note for link in links for note in notes)
    assert all(f"({of_year[2010]} of 2010 and {of_year[2011]} of 2011)" in note for note in notes)
