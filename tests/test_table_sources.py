from collections.abc import Mapping
from pathlib import Path

import pandas as pd
import pandera.pandas as pa
import pytest

from core.fetch.lockfile import LockedFile, Lockfile
from core.markdown import escape
from core.publish.card import build_card
from core.publish.dataset_text import DatasetText
from core.sources.manifest import Source, load_manifest
from core.tables.build import Builder, TableRef, build_tables, table_sources
from core.tables.coverage import CoverageError, CoverageTable, source_ids_of
from core.tables.writer import read_metadata
from tests.test_coverage_page import builder as page_builder
from tests.test_coverage_page import render, section, source

CC_BY = "ameco-net-lending"
RAW = "execution-2010-bg-ae"
SCHEMA = pa.DataFrameSchema(
    {
        "year": pa.Column("int16", description="Year."),
        "source_id": pa.Column("string", description="Source id."),
    },
    strict=True,
    name="fake",
)


def frame(*source_ids: str) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "year": pd.array(range(2000, 2000 + len(source_ids)), dtype="int16"),
            "source_id": pd.array(source_ids, dtype="string"),
        }
    )


def never_run(files: Mapping[str, list[Path]], sources: Mapping[str, Source]) -> pd.DataFrame:
    raise AssertionError("not run")


def maker(
    table: str,
    dataset: str,
    source_ids: tuple[str, ...],
    rows: tuple[str, ...],
    changes: Mapping[str, str],
    reads: tuple[TableRef, ...] = (),
) -> Builder:
    def build(*arguments: object) -> pd.DataFrame:
        return frame(*rows)

    return Builder(
        table,
        dataset,
        source_ids,
        build,
        schema=SCHEMA,
        key=("year",),
        changes=changes,
        reads=reads,
    )


BASE_A = TableRef("core", "base_a")
BASE_B = TableRef("core", "base_b")


def two_bases_and_a_reader() -> list[Builder]:
    """Two tables with a different note for one CC BY source, and a reader with a raw source."""
    return [
        maker(
            "mart",
            "finance",
            (RAW,),
            (CC_BY, RAW),
            {CC_BY: "Own note.", RAW: "Raw note."},
            (BASE_A, BASE_B),
        ),
        maker("base_a", "core", (CC_BY,), (CC_BY,), {CC_BY: "Note of a."}),
        maker("base_b", "core", (CC_BY,), (CC_BY,), {CC_BY: "Note of b."}),
    ]


def lock_with_files(tmp_path: Path, *source_ids: str) -> Lockfile:
    entries = {}
    for source_id in source_ids:
        folder = tmp_path / "raw" / source_id
        folder.mkdir(parents=True)
        (folder / "f.txt").write_text("x")
        entries[source_id] = {"f": LockedFile("f.txt", 1, "a" * 64, "2026-12-01")}
    return Lockfile(entries)


def test_a_reader_lists_the_sources_of_its_tables_and_keeps_each_note_of_a_shared_source(
    tmp_path: Path,
) -> None:
    builders = two_bases_and_a_reader()
    manifest = load_manifest()

    build_tables(
        builders,
        lock_with_files(tmp_path, RAW, CC_BY),
        tmp_path / "raw",
        tmp_path / "build",
        manifest,
    )

    metadata = read_metadata(tmp_path / "build" / "finance" / "mart.parquet")
    assert metadata.source_ids == tuple(sorted((CC_BY, RAW)))
    assert metadata.changes == {
        CC_BY: (
            "Own note. From the table core/base_a: Note of a. "
            "From the table core/base_b: Note of b."
        ),
        RAW: "Raw note.",
    }
    card = build_card(
        "sam-bot/public-money-finance",
        [metadata],
        manifest,
        DatasetText("Finance.", display_name="Finance", default_table="mart"),
    )
    assert "Note of b." in card


