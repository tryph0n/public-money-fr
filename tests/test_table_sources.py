import dataclasses
from collections.abc import Callable, Mapping
from pathlib import Path

import pandas as pd
import pandera.pandas as pa
import pytest

from core.fetch.lockfile import LockedFile, Lockfile
from core.markdown import escape
from core.publish.card import build_card
from core.publish.dataset_text import DatasetText
from core.sources.manifest import Source, load_manifest
from core.tables import nomenclature_builder
from core.tables.build import (
    Builder,
    BuildError,
    TableRef,
    build_tables,
    check_builders,
    table_sources,
)
from core.tables.coverage import CoverageError, CoverageTable, source_ids_of
from core.tables.writer import read_metadata
from tests.test_coverage_page import builder as page_builder
from tests.test_coverage_page import render, section, source

CC_BY = "ameco-net-lending"
RAW = "execution-2010-bg-ae"
OTHER = "execution-2010-bg-cp"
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


def mart_with_a_declaration() -> list[Builder]:
    """The mart declares `CC_BY` for `base_a` (which also lists `OTHER`), nothing for `base_b`."""
    mart = maker(
        "mart",
        "finance",
        (RAW,),
        (RAW,),
        {RAW: "Raw note."},
        (BASE_A, BASE_B),
    )
    return [
        dataclasses.replace(mart, uses_sources={BASE_A: (CC_BY,)}),
        maker(
            "base_a",
            "core",
            (CC_BY, OTHER),
            (CC_BY, OTHER),
            {CC_BY: "Note of a.", OTHER: "Dropped note."},
        ),
        maker("base_b", "core", (CC_BY, RAW), (CC_BY,), {CC_BY: "Note of b."}),
    ]


def test_a_declaration_for_one_table_keeps_its_ids_and_notes_and_all_of_the_other_table(
    tmp_path: Path,
) -> None:
    builders = mart_with_a_declaration()

    build_tables(
        builders,
        lock_with_files(tmp_path, RAW, CC_BY, OTHER),
        tmp_path / "raw",
        tmp_path / "build",
        load_manifest(),
    )

    metadata = read_metadata(tmp_path / "build" / "finance" / "mart.parquet")
    assert metadata.source_ids == tuple(sorted((CC_BY, RAW)))
    assert metadata.changes == {
        CC_BY: "From the table core/base_a: Note of a. From the table core/base_b: Note of b.",
        RAW: "Raw note.",
    }


def test_a_mart_that_reads_a_mart_with_a_declaration_gets_the_short_list() -> None:
    builders = [
        maker("top", "election", (), (), {}, (TableRef("finance", "mart"),)),
        *mart_with_a_declaration(),
    ]

    assert table_sources(builders[0], builders).source_ids == (RAW, CC_BY)


@pytest.mark.parametrize(
    ("changed", "message"),
    [
        (
            {"uses_sources": {TableRef("core", "base_z"): (CC_BY,)}},
            r"table 'mart': uses_sources names table 'base_z' of core, which the builder does "
            "not read",
        ),
        (
            {"uses_sources": {BASE_A: ("not-a-source",)}},
            r"table 'mart': uses_sources for table 'base_a' of core names not-a-source, "
            "not a source of that table",
        ),
    ],
    ids=["table not read", "id not a source of the table"],
)
def test_a_wrong_declaration_stops_the_builders_and_the_page_with_the_mart_the_table_and_the_id(
    changed: dict[str, object], message: str
) -> None:
    builders = mart_with_a_declaration()
    builders[0] = dataclasses.replace(builders[0], **changed)

    with pytest.raises(BuildError, match=message):
        check_builders(builders)
    with pytest.raises(CoverageError, match=message):
        render(builders=[page_builder("lines", "a", "b"), page_builder("staff", "a"), *builders])


