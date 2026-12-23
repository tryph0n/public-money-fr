import dataclasses
from collections.abc import Mapping
from pathlib import Path

import pandas as pd
import pandera.pandas as pa
import pytest

from core.cli import main
from core.fetch.lockfile import Lockfile
from core.sources.manifest import MANIFEST_DIR, Source, load_manifest
from core.tables.build import Builder, BuildError, build_tables, load_builders
from core.tables.manual import (
    DEFAULT_ROWS_DIR,
    ManualFrame,
    ManualRowsError,
    extract_frame,
    read_rows,
    rows_path,
    typed_frame,
    typed_rows_differences,
)
from core.tables.writer import TableError

SOURCE = load_manifest(MANIFEST_DIR)["stability-programme-france-2016"]
PIN = SOURCE.access["sha256"]
TABLE = "typed_example"
KEY = ("year", "indicator")
TYPED = (
    f"# sha256: {PIN}\n"
    "year,indicator,value,reference,source_id\n"
    f"2016,net_lending,-3.3,p. 12,{SOURCE.id}\n"
    f"2017,net_lending,-2.7,p. 12,{SOURCE.id}\n"
    f'2017,gross_debt,96.5,"table 2, p. 40",{SOURCE.id}\n'
)


def schema(place_dtype: str = "string") -> pa.DataFrameSchema:
    return pa.DataFrameSchema(
        {
            "year": pa.Column("int16", description="Year."),
            "indicator": pa.Column("string", description="Indicator."),
            "value": pa.Column("float64", description="Value."),
            "reference": pa.Column(place_dtype, description="Page of the document."),
            "source_id": pa.Column("string", description="Source id."),
        },
        strict=True,
        name=TABLE,
    )


def frame_in(typed_dir: Path, text: str = TYPED) -> ManualFrame:
    (typed_dir / SOURCE.id).mkdir(parents=True, exist_ok=True)
    (typed_dir / SOURCE.id / f"{TABLE}.csv").write_text(text, encoding="utf-8")
    return typed_frame(SOURCE.id, TABLE, "reference", schema=schema(), key=KEY, typed_dir=typed_dir)


def builder_of(frame: ManualFrame, table_schema: pa.DataFrameSchema | None = None) -> Builder:
    table_schema = table_schema or schema()

    def build(files: Mapping[str, list[Path]], sources: Mapping[str, Source]) -> pd.DataFrame:
        return read_rows(files[SOURCE.id][0], TABLE, schema=table_schema, key=KEY)

    return Builder(
        TABLE, "finance", (SOURCE.id,), build, schema=table_schema, key=KEY, manual_frames=(frame,)
    )


def run_build(builder: Builder, source: Source, rows_dir: Path, out: Path) -> list[Path]:
    return build_tables([builder], Lockfile(), out / "raw", out, {source.id: source}, rows_dir)


def test_build_writes_the_typed_rows_with_no_copy_of_the_document(tmp_path: Path) -> None:
    frame = frame_in(tmp_path / "typed")
    extract_frame(frame, SOURCE, tmp_path / "rows", tmp_path / "no-manual-folder")
    [table] = run_build(builder_of(frame), SOURCE, tmp_path / "rows", tmp_path / "build")
    rows = pd.read_parquet(table)
    assert rows["year"].tolist() == [2016, 2017, 2017]
    assert rows["value"].tolist() == [-3.3, -2.7, 96.5]
    assert rows["reference"].tolist() == ["p. 12", "p. 12", "table 2, p. 40"]


def test_a_changed_pin_stops_the_extraction_naming_both_checksums(tmp_path: Path) -> None:
    frame = frame_in(tmp_path / "typed")
    new = "0" * 64
    moved = dataclasses.replace(SOURCE, access={**SOURCE.access, "sha256": new})
    with pytest.raises(ManualRowsError) as error:
        extract_frame(frame, moved, tmp_path / "rows")
    for part in (SOURCE.id, PIN, new):
        assert part in str(error.value)
    assert not rows_path(tmp_path / "rows", SOURCE.id, TABLE).exists()


def test_a_typed_row_with_no_page_stops_extract_naming_the_file_and_the_line(
    tmp_path: Path,
) -> None:
    broken = TYPED.replace(",p. 12,", ",  ,", 1)
    frame = frame_in(tmp_path / "typed", broken)
    with pytest.raises(ManualRowsError) as error:
        extract_frame(frame, SOURCE, tmp_path / "rows")
    assert f"{frame.typed_file}:3: no page or article in column 'reference'" in str(error.value)
    assert not rows_path(tmp_path / "rows", SOURCE.id, TABLE).exists()


def test_a_committed_row_with_no_page_stops_build_naming_the_file_and_the_line(
    tmp_path: Path,
) -> None:
    frame = frame_in(tmp_path / "typed")
    path = extract_frame(frame, SOURCE, tmp_path / "rows")
    path.write_text(path.read_text().replace('"reference": "p. 12"', '"reference": null', 1))
    with pytest.raises(BuildError, match=rf"{path}:2: no page or article"):
        run_build(builder_of(frame), SOURCE, tmp_path / "rows", tmp_path / "build")
    assert not (tmp_path / "build").exists()


