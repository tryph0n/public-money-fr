from collections.abc import Mapping
from pathlib import Path

import pandas as pd
import pandera.pandas as pa
import pytest

from core.publish.versions import (
    Entry,
    Level,
    bump,
    check_entries,
    diff_shapes,
)
from core.sources.manifest import Source
from core.tables.build import Builder
from core.tables.shape import ColumnShape, TableShape, dataset_shape, table_shape

YEAR = ColumnShape("int16", False)
AMOUNT = ColumnShape("double", False)


def table(*columns: tuple[str, ColumnShape], key: tuple[str, ...] = ("year",)) -> TableShape:
    return TableShape(key, dict(columns))


def one(shape: TableShape) -> dict[str, TableShape]:
    return {"t": shape}


BASE = table(("year", YEAR), ("amount", AMOUNT), ("unit", ColumnShape("string", False, ("a", "b"))))


@pytest.mark.parametrize(
    ("new", "level", "text"),
    [
        pytest.param({}, Level.MAJOR, "table t removed", id="table removed"),
        pytest.param({**one(BASE), "u": BASE}, Level.MINOR, "table u added", id="table added"),
        pytest.param(
            one(table(*BASE.columns.items(), key=("year", "unit"))),
            Level.MAJOR,
            "table t: the key changes from (year) to (year, unit)",
            id="key changed",
        ),
        pytest.param(
            one(table(("year", YEAR), ("unit", BASE.columns["unit"]))),
            Level.MAJOR,
            "table t, column amount: removed",
            id="column removed or renamed",
        ),
        pytest.param(
            one(table(*BASE.columns.items(), ("note", ColumnShape("string", True)))),
            Level.MINOR,
            "table t, column note: added",
            id="column added",
        ),
        pytest.param(
            one(
                table(*{**BASE.columns, "amount": ColumnShape("decimal128(18, 2)", False)}.items())
            ),
            Level.MAJOR,
            "table t, column amount: the type changes from double to decimal128(18, 2)",
            id="type changed",
        ),
        pytest.param(
            one(table(*{**BASE.columns, "amount": ColumnShape("double", True)}.items())),
            Level.MAJOR,
            "table t, column amount: now accepts empty cells",
            id="column starts to accept empty cells",
        ),
        pytest.param(
            one(
                table(
                    *{**BASE.columns, "unit": ColumnShape("string", False, ("a", "b", "c"))}.items()
                )
            ),
            Level.MINOR,
            "table t, column unit: allowed values added: c",
            id="allowed value added",
        ),
        pytest.param(
            one(table(*{**BASE.columns, "unit": ColumnShape("string", False, ("a",))}.items())),
            Level.MAJOR,
            "table t, column unit: allowed values removed: b",
            id="allowed value removed",
        ),
        pytest.param(
            one(table(*reversed(BASE.columns.items()))),
            None,
            "",
            id="order of the columns is not a change",
        ),
        pytest.param(
            one(table(*{**BASE.columns, "amount": ColumnShape("double", False, ("1",))}.items())),
            Level.MINOR,
            "table t, column amount: now lists its allowed values",
            id="allowed list appears",
        ),
        pytest.param(
            one(table(*{**BASE.columns, "unit": ColumnShape("string", False)}.items())),
            Level.MINOR,
            "table t, column unit: no longer lists its allowed values",
            id="allowed list disappears",
        ),
    ],
)
def test_a_change_of_the_tables_gets_the_level_and_the_text_that_name_it(
    new: Mapping[str, TableShape], level: Level | None, text: str
) -> None:
    changes = diff_shapes(one(BASE), new)

    assert [(c.level, c.text) for c in changes] == ([] if level is None else [(level, text)])


def test_the_order_of_the_key_is_not_a_change() -> None:
    columns = BASE.columns.items()

    assert not diff_shapes(
        one(table(*columns, key=("year", "unit"))), one(table(*columns, key=("unit", "year")))
    )


def test_a_column_that_stops_accepting_empty_cells_needs_only_a_minor_version() -> None:
    old = one(table(("year", YEAR), ("note", ColumnShape("string", True))))
    new = one(table(("year", YEAR), ("note", ColumnShape("string", False))))

    changes = diff_shapes(old, new)

    assert [(c.level, c.text) for c in changes] == [
        (Level.MINOR, "table t, column note: no longer accepts empty cells")
    ]


