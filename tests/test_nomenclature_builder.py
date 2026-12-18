import json
from pathlib import Path

import pytest

from core.cli import main
from core.fetch.lockfile import Lockfile
from core.sources.manifest import load_manifest
from core.tables import nomenclature_builder, writer
from core.tables.build import check_builders, load_builders, select_builders
from core.tables.nomenclature_builder import BILLS, MISSION_LISTS, build_from_files
from core.tables.rap_synthese import YEARS
from core.tables.state_budget import SOURCE_IDS
from tests.test_nomenclature import budget, file_labels, labels, missions, programmes

RAW = Path("data/raw")
LOCK = Path("sources.lock.json")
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
            "programme_labels": file_labels(),
        },
    )
    files: dict[str, list[Path]] = dict.fromkeys(SOURCE_IDS, [])
    records = {
        "plf-2024-bill": [{"programme": 101.0, "mission": "Mission A", "code_mission": "AA"}],
        "plf-2025-bill": [{"programme": 102.0, "mission": "Mission B", "code_mission": "BB"}],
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


def raw_files(source_ids: tuple[str, ...]) -> dict[str, list[Path]] | None:
    if not LOCK.exists():
        return None
    entries = Lockfile.load(LOCK).entries
    files = {i: [RAW / i / entry.path for entry in entries[i].values()] for i in source_ids}
    return files if all(p.is_file() for paths in files.values() for p in paths) else None


def test_build_then_the_page_with_the_default_folders_gives_the_page(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source_ids = (*SOURCE_IDS, *BILLS, *MISSION_LISTS)
    downloaded = tuple(i for i in source_ids if i not in YEARS)
    if raw_files(downloaded) is None:
        pytest.skip("raw files not downloaded")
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