def test_a_numeric_page_column_extracts_and_builds(tmp_path: Path) -> None:
    numeric = TYPED.replace("p. 12", "12").replace("table 2, p. 40", "40")
    (tmp_path / "typed" / SOURCE.id).mkdir(parents=True)
    (tmp_path / "typed" / SOURCE.id / f"{TABLE}.csv").write_text(numeric, encoding="utf-8")
    sch = schema("int16")
    frame = typed_frame(
        SOURCE.id, TABLE, "reference", schema=sch, key=KEY, typed_dir=tmp_path / "typed"
    )
    extract_frame(frame, SOURCE, tmp_path / "rows")
    [table] = run_build(builder_of(frame, sch), SOURCE, tmp_path / "rows", tmp_path / "build")
    assert pd.read_parquet(table)["reference"].tolist() == [12, 12, 40]


def test_a_typed_file_with_a_byte_order_mark_extracts(tmp_path: Path) -> None:
    frame = frame_in(tmp_path / "typed", "\ufeff" + TYPED)
    path = extract_frame(frame, SOURCE, tmp_path / "rows")
    assert path.read_text().count("\n") == 4


@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        ("# sha256: ", "# pin: ", ":1: the first line"),
        (
            "year,indicator,value,reference,source_id",
            "year,indicator,value,source_id",
            ":2: the columns",
        ),
        ("-2.7", "x", r":4: column 'value': 'x' is not a number"),
        (",p. 12,", ",p. 12,extra,", ":3: 6 cells"),
        (f",{SOURCE.id}\n", ",ameco-net-lending\n", ":3: source_id 'ameco-net-lending'"),
    ],
    ids=["no-pin-line", "other-columns", "not-a-number", "extra-cell", "other-document"],
)
def test_a_malformed_typed_file_stops_extract_naming_the_line(
    tmp_path: Path, old: str, new: str, message: str
) -> None:
    frame = frame_in(tmp_path / "typed", TYPED.replace(old, new, 1))
    with pytest.raises(ManualRowsError, match=message):
        extract_frame(frame, SOURCE, tmp_path / "rows")


def test_a_place_column_that_is_not_a_column_of_the_table_stops_extract(tmp_path: Path) -> None:
    frame = frame_in(tmp_path / "typed")
    wrong = typed_frame(
        SOURCE.id, TABLE, "page", schema=schema(), key=KEY, typed_dir=tmp_path / "typed"
    )
    assert frame.typed_file == wrong.typed_file
    with pytest.raises(ManualRowsError, match="'page' is not a column of table"):
        extract_frame(wrong, SOURCE, tmp_path / "rows")


def test_a_bool_cell_other_than_true_or_false_stops_extract(tmp_path: Path) -> None:
    flagged = pa.DataFrameSchema(
        {
            **schema().columns,
            "estimate": pa.Column("bool", description="Estimate."),
        },
        strict=True,
        name=TABLE,
    )
    text = "# sha256: " + PIN + "\nyear,indicator,value,reference,source_id,estimate\n"
    text += f"2016,net_lending,-3.3,p. 12,{SOURCE.id},yes\n"
    (tmp_path / "typed" / SOURCE.id).mkdir(parents=True)
    (tmp_path / "typed" / SOURCE.id / f"{TABLE}.csv").write_text(text, encoding="utf-8")
    frame = typed_frame(
        SOURCE.id, TABLE, "reference", schema=flagged, key=KEY, typed_dir=tmp_path / "typed"
    )
    with pytest.raises(ManualRowsError, match=":3: column 'estimate': 'yes' is not true or false"):
        extract_frame(frame, SOURCE, tmp_path / "rows")


def test_a_repeated_key_in_the_typed_file_stops_extract(tmp_path: Path) -> None:
    frame = frame_in(tmp_path / "typed", TYPED + f"2016,net_lending,-1.0,p. 3,{SOURCE.id}\n")
    with pytest.raises(TableError, match="repeated key"):
        extract_frame(frame, SOURCE, tmp_path / "rows")


def test_the_committed_rows_must_be_the_extraction_of_the_typed_file(tmp_path: Path) -> None:
    frame = frame_in(tmp_path / "typed")
    extract_frame(frame, SOURCE, tmp_path / "rows")
    assert typed_rows_differences(frame, SOURCE, tmp_path / "rows") == []
    frame_in(tmp_path / "typed", TYPED.replace("96.5", "96.6"))
    [line] = typed_rows_differences(frame, SOURCE, tmp_path / "rows")
    assert "run extract typed_example" in line


def test_extract_command_writes_the_typed_rows_with_no_document_on_the_machine(
    tmp_path: Path,
) -> None:
    frame = frame_in(tmp_path / "typed")
    status = main(
        ["extract", "--rows-dir", str(tmp_path / "rows"), "--manual-dir", str(tmp_path / "none")],
        [builder_of(frame)],
    )
    assert status == 0
    assert rows_path(tmp_path / "rows", SOURCE.id, TABLE).read_text().count("\n") == 4


def registered_typed_frames() -> list[ManualFrame]:
    return [f for b in load_builders() for f in b.manual_frames if f.typed_file is not None]


@pytest.mark.parametrize(
    "frame", registered_typed_frames(), ids=lambda f: f"{f.source_id}-{f.name}"
)
def test_committed_rows_of_each_typed_frame_are_the_extraction_of_its_typed_file(
    frame: ManualFrame,
) -> None:
    source = load_manifest(MANIFEST_DIR)[frame.source_id]
    assert typed_rows_differences(frame, source, DEFAULT_ROWS_DIR) == []
