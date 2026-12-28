import argparse
import dataclasses
from collections.abc import Mapping
from decimal import Decimal
from pathlib import Path

import pandas as pd
import pandera.pandas as pa
import pytest

from core.cli import _extract, main
from core.fetch.adapters import manual_name
from core.fetch.lockfile import Lockfile, sha256_of
from core.parse.budget_rows import BudgetRowError
from core.parse.decoding import DecodingError
from core.parse.numbers import AmountError
from core.parse.pivot import PivotError
from core.parse.records import RecordsError
from core.parse.workbook import WorkbookError
from core.sources.manifest import MANIFEST_DIR, Source, load_manifest
from core.tables.build import (
    Builder,
    BuildError,
    MissingRawError,
    build_tables,
    builder_files,
    load_builders,
)
from core.tables.fiscal_commitments_scp import ScpFileError
from core.tables.macro_fr_insee_sectors import SectorFileError
from core.tables.manual import (
    DEFAULT_ROWS_DIR,
    ManualFrame,
    ManualRowsError,
    RowParser,
    compare_rows,
    extract_rows,
    raw_files,
    read_rows,
    render_rows,
    rows_path,
)
from core.tables.staff_rows import StaffFileError
from core.tables.writer import TableError
from tests.test_project_tables import KEY, mart_frame, mart_schema
from tests.test_tables import euros, good_frames

REAL = load_manifest(MANIFEST_DIR)["stability-programme-france-2016"]
TABLE = "mart_example"
RAW_TEXT = b"2016;07;1;1234.56\n2016;08;0;0.30000000000000004\n"


def toy_parser(files: list[Path]) -> pd.DataFrame:
    rows = [line.split(";") for line in files[0].read_text(encoding="utf-8").splitlines()]
    return pd.DataFrame(
        {
            "year": pd.array([int(r[0]) for r in rows], dtype="int16"),
            "code": pd.array([r[1] for r in rows], dtype="string"),
            "flag": [r[2] == "1" for r in rows],
            "amount": [float(r[3]) for r in rows],
            "source_id": pd.array([REAL.id] * len(rows), dtype="string"),
        }
    )


@pytest.fixture
def manual_dir(tmp_path: Path) -> Path:
    folder = tmp_path / "manual"
    folder.mkdir()
    (folder / manual_name(REAL)).write_bytes(RAW_TEXT)
    return folder


@pytest.fixture
def source() -> Source:
    return dataclasses.replace(REAL, access={**REAL.access, "sha256": sha256_of(RAW_TEXT)})


def extract(source: Source, manual_dir: Path, rows_dir: Path) -> Path:
    return extract_rows(
        toy_parser, source, TABLE, rows_dir, manual_dir, schema=mart_schema(), key=KEY
    )


def test_two_extractions_give_the_same_bytes(
    source: Source, manual_dir: Path, tmp_path: Path
) -> None:
    first = extract(source, manual_dir, tmp_path / "rows").read_bytes()
    second = extract(source, manual_dir, tmp_path / "rows").read_bytes()
    assert first == second
    assert first.splitlines()[0].decode() == (
        f'{{"source_id": "{source.id}", "table": "{TABLE}", "sha256": "{sha256_of(RAW_TEXT)}"}}'
    )


def test_code_with_a_leading_zero_and_amounts_read_back_as_the_parser_gave_them(
    source: Source, manual_dir: Path, tmp_path: Path
) -> None:
    path = extract(source, manual_dir, tmp_path / "rows")
    read = read_rows(path, TABLE, schema=mart_schema(), key=KEY)
    expected = toy_parser([manual_dir / manual_name(source)])
    pd.testing.assert_frame_equal(read, expected)
    assert read["code"].tolist() == ["07", "08"]
    assert read["amount"].tolist() == [1234.56, 0.1 + 0.2]
    assert [str(dtype) for dtype in read.dtypes] == [str(dtype) for dtype in expected.dtypes]


def test_a_cell_that_does_not_convert_to_its_column_type_fails(
    source: Source, manual_dir: Path, tmp_path: Path
) -> None:
    path = extract(source, manual_dir, tmp_path / "rows")
    path.write_text(path.read_text().replace('"year": 2016', '"year": "2016"', 1))
    with pytest.raises(ManualRowsError, match=r":2: column 'year'.*'2016'"):
        read_rows(path, TABLE, schema=mart_schema(), key=KEY)