@pytest.mark.parametrize("declared", [False, True], ids=["plain", "declared"])
def test_the_page_lists_the_same_sources_and_notes_as_the_metadata_of_the_reader(
    tmp_path: Path, declared: bool
) -> None:
    builders = mart_with_a_declaration() if declared else two_bases_and_a_reader()
    manifest = load_manifest()
    build_tables(
        builders,
        lock_with_files(tmp_path, RAW, CC_BY, OTHER),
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


VALUE_SCHEMA = pa.DataFrameSchema(
    {
        "year": pa.Column("int16", description="Year."),
        "value": pa.Column("float64", description="Value."),
        "source_id": pa.Column("string", description="Source id."),
    },
    strict=True,
    name="fake",
)
TOTAL_SCHEMA = pa.DataFrameSchema(
    {"year": pa.Column("int16", description="Year."), "total": pa.Column("float64")},
    strict=True,
    name="fake",
)
VALUES = TableRef("core", "values")
#: One row for each source, valued 1, 10 and 100.
VALUE_SOURCES = (CC_BY, RAW, OTHER)


def values_table(
    *, with_source_column: bool = True, rows: tuple[str, ...] = VALUE_SOURCES
) -> Builder:
    def build(*arguments: object) -> pd.DataFrame:
        table = pd.DataFrame(
            {
                "year": pd.array([2000] * len(rows), dtype="int16"),
                "value": [{CC_BY: 1.0, RAW: 10.0, OTHER: 100.0}[source_id] for source_id in rows],
                "source_id": pd.array(rows, dtype="string"),
            }
        )
        return table if with_source_column else table.drop(columns="source_id")

    schema = VALUE_SCHEMA if with_source_column else VALUE_SCHEMA.remove_columns(["source_id"])
    return Builder("values", "core", VALUE_SOURCES, build, schema=schema, key=("year", "value"))


def total_mart(total: Callable[[pd.DataFrame], float], uses: tuple[str, ...]) -> Builder:
    """A mart with no source column: its one number comes from `total` of the rows it reads.

    The function changes the frame it gets after it has the number, as a careless builder can.
    """

    def build(
        files: Mapping[str, list[Path]],
        sources: Mapping[str, Source],
        tables: Mapping[TableRef, pd.DataFrame],
    ) -> pd.DataFrame:
        number = total(tables[VALUES])
        tables[VALUES].loc[[0], "value"] = 999.0
        return pd.DataFrame({"year": pd.array([2000], dtype="int16"), "total": [number]})

    return Builder(
        "mart",
        "finance",
        (),
        build,
        schema=TOTAL_SCHEMA,
        key=("year",),
        reads=(VALUES,),
        uses_sources={VALUES: uses},
    )


def build_mart(tmp_path: Path, mart: Builder, base: Builder | None = None) -> None:
    build_tables(
        [mart, base or values_table()],
        lock_with_files(tmp_path, *VALUE_SOURCES),
        tmp_path / "raw",
        tmp_path / "build",
        load_manifest(),
    )


def only(*source_ids: str) -> Callable[[pd.DataFrame], float]:
    return lambda rows: float(rows.loc[rows["source_id"].isin(source_ids), "value"].sum())


def first_row(rows: pd.DataFrame) -> float:
    return float(rows["value"].iloc[0])


def one_of_two(rows: pd.DataFrame) -> float:
    return float(rows["source_id"].isin([RAW, OTHER]).any())


@pytest.mark.parametrize(
    ("used", "total"),
    [((CC_BY, RAW), 11.0), ((RAW, OTHER), 110.0)],
    ids=["last row left out", "first row left out"],
)
def test_a_mart_that_uses_only_the_declared_sources_builds_and_its_rows_equal_the_full_ones(
    tmp_path: Path, used: tuple[str, ...], total: float
) -> None:
    """The mart sets the row labelled 0: it needs fresh copies and a new index."""
    mart = total_mart(only(*used), used)

    build_mart(tmp_path, mart)

    path = tmp_path / "build" / "finance" / "mart.parquet"
    assert pd.read_parquet(path)["total"].tolist() == [total]
    assert read_metadata(path).source_ids == tuple(sorted(used))


def test_a_mart_that_keeps_the_row_labels_of_the_table_it_reads_builds(tmp_path: Path) -> None:
    def build(
        files: Mapping[str, list[Path]],
        sources: Mapping[str, Source],
        tables: Mapping[TableRef, pd.DataFrame],
    ) -> pd.DataFrame:
        rows = tables[VALUES]
        return rows.loc[rows["source_id"] == OTHER, ["year", "value"]].rename(
            columns={"value": "total"}
        )

    mart = dataclasses.replace(total_mart(only(OTHER), (OTHER,)), build=build)

    build_mart(tmp_path, mart)

    path = tmp_path / "build" / "finance" / "mart.parquet"
    assert read_metadata(path).source_ids == (OTHER,)


@pytest.mark.parametrize(
    ("total", "uses", "message"),
    [
        (only(CC_BY, RAW), (CC_BY,), f"table 'values' of core: declare {RAW} in uses_sources"),
        (
            one_of_two,
            (CC_BY,),
            f"table 'values' of core: declare {RAW}, {OTHER} in uses_sources.*none of which "
            "changes it alone",
        ),
        (
            first_row,
            (),
            f"table 'values' of core: declare {CC_BY} in uses_sources.*failed with IndexError",
        ),
    ],
    ids=["one source gives a number", "no source alone changes it", "builder fails without rows"],
)
def test_an_undeclared_source_that_gives_a_number_stops_the_build_and_leaves_no_file(
    tmp_path: Path, total: Callable[[pd.DataFrame], float], uses: tuple[str, ...], message: str
) -> None:
    with pytest.raises(BuildError, match=rf"table 'mart': {message}"):
        build_mart(tmp_path, total_mart(total, uses))

    assert list((tmp_path / "build" / "finance").glob("*")) == []


@pytest.mark.parametrize(
    ("base", "message"),
    [
        (
            values_table(rows=(CC_BY, RAW)),
            f"table 'values' of core lists {OTHER}, which no row names",
        ),
        (
            values_table(with_source_column=False),
            "table 'values' of core has no source column",
        ),
    ],
    ids=["a listed source that no row names", "no source column"],
)
def test_a_source_that_the_rows_cannot_show_or_a_table_with_no_source_column_stops_the_build(
    tmp_path: Path, base: Builder, message: str
) -> None:
    mart = total_mart(lambda rows: float(rows["value"].sum()), (CC_BY, RAW))

    with pytest.raises(BuildError, match=rf"table 'mart': {message}"):
        build_mart(tmp_path, mart, base)

    assert list((tmp_path / "build" / "finance").glob("*")) == []


def test_a_listed_source_that_no_row_names_passes_when_it_is_declared(tmp_path: Path) -> None:
    mart = total_mart(only(CC_BY, RAW), (CC_BY, RAW, OTHER))

    build_mart(tmp_path, mart, values_table(rows=(CC_BY, RAW)))

    assert (tmp_path / "build" / "finance" / "mart.parquet").is_file()


def test_a_listed_source_that_no_row_names_passes_when_the_table_names_every_source(
    tmp_path: Path,
) -> None:
    """The same table without `names_every_source` stops the build (test above)."""
    base = dataclasses.replace(values_table(rows=(CC_BY, RAW)), names_every_source=True)

    build_mart(tmp_path, total_mart(only(CC_BY, RAW), (CC_BY, RAW)), base)

    path = tmp_path / "build" / "finance" / "mart.parquet"
    assert read_metadata(path).source_ids == tuple(sorted((CC_BY, RAW)))


NOMENCLATURE = TableRef("core", "nomenclature")
ROW_FILE = "execution-2016"
LABEL_LAW = "finance-law-2016"
MISSION_FILE = "plr-2015-execution"
CODE_DATASET = "nomenclature-2012"
GAVE_NOTHING = "execution-2017"


def build_programme_mart(tmp_path: Path, column: str, uses: tuple[str, ...]) -> Path:
    """Build a mart that counts the values of one column of the real table `nomenclature`.

    The table keeps its schema and its `names_every_source`, and has one row, made from four of
    its five sources.
    """

    def programmes(*arguments: object) -> pd.DataFrame:
        row = {
            "programme_code": "612",
            "budget_part": "BA",
            "programme_label": "Navigation aérienne",
            "mission_code": "CA",
            "mission_label": "Contrôle et exploitation aériens",
            "mission_family": "Contrôle et exploitation aériens",
            "source_id": ROW_FILE,
            "programme_label_source_id": LABEL_LAW,
            "mission_label_source_id": MISSION_FILE,
            "mission_code_source_id": CODE_DATASET,
        }
        return pd.DataFrame([row], dtype="string").assign(year=pd.array([2016], dtype="int16"))

    def count(
        files: Mapping[str, list[Path]],
        sources: Mapping[str, Source],
        tables: Mapping[TableRef, pd.DataFrame],
    ) -> pd.DataFrame:
        number = float(tables[NOMENCLATURE][column].count())
        return pd.DataFrame({"year": pd.array([2016], dtype="int16"), "total": [number]})

    (declared,) = nomenclature_builder.builders()
    base = dataclasses.replace(
        declared,
        build=programmes,
        source_ids=(ROW_FILE, LABEL_LAW, MISSION_FILE, CODE_DATASET, GAVE_NOTHING),
        changes={},
    )
    mart = Builder(
        "mart",
        "finance",
        (),
        count,
        schema=TOTAL_SCHEMA,
        key=("year",),
        reads=(NOMENCLATURE,),
        uses_sources={NOMENCLATURE: uses},
    )
    build_tables(
        [mart, base],
        lock_with_files(tmp_path, *base.source_ids),
        tmp_path / "raw",
        tmp_path / "build",
        load_manifest(),
    )
    return tmp_path / "build" / "finance" / "mart.parquet"


@pytest.mark.parametrize(
    ("column", "uses", "missing"),
    [
        ("programme_label", (ROW_FILE,), LABEL_LAW),
        ("mission_label", (ROW_FILE,), MISSION_FILE),
        ("mission_family", (ROW_FILE,), MISSION_FILE),
        ("mission_code", (ROW_FILE,), CODE_DATASET),
        ("budget_part", (), ROW_FILE),
    ],
)
def test_an_undeclared_source_of_a_value_of_nomenclature_stops_the_build(
    tmp_path: Path, column: str, uses: tuple[str, ...], missing: str
) -> None:
    message = f"table 'mart': table 'nomenclature' of core: declare {missing} in uses_sources"
    with pytest.raises(BuildError, match=message):
        build_programme_mart(tmp_path, column, uses)


def test_the_sources_of_nomenclature_that_give_nothing_to_the_mart_need_no_declaration(
    tmp_path: Path,
) -> None:
    path = build_programme_mart(tmp_path, "budget_part", (ROW_FILE,))

    assert read_metadata(path).source_ids == (ROW_FILE,)
