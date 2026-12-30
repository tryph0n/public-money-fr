import dataclasses
from collections.abc import Mapping
from pathlib import Path

import pandas as pd
import pandera.pandas as pa
import pytest

from core.cli import main
from core.publish.dataset_text import DATASET_TEXTS, VersionsFileError, with_versions
from core.publish.hub import DATASET_NAMES
from core.publish.versions import (
    Entry,
    Level,
    VersionsError,
    bump,
    check_entries,
    diff_shapes,
    dump_entries,
    load_entries,
    next_entries,
)
from core.sources.manifest import Source
from core.tables.build import Builder, registered_builders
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


def test_a_new_entry_or_a_correction_is_added_after_the_last_one() -> None:
    added = table(*BASE.columns.items(), ("n", AMOUNT))
    first = (entry("1.0.0"),)

    appended = next_entries(first, one(added))
    patched = next_entries(first, one(BASE), note="Corrected the amounts of 2020.")

    assert [e.version for e in appended] == ["1.0.0", "1.1.0"]
    assert appended[-1].changes == ("Table t, column n: added.",)
    assert [(e.version, e.changes) for e in patched] == [
        ("1.0.0", ("Something.",)),
        ("1.0.1", ("Corrected the amounts of 2020.",)),
    ]


def test_the_first_entry_completed_in_place_keeps_its_texts_and_takes_the_new_shape() -> None:
    first = (entry("0.9.0"),)

    changed = next_entries(first, one(NO_NOTE), update_last=True)
    noted = next_entries(first, one(NO_NOTE), update_last=True, note="Amounts in cents.")

    assert [(e.version, e.changes, e.tables) for e in changed] == [
        ("0.9.0", ("Something.",), one(NO_NOTE))
    ]
    assert noted[0].changes == ("Something.", "Amounts in cents.")


def test_a_later_entry_completed_in_place_says_what_changed_since_the_version_before() -> None:
    added = table(*BASE.columns.items(), ("n", AMOUNT))
    written = Entry("1.1.0", ("Table t, column n: added.", "Written by hand."), one(added))
    entries = (entry("1.0.0"), written)

    gone = next_entries(entries, one(BASE), update_last=True)
    other = next_entries(entries, one(NO_NOTE), update_last=True, note="Dropped the amounts.")
    kept = next_entries(
        entries, one(table(*added.columns.items(), ("m", AMOUNT))), update_last=True
    )
    undone = next_entries(
        (entry("1.0.0"), Entry("1.1.0", ("Table t, column n: added.",), one(added))),
        one(BASE),
        update_last=True,
    )

    assert [(e.version, e.changes) for e in gone] == [
        ("1.0.0", ("Something.",)),
        ("1.1.0", ("Written by hand.",)),
    ]
    assert [(e.version, e.changes) for e in other[1:]] == [
        ("2.0.0", ("Written by hand.", "Table t, column amount: removed.", "Dropped the amounts."))
    ]
    assert [e.version for e in undone] == ["1.0.0"]
    assert kept[1].changes == (
        "Table t, column n: added.",
        "Written by hand.",
        "Table t, column m: added.",
    )
    assert (kept[1].version, kept[1].tables["t"].columns.keys()) == (
        "1.1.0",
        {"year", "amount", "unit", "n", "m"},
    )


def test_the_first_tables_of_a_dataset_start_at_0_9_0() -> None:
    (first,) = next_entries((), one(BASE))

    (noted,) = next_entries((), one(BASE), note="Built from the 2020 files.")

    assert first.version == "0.9.0"
    assert "can still change until version 1.0.0" in first.changes[0]
    assert first.tables == one(BASE)
    assert noted.changes[1:] == ("Built from the 2020 files.",)


@pytest.mark.parametrize(
    ("entries", "current", "update_last", "message"),
    [
        pytest.param((), {}, False, "has no table", id="no table"),
        pytest.param((entry("1.0.0"),), one(BASE), False, "equal version 1.0.0", id="no change"),
        pytest.param((), one(BASE), True, "no version to complete", id="no entry to complete"),
    ],
)
def test_recording_nothing_is_refused(
    entries: tuple[Entry, ...],
    current: Mapping[str, TableShape],
    update_last: bool,
    message: str,
) -> None:
    with pytest.raises(VersionsError, match=message):
        next_entries(entries, current, update_last=update_last)


def test_the_file_of_versions_reads_back_as_written(tmp_path: Path) -> None:
    entries = (
        Entry("1.0.0", ("First.",), one(BASE)),
        Entry("1.1.0", ('Né "é".',), {**one(BASE), "u": table(("year", YEAR), key=("year",))}),
    )
    (tmp_path / "core.json").write_text(dump_entries(entries), encoding="utf-8")

    assert load_entries("core", tmp_path) == entries
    assert load_entries("finance", tmp_path) == ()