def mart_builder(source: Source, seen: list[Path]) -> Builder:
    def build(files: Mapping[str, list[Path]], sources: Mapping[str, Source]) -> pd.DataFrame:
        seen.extend(files[source.id])
        return read_rows(files[source.id][0], TABLE, schema=mart_schema(), key=KEY)

    return Builder(
        TABLE, "finance", (source.id,), build, schema=mart_schema(), key=KEY,
        manual_frames=(ManualFrame(source.id, TABLE, toy_parser, mart_schema(), KEY),),
    )  # fmt: skip


def run_build(builder: Builder, source: Source, rows_dir: Path, build_dir: Path) -> list[Path]:
    return build_tables(
        [builder], Lockfile(), build_dir / "raw", build_dir, {source.id: source}, rows_dir
    )


def test_build_uses_the_committed_rows_with_no_raw_file(
    source: Source, manual_dir: Path, tmp_path: Path
) -> None:
    rows_dir = tmp_path / "rows"
    committed = extract(source, manual_dir, rows_dir)
    (manual_dir / manual_name(source)).unlink()
    seen: list[Path] = []
    [table] = run_build(mart_builder(source, seen), source, rows_dir, tmp_path / "build")
    assert seen == [committed]
    frame = pd.read_parquet(table)
    assert frame["code"].tolist() == ["07", "08"]
    assert frame["amount"].tolist() == [1234.56, 0.1 + 0.2]


def test_build_refuses_a_committed_file_with_another_checksum_and_writes_nothing(
    source: Source, manual_dir: Path, tmp_path: Path
) -> None:
    rows_dir = tmp_path / "rows"
    committed = extract(source, manual_dir, rows_dir)
    other = "0" * 64
    committed.write_text(committed.read_text().replace(sha256_of(RAW_TEXT), other))
    with pytest.raises(BuildError) as error:
        run_build(mart_builder(source, []), source, rows_dir, tmp_path / "build")
    for part in (source.id, other, sha256_of(RAW_TEXT)):
        assert part in str(error.value)
    assert not (tmp_path / "build").exists()


def test_build_with_no_committed_file_says_to_extract(source: Source, tmp_path: Path) -> None:
    with pytest.raises(BuildError, match=rf"{source.id}.*run extract {TABLE}") as error:
        run_build(mart_builder(source, []), source, tmp_path / "rows", tmp_path / "build")
    assert not isinstance(error.value, MissingRawError)


def test_equality_check_names_the_row_that_differs_and_skips_without_the_raw_file(
    source: Source, manual_dir: Path, tmp_path: Path
) -> None:
    rows_dir = tmp_path / "rows"
    committed = extract(source, manual_dir, rows_dir)
    options = {"schema": mart_schema(), "key": KEY}
    assert compare_rows(toy_parser, source, TABLE, rows_dir, manual_dir, **options) == []
    committed.write_text(committed.read_text().replace("1234.56", "1234.57"))
    [line] = compare_rows(toy_parser, source, TABLE, rows_dir, manual_dir, **options) or []
    assert "row 1" in line
    assert "'amount'" in line
    assert "1234.57" in line
    (manual_dir / manual_name(source)).unlink()
    assert compare_rows(toy_parser, source, TABLE, rows_dir, manual_dir, **options) is None


def test_extraction_without_the_raw_file_or_with_a_bad_rows_stops(
    source: Source, manual_dir: Path, tmp_path: Path
) -> None:
    (manual_dir / manual_name(source)).write_bytes(b"other")
    with pytest.raises(ManualRowsError, match="has SHA-256"):
        extract(source, manual_dir, tmp_path / "rows")
    (manual_dir / manual_name(source)).unlink()
    with pytest.raises(ManualRowsError, match="not in") as missing:
        extract(source, manual_dir, tmp_path / "rows")
    assert f"put {manual_name(source)} there" in str(missing.value)
    (manual_dir / manual_name(source)).write_bytes(RAW_TEXT)
    broken: RowParser = lambda files: toy_parser(files).assign(amount=[1.0, 1.0], code=["1", "1"])  # noqa: E731
    with pytest.raises(TableError):
        extract_rows(
            broken, source, TABLE, tmp_path / "rows", manual_dir, schema=mart_schema(), key=KEY
        )
    assert not rows_path(tmp_path / "rows", source.id, TABLE).exists()