def test_the_reader_gets_no_raw_file_for_a_source_that_comes_only_from_a_table_it_reads(
    tmp_path: Path,
) -> None:
    files: list[Mapping[str, list[Path]]] = []

    def build(given: Mapping[str, list[Path]], *rest: object) -> pd.DataFrame:
        files.append(given)
        return frame(CC_BY, RAW)

    mart = Builder("mart", "finance", (RAW,), build, schema=SCHEMA, key=("year",), reads=(BASE_A,))
    base = maker("base_a", "core", (CC_BY,), (CC_BY,), {CC_BY: "Note of a."})

    build_tables(
        [mart, base],
        lock_with_files(tmp_path, RAW, CC_BY),
        tmp_path / "raw",
        tmp_path / "build",
        load_manifest(),
    )

    assert list(files[0]) == [RAW]


def test_the_page_lists_the_same_sources_and_notes_as_the_metadata_of_the_reader(
    tmp_path: Path,
) -> None:
    builders = two_bases_and_a_reader()
    manifest = load_manifest()
    build_tables(
        builders,
        lock_with_files(tmp_path, RAW, CC_BY),
        tmp_path / "raw",
        tmp_path / "build",
        manifest,
    )
    metadata = read_metadata(tmp_path / "build" / "finance" / "mart.parquet")

    page = render(
        builders=[page_builder("lines", "a", "b"), page_builder("staff", "a"), *builders],
        manifest={**manifest, "a": source("a"), "b": source("b")},
    )

    mart = section(page, "mart", "finance")
    assert [
        line.split("(coverage-source-finance-mart-")[1].rstrip(")=")
        for line in mart.splitlines()
        if line.startswith("(coverage-source-finance-mart-")
    ] == list(metadata.source_ids)
    for note in metadata.changes.values():
        assert f"**Change note** of the code: {escape(note)}" in mart


def test_the_coverage_counts_take_the_sources_of_the_tables_a_reader_reads() -> None:
    ids = source_ids_of(two_bases_and_a_reader(), [CoverageTable("mart", "finance", ("voted",))])

    assert ids == {"mart": (RAW, CC_BY)}


def test_a_note_that_repeats_another_note_of_the_source_is_kept_once_with_the_first_origin() -> (
    None
):
    builders = [
        maker("mart", "finance", (), (), {}, (BASE_A, BASE_B)),
        maker("base_a", "core", (CC_BY,), (), {CC_BY: "Same."}),
        maker("base_b", "core", (CC_BY,), (), {CC_BY: "Same.\n"}),
    ]

    assert table_sources(builders[0], builders).changes == {
        CC_BY: "From the table core/base_a: Same."
    }


def test_a_note_of_a_table_of_another_dataset_with_the_same_name_gets_its_label() -> None:
    builders = [
        maker("base_a", "finance", (), (), {CC_BY: "Own note."}, (BASE_A,)),
        maker("base_a", "core", (CC_BY,), (), {CC_BY: "Note of a."}),
    ]

    assert table_sources(builders[0], builders).changes == {
        CC_BY: "Own note. From the table core/base_a: Note of a."
    }


def test_the_sources_of_a_table_read_by_a_table_that_is_read_come_through_both() -> None:
    builders = [
        maker("mart", "finance", (), (), {}, (BASE_A,)),
        maker("base_a", "core", (RAW,), (), {}, (BASE_B,)),
        maker("base_b", "core", (CC_BY,), (), {CC_BY: "Deep note."}),
    ]

    assert table_sources(builders[0], builders) == (
        (RAW, CC_BY),
        {CC_BY: "From the table core/base_b: Deep note."},
    )


def test_the_page_stops_with_the_tables_named_when_tables_read_each_other() -> None:
    first = maker("first", "core", (), (), {}, (TableRef("core", "second"),))
    second = maker("second", "core", (), (), {}, (TableRef("core", "first"),))

    with pytest.raises(CoverageError, match="core/first -> core/second -> core/first"):
        render(
            builders=[page_builder("lines", "a", "b"), page_builder("staff", "a"), first, second]
        )
