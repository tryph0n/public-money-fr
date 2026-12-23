import dataclasses
from collections.abc import Mapping
from pathlib import Path

import pandas as pd
import pandera.pandas as pa
import pytest

from core.cli import main
from core.fetch.lockfile import Lockfile
from core.sources.manifest import Source
from core.tables.build import Builder, BuildError, TableRef, build_tables, check_builders

SCHEMA = pa.DataFrameSchema(
    {"year": pa.Column("int16", description="Year."), "total": pa.Column("float64")},
    strict=True,
    name="fake",
)
KEY = ("year",)
BASE = TableRef("core", "base")


def frame(total: float) -> pd.DataFrame:
    return pd.DataFrame({"year": pd.array([2024], dtype="int16"), "total": [total]})


def base_builder(table: str = "base", reads: tuple[TableRef, ...] = ()) -> Builder:
    def build(
        files: Mapping[str, list[Path]],
        sources: Mapping[str, Source],
        tables: Mapping[TableRef, pd.DataFrame] | None = None,
        /,
    ) -> pd.DataFrame:
        return frame(10.0)

    return Builder(table, "core", (), build, schema=SCHEMA, key=KEY, reads=reads)


def reader_builder(
    seen: list[Mapping[TableRef, pd.DataFrame]], reads: tuple[TableRef, ...] = (BASE,)
) -> Builder:
    def build(
        files: Mapping[str, list[Path]],
        sources: Mapping[str, Source],
        tables: Mapping[TableRef, pd.DataFrame],
        /,
    ) -> pd.DataFrame:
        seen.append(tables)
        result = frame(float(tables[BASE]["total"].iloc[0]) * 2)
        tables[BASE].loc[0, "total"] = 999.0
        return result

    return Builder("mart", "finance", (), build, schema=SCHEMA, key=KEY, reads=reads)


def run(
    builders: list[Builder], tmp_path: Path, registered: list[Builder] | None = None
) -> list[Path]:
    return build_tables(builders, Lockfile(), tmp_path / "raw", tmp_path, {}, registered=registered)


def test_a_table_that_is_read_is_built_first_and_the_reader_gets_its_frame(tmp_path: Path) -> None:
    seen: list[Mapping[TableRef, pd.DataFrame]] = []
    reader = reader_builder(seen)

    written = run([reader, base_builder()], tmp_path)

    assert [path.name for path in written] == ["base.parquet", "mart.parquet"]
    assert list(seen[0]) == [BASE]
    assert seen[0][BASE]["year"].tolist() == [2024]
    pd.testing.assert_frame_equal(
        pd.read_parquet(tmp_path / "finance" / "mart.parquet"),
        frame(20.0),
        check_dtype=False,
    )


def test_a_reader_cannot_change_the_table_that_the_next_reader_gets(tmp_path: Path) -> None:
    seen: list[Mapping[TableRef, pd.DataFrame]] = []
    first = reader_builder(seen)
    second = Builder("mart_two", "finance", (), first.build, schema=SCHEMA, key=KEY, reads=(BASE,))

    run([first, second, base_builder()], tmp_path)

    assert pd.read_parquet(tmp_path / "finance" / "mart_two.parquet")["total"].tolist() == [20.0]
    assert pd.read_parquet(tmp_path / "core" / "base.parquet")["total"].tolist() == [10.0]


def test_build_of_a_reader_alone_builds_the_tables_it_reads_too(tmp_path: Path) -> None:
    reader, base = reader_builder([]), base_builder()
    build = tmp_path / "build"
    options = [
        "--build-dir",
        str(build),
        "--raw-dir",
        str(tmp_path / "raw"),
        "--lock",
        str(tmp_path / "lock.json"),
    ]

    assert main(["build", "finance", *options], [reader, base]) == 0

    assert sorted(p.relative_to(build).as_posix() for p in build.rglob("*.parquet")) == [
        "core/base.parquet",
        "finance/mart.parquet",
    ]


def test_a_builder_that_reads_tables_and_writes_lists_is_refused(tmp_path: Path) -> None:
    both = dataclasses.replace(reader_builder([]), lists_folder="lists")

    with pytest.raises(BuildError, match="table 'mart'.*folder of lists"):
        check_builders([both, base_builder()])


def test_a_table_that_no_builder_makes_stops_the_build_and_names_both_tables(
    tmp_path: Path,
) -> None:
    reader = reader_builder([], reads=(TableRef("core", "ghost"),))

    with pytest.raises(BuildError, match=r"table 'mart' reads table 'ghost' of core"):
        run([reader], tmp_path)
    with pytest.raises(BuildError, match="ghost"):
        check_builders([reader])
    assert list(tmp_path.rglob("*.parquet*")) == []


def test_tables_that_read_each_other_stop_the_build_and_are_named(tmp_path: Path) -> None:
    first = base_builder("first", reads=(TableRef("core", "second"),))
    second = base_builder("second", reads=(TableRef("core", "third"),))
    third = base_builder("third", reads=(TableRef("core", "first"),))

    with pytest.raises(BuildError, match="core/first -> core/second -> core/third -> core/first"):
        run([first, second, third], tmp_path)
    assert list(tmp_path.rglob("*.parquet*")) == []