def test_a_link_at_the_expected_name_is_read_when_valid_and_named_in_the_error_when_broken(
    source: Source, manual_dir: Path, tmp_path: Path
) -> None:
    name = manual_name(source)
    target = tmp_path / "download.csv"
    target.write_bytes(RAW_TEXT)
    (manual_dir / name).unlink()
    (manual_dir / name).symlink_to(target)
    assert raw_files(source, manual_dir) == [manual_dir / name]
    extract(source, manual_dir, tmp_path / "rows")
    target.unlink()
    with pytest.raises(ManualRowsError, match="cannot be read") as broken:
        extract(source, manual_dir, tmp_path / "rows")
    assert str(manual_dir / name) in str(broken.value)
    assert f"under the name {name}" in str(broken.value)


def registered_manual_frames() -> list[ManualFrame]:
    return [f for b in load_builders() for f in b.manual_frames if f.typed_file is None]


@pytest.mark.parametrize(
    "frame", registered_manual_frames(), ids=lambda f: f"{f.source_id}-{f.name}"
)
def test_committed_files_equal_the_parser_output(frame: ManualFrame) -> None:
    """Runs on the machine that has the raw file in `data/manual/`; skipped elsewhere."""
    differences = compare_rows(
        frame.parse,
        load_manifest(MANIFEST_DIR)[frame.source_id],
        frame.name,
        DEFAULT_ROWS_DIR,
        schema=frame.schema,
        key=frame.key,
    )
    if differences is None:
        pytest.skip(f"the raw file of {frame.source_id} is not in data/manual/")
    assert differences == []


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ('"flag": true', '"flag": null'),
        ('"year": 2016', '"year": null'),
        ('"year": 2016', '"year": 70000'),
        ('"flag": true', '"flag": "x"'),
    ],
)
def test_a_cell_that_cannot_be_read_names_the_source_the_file_and_the_line(
    source: Source, manual_dir: Path, tmp_path: Path, old: str, new: str
) -> None:
    path = extract(source, manual_dir, tmp_path / "rows")
    path.write_text(path.read_text().replace(old, new, 1))
    with pytest.raises(ManualRowsError) as error:
        read_rows(path, TABLE, schema=mart_schema(), key=KEY)
    assert f"source {source.id}: {path}:2: column" in str(error.value)


def test_a_null_in_a_required_column_fails_the_build_and_writes_nothing(
    source: Source, manual_dir: Path, tmp_path: Path
) -> None:
    rows_dir = tmp_path / "rows"
    path = extract(source, manual_dir, rows_dir)
    path.write_text(path.read_text().replace('"flag": true', '"flag": null', 1))
    with pytest.raises(BuildError, match=rf"{source.id}.*:2: column 'flag'"):
        run_build(mart_builder(source, []), source, rows_dir, tmp_path / "build")
    assert not list((tmp_path / "build").rglob("*.parquet"))


def test_a_schema_failure_in_the_committed_rows_names_the_source_and_the_file(
    source: Source, manual_dir: Path, tmp_path: Path
) -> None:
    path = extract(source, manual_dir, tmp_path / "rows")
    lines = path.read_text().splitlines()
    path.write_text("\n".join([*lines, lines[1]]) + "\n")
    with pytest.raises(TableError, match=rf"source {source.id}: .*{path.name}.*repeated key"):
        read_rows(path, TABLE, schema=mart_schema(), key=KEY)


def nullable_schema() -> pa.DataFrameSchema:
    return pa.DataFrameSchema(
        {
            "year": pa.Column("int16", description="Year."),
            "label": pa.Column("string", nullable=True, description="Label."),
            "n": pa.Column("Int8", nullable=True, description="Count."),
            "x": pa.Column("float64", nullable=True, description="Amount."),
        },
        strict=True,
        name="mart_nullable",
    )