@pytest.mark.parametrize(
    ("version", "level", "expected"),
    [
        pytest.param("0.9.4", Level.MAJOR, "0.10.0", id="breaking change before 1.0.0"),
        pytest.param("0.9.4", Level.MINOR, "0.9.5", id="other change before 1.0.0"),
        pytest.param("1.4.2", Level.MAJOR, "2.0.0", id="major"),
        pytest.param("1.4.2", Level.MINOR, "1.5.0", id="minor"),
        pytest.param("1.4.2", Level.PATCH, "1.4.3", id="patch"),
    ],
)
def test_the_smallest_next_version_follows_the_level_and_is_looser_before_1_0_0(
    version: str, level: Level, expected: str
) -> None:
    assert bump(version, level) == expected


def entry(version: str, shape: TableShape = BASE, *changes: str) -> Entry:
    return Entry(version, changes or ("Something.",), one(shape))


NO_NOTE = table(("year", YEAR), ("unit", BASE.columns["unit"]))


@pytest.mark.parametrize(
    ("entries", "current", "expected"),
    [
        pytest.param((), {}, [], id="dataset with no table and no version"),
        pytest.param((entry("0.9.0"),), one(BASE), [], id="tables equal the last version"),
        pytest.param(
            (entry("0.9.0"), entry("0.9.1", table(*BASE.columns.items(), ("n", AMOUNT)))),
            one(table(*BASE.columns.items(), ("n", AMOUNT))),
            [],
            id="number that the change needs",
        ),
        pytest.param(
            (entry("0.9.0"), entry("1.0.0")),
            one(BASE),
            [],
            id="1.0.0 with the same tables, larger than needed",
        ),
        pytest.param(
            (),
            one(BASE),
            ["core: 1 tables and no version; run `uv run python -m core version core`"],
            id="tables and no version",
        ),
        pytest.param(
            (entry("1.0.0"),),
            one(BASE),
            ["core: the first version is 1.0.0, not 0.9.0"],
            id="first version is not 0.9.0",
        ),
        pytest.param(
            (entry("0.9.0"), entry("1.0.0"), entry("1.1.0", NO_NOTE)),
            one(NO_NOTE),
            ["needs at least 2.0.0 for: table t, column amount: removed"],
            id="minor number for a removed column",
        ),
        pytest.param(
            (entry("0.9.0"), entry("0.9.0")),
            one(BASE),
            ["core: version 0.9.0 follows 0.9.0 but needs at least 0.9.1"],
            id="version that does not rise",
        ),
        pytest.param(
            (Entry("0.9.0", (" ",), one(BASE)),),
            one(BASE),
            ["core: version 0.9.0 says nothing of what changed"],
            id="entry with no text",
        ),
        pytest.param(
            (entry("0.9.0"),),
            one(NO_NOTE),
            ["core: table t, column amount: removed", "no version records it"],
            id="column removed and no new version",
        ),
        pytest.param(
            (entry("0.9.0"),),
            {},
            ["core: table t removed", "no builder makes a table of this dataset any more"],
            id="every table removed",
        ),
    ],
)
def test_the_check_gives_each_problem_with_the_dataset_the_table_and_the_column(
    entries: tuple[Entry, ...], current: Mapping[str, TableShape], expected: list[str]
) -> None:
    problems = check_entries("core", entries, current)

    assert len(problems) == len(expected)
    for text, problem in zip(expected, problems, strict=True):
        assert text in problem


def test_a_problem_names_the_smallest_number_and_the_file_to_edit() -> None:
    problems = check_entries("core", (entry("1.4.2"),), one(NO_NOTE))

    assert "add version 2.0.0" in problems[-1]
    assert "core/publish/versions/core.json" in problems[-1]


def stub_builder(dataset: str = "core") -> Builder:
    schema = pa.DataFrameSchema(
        {
            "year": pa.Column("int16", description="Year."),
            "stage": pa.Column("string", pa.Check.isin(["b", "a"]), description="Stage."),
            "level": pa.Column("Int8", nullable=True, description="Level."),
        }
    )

    def build(files: Mapping[str, list[Path]], sources: Mapping[str, Source]) -> pd.DataFrame:
        raise AssertionError("never run")

    return Builder("stub", dataset, ("a",), build, schema=schema, key=("year", "stage"))


def test_the_shape_has_the_type_of_the_file_the_empty_cells_and_the_sorted_allowed_values() -> None:
    shape = table_shape(stub_builder())

    assert shape == table(
        ("year", YEAR),
        ("stage", ColumnShape("string", False, ("a", "b"))),
        ("level", ColumnShape("int8", True)),
        key=("year", "stage"),
    )
    assert dataset_shape("finance", [stub_builder()]) == {}
