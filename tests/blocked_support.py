"""Builders, lockfiles and a run of the pin check for the tests of the blocked datasets."""

from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path

import pandas as pd
import pytest

from core.fetch import pins
from core.fetch.fetcher import DEFAULT_LOCK_PATH
from core.fetch.lockfile import LockedFile, Lockfile
from core.publish import publisher
from core.publish.dataset_text import DATASET_TEXTS, DatasetText
from core.publish.versions import VERSIONS_DIR, Entry
from core.sources.manifest import Source
from core.tables.build import Builder, TableRef
from tests.test_project_tables import KEY, mart_frame, mart_schema

X = "ameco-net-lending"
Y = "execution-2010-bg-ae"
#: A source of the manifest that no builder of `BUILDERS` reads.
NO_BUILDER = "execution-2010-bg-cp"
LOCK = Lockfile.load(DEFAULT_LOCK_PATH)


def mart_builder(table: str, dataset: str, source_id: str) -> Builder:
    def build(files: Mapping[str, list[Path]], sources: Mapping[str, Source]) -> pd.DataFrame:
        assert files[source_id]
        return mart_frame().assign(source_id=source_id)

    return Builder(
        table,
        dataset,
        (source_id,),
        build,
        schema=mart_schema(),
        key=KEY,
        changes={source_id: "kept the rows"},
    )


def reader(table: str, dataset: str, reads: tuple[TableRef, ...]) -> Builder:
    def build(
        files: Mapping[str, list[Path]],
        sources: Mapping[str, Source],
        tables: Mapping[TableRef, pd.DataFrame],
        /,
    ) -> pd.DataFrame:
        return mart_frame().assign(source_id=X)

    return Builder(
        table,
        dataset,
        (),
        build,
        schema=mart_schema(),
        key=KEY,
        reads=reads,
        changes={X: "kept the rows"},
    )


BUILDERS = [mart_builder("mart_x", "finance", X), mart_builder("mart_y", "security", Y)]


def changed_lock(source_id: str) -> Lockfile:
    """The committed lockfile with the checksum of the first file of a source changed."""
    entries = {key: dict(files) for key, files in LOCK.entries.items()}
    key, old = next(iter(entries[source_id].items()))
    entries[source_id][key] = LockedFile(old.path, old.size, "f" * 64, old.retrieved_on)
    return Lockfile(entries)


def run_pins(
    tmp_path: Path,
    current: Lockfile,
    committed: Lockfile = LOCK,
    builders: list[Builder] | None = None,
    unavailable: Path | None = None,
) -> tuple[int, Path]:
    (tmp_path / "old.json").write_text(committed.dumps(), encoding="utf-8")
    (tmp_path / "new.json").write_text(current.dumps(), encoding="utf-8")
    report = tmp_path / "report.json"
    listing = [] if unavailable is None else ["--unavailable", str(unavailable)]
    code = pins.main(
        [str(tmp_path / "old.json"), str(tmp_path / "new.json"), "--report", str(report), *listing],
        BUILDERS if builders is None else builders,
    )
    return code, report


def made_up_versions(text: DatasetText, dataset: str, folder: Path = VERSIONS_DIR) -> DatasetText:
    """Stand for `with_versions` of a dataset that has no file of versions."""
    return replace(text, versions=(Entry("0.9.0", ("First version.",), {}),))


def give_texts(monkeypatch: pytest.MonkeyPatch, default_tables: Mapping[str, str]) -> None:
    """Give each dataset a text whose default table is the one that the mapping names."""
    for dataset, table in default_tables.items():
        text = DatasetText("A summary of the tables.", display_name=dataset, default_table=table)
        monkeypatch.setitem(DATASET_TEXTS, dataset, text)
    monkeypatch.setattr(publisher, "with_versions", made_up_versions)