def nullable_parser(label: str | None, n: int | None, x: float | None) -> RowParser:
    def parse(files: list[Path]) -> pd.DataFrame:
        return pd.DataFrame(
            {
                "year": pd.array([2016], dtype="int16"),
                "label": pd.array([label], dtype="string"),
                "n": pd.array([n], dtype="Int8"),
                "x": [float("nan") if x is None else x],
            }
        )

    return parse


@pytest.mark.parametrize("column", ["label", "n", "x"])
@pytest.mark.parametrize("committed_null", [True, False])
def test_equality_check_names_a_cell_that_changes_between_null_and_a_value(
    source: Source, manual_dir: Path, tmp_path: Path, column: str, committed_null: bool
) -> None:
    full = {"label": "p. 12", "n": 3, "x": 1.5}
    nulled = {**full, column: None}
    old, new = (nulled, full) if committed_null else (full, nulled)
    options = {"schema": nullable_schema(), "key": ("year",)}
    extract_rows(nullable_parser(**old), source, "t", tmp_path, manual_dir, **options)
    [line] = (
        compare_rows(nullable_parser(**new), source, "t", tmp_path, manual_dir, **options) or []
    )
    assert f"row 1, column {column!r}" in line


def test_rows_are_written_in_utf8_and_stay_deterministic(
    source: Source, manual_dir: Path, tmp_path: Path
) -> None:
    def parse(files: list[Path]) -> pd.DataFrame:
        return toy_parser(files).assign(code=pd.array(["stabilité", "08"], dtype="string"))

    kwargs = {"schema": mart_schema(), "key": KEY}
    path = extract_rows(parse, source, TABLE, tmp_path / "rows", manual_dir, **kwargs)
    first = path.read_bytes()
    assert "stabilité".encode() in first
    extract_rows(parse, source, TABLE, tmp_path / "rows", manual_dir, **kwargs)
    assert path.read_bytes() == first
    assert read_rows(path, TABLE, **kwargs)["code"].tolist() == ["stabilité", "08"]


def test_extract_with_a_parser_key_that_is_not_in_the_manifest_exits_2(
    caplog: pytest.LogCaptureFixture, tmp_path: Path
) -> None:
    builder = Builder(
        TABLE, "finance", ("not-a-source",), lambda files, sources: mart_frame(),
        schema=mart_schema(), key=KEY,
        manual_frames=(ManualFrame("not-a-source", TABLE, toy_parser, mart_schema(), KEY),),
    )  # fmt: skip
    assert main(["extract", "--rows-dir", str(tmp_path)], [builder]) == 2
    assert "not-a-source" in caplog.text


def test_a_decimal_amount_is_committed_with_its_exact_text_and_read_back_equal(
    tmp_path: Path,
) -> None:
    frame = good_frames()["state_revenue_lines"]
    frame["amount_eur"] = euros("2824855.80", "-0.05")
    text = render_rows(frame, "a", "state_revenue_lines", "0" * 64)
    path = tmp_path / "state_revenue_lines.jsonl"
    path.write_text(text, encoding="utf-8")
    assert '"amount_eur": 2824855.80,' in text
    read = read_rows(path, "state_revenue_lines")
    assert read["amount_eur"].tolist() == [Decimal("2824855.80"), Decimal("-0.05")]


def two_frame_builders(source: Source, seen: list[Path]) -> list[Builder]:
    """A table that declares two files of the source, and a second table that reads the source."""

    def other_build(files: Mapping[str, list[Path]], sources: Mapping[str, Source]) -> pd.DataFrame:
        seen.extend(files[source.id])
        return mart_frame().assign(source_id=source.id)

    declaring = mart_builder(source, [])
    declaring = dataclasses.replace(
        declaring,
        manual_frames=(
            *declaring.manual_frames,
            ManualFrame(source.id, "second_frame", toy_parser, mart_schema(), KEY),
        ),
    )
    reading = Builder(
        "mart_other", "finance", (source.id,), other_build, schema=mart_schema(), key=KEY
    )
    return [declaring, reading]