def test_a_broken_file_of_versions_is_refused_with_its_name(tmp_path: Path) -> None:
    (tmp_path / "core.json").write_text('{"versions": [{"version": "1.0.0"}]}', encoding="utf-8")

    with pytest.raises(VersionsError, match="core.json"):
        load_entries("core", tmp_path)


def test_a_number_that_is_not_a_version_is_refused_with_the_name_of_the_file(
    tmp_path: Path,
) -> None:
    (tmp_path / "core.json").write_text(
        dump_entries((entry("1.0.0"),)).replace("1.0.0", "1.1"), encoding="utf-8"
    )

    with pytest.raises(VersionsError, match=r"core\.json.*MAJOR\.MINOR\.PATCH"):
        load_entries("core", tmp_path)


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


def test_the_command_writes_the_first_version_then_refuses_an_unchanged_dataset(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    argv = ["version", "core", "--versions-dir", str(tmp_path)]

    assert main(argv, [stub_builder()]) == 0
    assert [e.version for e in load_entries("core", tmp_path)] == ["0.9.0"]
    assert main(argv, [stub_builder()]) == 2
    assert "equal version 0.9.0" in caplog.text
    assert main(["version", "finance", "--versions-dir", str(tmp_path)], [stub_builder()]) == 2


def test_the_command_completes_the_last_version_in_place_with_a_note(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = ["--versions-dir", str(tmp_path)]
    assert main(["version", "core", *folder], [stub_builder()]) == 0

    code = main(
        ["version", "core", "--update-last", "--note", "Levels are in cents.", *folder],
        [stub_builder()],
    )

    (only,) = load_entries("core", tmp_path)
    assert code == 0
    assert (only.version, only.changes[1:]) == ("0.9.0", ("Levels are in cents.",))
    assert "completed version 0.9.0 in place" in capsys.readouterr().out


def test_the_command_removes_an_unpublished_version_when_its_change_is_undone(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = ["--versions-dir", str(tmp_path)]
    plain = stub_builder()
    schema = plain.schema.add_columns({"extra": pa.Column("string", description="Extra.")})
    wider = dataclasses.replace(plain, schema=schema)
    assert main(["version", "core", *folder], [plain]) == 0
    assert main(["version", "core", *folder], [wider]) == 0
    assert [e.version for e in load_entries("core", tmp_path)] == ["0.9.0", "0.9.1"]

    assert main(["version", "core", "--update-last", *folder], [plain]) == 0

    assert [e.version for e in load_entries("core", tmp_path)] == ["0.9.0"]
    out = capsys.readouterr().out
    assert "removed version 0.9.1; the tables equal 0.9.0 again" in out
    assert "right only if the card of the dataset on Hugging Face does not give 0.9.1" in out


def test_the_versions_of_each_dataset_match_the_tables_of_the_code() -> None:
    builders = registered_builders()
    problems = [
        problem
        for dataset in DATASET_NAMES
        for problem in check_entries(
            dataset, load_entries(dataset), dataset_shape(dataset, builders)
        )
    ]

    assert problems == [], "\n".join(problems)


def test_the_text_of_a_dataset_gets_the_versions_of_its_file_when_the_card_is_built(
    tmp_path: Path,
) -> None:
    (tmp_path / "core.json").write_text(dump_entries((entry("0.9.0"),)), encoding="utf-8")

    text = with_versions(DATASET_TEXTS["core"], "core", tmp_path)

    assert DATASET_TEXTS["core"].versions == ()
    assert (text.version, text.versions) == ("0.9.0", load_entries("core", tmp_path))


def test_a_broken_file_of_versions_stops_the_publish_with_its_name(tmp_path: Path) -> None:
    (tmp_path / "core.json").write_text("<<<<<<< HEAD", encoding="utf-8")

    with pytest.raises(VersionsFileError, match=r"core\.json"):
        with_versions(DATASET_TEXTS["core"], "core", tmp_path)


@pytest.mark.parametrize("content", [None, '{"versions": []}'], ids=["missing file", "no entry"])
def test_a_dataset_with_tables_and_no_version_stops_the_publish(
    tmp_path: Path, content: str | None
) -> None:
    if content is not None:
        (tmp_path / "core.json").write_text(content, encoding="utf-8")

    with pytest.raises(VersionsFileError, match=r"has tables and no version.*core\.json"):
        with_versions(DATASET_TEXTS["core"], "core", tmp_path)