def test_a_builder_gets_every_committed_file_of_the_source_and_a_missing_one_stops_the_build(
    source: Source, manual_dir: Path, tmp_path: Path
) -> None:
    rows_dir = tmp_path / "rows"
    first = extract(source, manual_dir, rows_dir)
    extract_rows(
        toy_parser, source, "second_frame", rows_dir, manual_dir, schema=mart_schema(), key=KEY
    )
    seen: list[Path] = []
    build_tables(
        two_frame_builders(source, seen), Lockfile(), tmp_path / "raw", tmp_path / "build",
        {source.id: source}, rows_dir,
    )  # fmt: skip
    assert seen == [first, rows_path(rows_dir, source.id, "second_frame")]

    seen.clear()
    declaring, reading = two_frame_builders(source, seen)
    build_tables(
        [reading], Lockfile(), tmp_path / "raw", tmp_path / "b1",
        {source.id: source}, rows_dir, [declaring, reading],
    )  # fmt: skip
    assert seen == [first, rows_path(rows_dir, source.id, "second_frame")]

    rows_path(rows_dir, source.id, "second_frame").unlink()
    with pytest.raises(BuildError, match=rf"second_frame.*run extract {TABLE}"):
        build_tables(
            two_frame_builders(source, []), Lockfile(), tmp_path / "raw", tmp_path / "b2",
            {source.id: source}, rows_dir,
        )  # fmt: skip


def test_a_downloaded_source_with_no_raw_file_raises_the_error_that_a_test_skips_on(
    tmp_path: Path,
) -> None:
    manifest = load_manifest()
    builder = Builder("t", "finance", ("execution-2023",), lambda files, sources: pd.DataFrame())
    with pytest.raises(MissingRawError, match="source execution-2023 has no file in the raw cache"):
        builder_files(builder, Lockfile(), tmp_path, manifest, {})


def test_a_manual_source_with_no_declared_committed_file_is_refused_with_table_and_source(
    source: Source, tmp_path: Path
) -> None:
    builder = Builder("t", "finance", (source.id,), lambda files, sources: pd.DataFrame())
    with pytest.raises(BuildError, match=rf"table 't': manual source {source.id} has no committed"):
        builder_files(builder, Lockfile(), tmp_path, {source.id: source}, {})


def test_extraction_of_an_empty_file_placed_by_hand_says_zero_byte_and_names_the_path(
    source: Source, manual_dir: Path, tmp_path: Path
) -> None:
    placed = manual_dir / manual_name(source)
    placed.write_bytes(b"")
    with pytest.raises(ManualRowsError, match="is a zero-byte file") as error:
        extract(source, manual_dir, tmp_path / "rows")
    assert str(error.value) == f"source {source.id}: {placed} is a zero-byte file"


def extract_with_parser(parse: RowParser, source: Source, manual_dir: Path, tmp_path: Path) -> int:
    builder = Builder(
        TABLE, "finance", (source.id,), lambda files, sources: mart_frame(),
        schema=mart_schema(), key=KEY,
        manual_frames=(ManualFrame(source.id, TABLE, parse, mart_schema(), KEY),),
    )  # fmt: skip
    args = argparse.Namespace(targets=[], rows_dir=tmp_path / "rows", manual_dir=manual_dir)
    return _extract(args, [builder], {source.id: source})


@pytest.mark.parametrize(
    "error_class",
    [
        AmountError,
        BudgetRowError,
        DecodingError,
        PivotError,
        RecordsError,
        ScpFileError,
        SectorFileError,
        StaffFileError,
        WorkbookError,
    ],
)
def test_extract_with_a_layout_error_of_a_parser_logs_one_line_and_exits_1(
    error_class: type[ValueError],
    source: Source,
    caplog: pytest.LogCaptureFixture,
    manual_dir: Path,
    tmp_path: Path,
) -> None:
    def parse(files: list[Path]) -> pd.DataFrame:
        raise error_class("file.xlsx, sheet 'S', cell B7: not a year")

    assert extract_with_parser(parse, source, manual_dir, tmp_path) == 1
    [record] = caplog.records
    assert record.getMessage() == "file.xlsx, sheet 'S', cell B7: not a year"
    assert record.exc_info is None


def test_extract_lets_a_value_error_that_is_not_a_layout_error_escape_with_its_traceback(
    source: Source, manual_dir: Path, tmp_path: Path
) -> None:
    def parse(files: list[Path]) -> pd.DataFrame:
        raise ValueError("bug")

    with pytest.raises(ValueError, match="^bug$"):
        extract_with_parser(parse, source, manual_dir, tmp_path)
