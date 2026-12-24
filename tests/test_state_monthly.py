import calendar
import dataclasses
from decimal import Decimal
from pathlib import Path

import pandas as pd
import pytest

from core.sources.manifest import Source, load_manifest
from core.sources.periods import PeriodRow, PeriodsRead
from core.tables.build import BuildError
from core.tables.schemas import KEYS, SCHEMAS
from core.tables.state_monthly import (
    CUMULATIVE_LINES,
    FILE_2013_2023,
    FILE_2024,
    SOURCE_ID,
    Row,
    assemble,
    check_continuity,
    months_between,
    read_rows,
)
from tests.raw import RAW, require_pinned
from tests.test_periods import build

LABELS = ("Niveau", "Niveau ligne", "Catégorie", "Sous-catégorie", "Ligne")
LEVEL_TEXT = {1: "Sous-total de niveau 1", 2: "Sous-total de niveau 2"}
SOLDE = ("0", "Nul", "Solde budgétaire", "Solde budgétaire", "Solde budgétaire")


def lines(skip: str = "") -> list[tuple[str, str, str, str, str]]:
    spending = [
        ("2", LEVEL_TEXT[2], "Dépenses", "Budget général", label)
        for label in CUMULATIVE_LINES
        if label != skip
    ]
    return [SOLDE, *spending]


def header(period: str) -> str:
    year, month = int(period[:4]), int(period[5:])
    return f"{calendar.monthrange(year, month)[1]:02d}/{month:02d}/{year}"


def smb_file(
    periods: list[str],
    *,
    skip: str = "",
    empty_rows: int = 0,
    fall_in: str = "",
    headers: dict[str, str] | None = None,
) -> bytes:
    """A file of the producer: cumulative amounts, 1000 euros more each month of a year."""
    heads = [(headers or {}).get(p, header(p)) for p in periods]
    rows = []
    for number, label in enumerate(lines(skip)):
        values = []
        for period in periods:
            amount = int(period[5:]) * 1000 + number
            if period == fall_in and label[4] == CUMULATIVE_LINES[0]:
                amount = 1
            values.append(f"{amount},5")
        rows.append([*label, *values])
    data = build(heads, rows, empty_lines=empty_rows)
    return data


def source(through_2024: str) -> Source:
    real = load_manifest()[SOURCE_ID]
    assert real.last_update is not None
    through = {FILE_2013_2023: "2023-12", FILE_2024: through_2024}
    return dataclasses.replace(
        real, last_update=dataclasses.replace(real.last_update, through=through)
    )


def write_files(
    tmp_path: Path, first: bytes, second: bytes, through_2024: str
) -> tuple[dict[str, list[Path]], dict[str, Source]]:
    paths = []
    for name, data in ((FILE_2013_2023, first), (FILE_2024, second)):
        path = tmp_path / name
        path.write_bytes(data)
        paths.append(path)
    return {SOURCE_ID: paths}, {SOURCE_ID: source(through_2024)}


def run(
    tmp_path: Path,
    first: bytes | None = None,
    second: list[str] | bytes | None = None,
    through_2024: str = "2024-03",
) -> pd.DataFrame:
    years = months_between("2013-01", "2023-12")
    months_2024 = second if isinstance(second, list) else months_between("2024-01", "2024-03")
    data_first = first if first is not None else smb_file(years, empty_rows=10)
    data_second = second if isinstance(second, bytes) else smb_file(months_2024)
    files, sources = write_files(tmp_path, data_first, data_second, through_2024)
    return assemble(files, sources)


def test_the_two_files_give_one_row_for_each_line_and_month_and_no_row_for_empty_rows(
    tmp_path: Path,
) -> None:
    table = run(tmp_path)
    assert len(table) == 6 * (132 + 3)
    assert table[["year", "month"]].drop_duplicates().shape[0] == 135
    december = table[(table["month"] == 12) & (table["line_label"] == "Solde budgétaire")]
    assert sorted(december["year"]) == list(range(2013, 2024))
    assert not table.duplicated(list(KEYS["state_monthly"])).any()
    SCHEMAS["state_monthly"].validate(table)


def test_a_month_that_the_file_gets_after_through_changes_no_row(tmp_path: Path) -> None:
    through_march = run(tmp_path)
    longer = smb_file(months_between("2024-01", "2024-04"))
    other = tmp_path / "other"
    other.mkdir()
    with_april = run(other, second=longer, through_2024="2024-03")
    pd.testing.assert_frame_equal(through_march, with_april)


@pytest.mark.parametrize(
    ("second", "through_2024", "message"),
    [
        (["2024-01", "2024-03"], "2024-03", "month 2024-02 is missing"),
        (["2024-02", "2024-03"], "2024-03", "month 2024-01 is missing"),
        (months_between("2023-12", "2024-02"), "2024-02", "two rows for one month"),
    ],
    ids=["gap-inside-2024", "gap-between-the-files", "files-overlap"],
)
def test_a_missing_or_doubled_month_stops_the_build_and_names_the_month(
    tmp_path: Path, second: list[str], through_2024: str, message: str
) -> None:
    with pytest.raises(BuildError, match=message):
        run(tmp_path, second=second, through_2024=through_2024)


def test_a_line_that_one_file_lacks_stops_the_build_and_names_the_line(tmp_path: Path) -> None:
    second = smb_file(months_between("2024-01", "2024-03"), skip="Dépenses de personnel")
    with pytest.raises(BuildError, match="month 2024-01 is missing for the line 'Dépenses de pers"):
        run(tmp_path, second=second)


def test_a_cumulative_line_that_falls_within_a_year_stops_the_build(tmp_path: Path) -> None:
    second = smb_file(months_between("2024-01", "2024-03"), fall_in="2024-03")
    with pytest.raises(BuildError, match="'Dépenses de personnel' falls from .* in 2024-03"):
        run(tmp_path, second=second)


def test_a_missing_cumulative_line_stops_the_build(tmp_path: Path) -> None:
    first = smb_file(months_between("2013-01", "2023-12"), skip="Dépenses de personnel")
    second = smb_file(months_between("2024-01", "2024-03"), skip="Dépenses de personnel")
    with pytest.raises(BuildError, match="'Dépenses de personnel' is not in the files"):
        run(tmp_path, first=first, second=second)


def test_a_file_with_no_through_in_the_manifest_is_refused(tmp_path: Path) -> None:
    files, sources = write_files(
        tmp_path,
        smb_file(months_between("2013-01", "2023-12")),
        smb_file(months_between("2024-01", "2024-03")),
        "2024-03",
    )
    real = sources[SOURCE_ID]
    assert real.last_update is not None
    bare = dataclasses.replace(
        real,
        last_update=dataclasses.replace(real.last_update, through={FILE_2013_2023: "2023-12"}),
    )
    with pytest.raises(BuildError, match="Serie longue SMB_DGFiP_2024-xx.csv: the manifest gives"):
        assemble(files, {SOURCE_ID: bare})


def labelled(values: tuple[str, ...], labels: tuple[str, ...] = (*SOLDE,)) -> PeriodsRead:
    return PeriodsRead(
        periods=tuple(f"2013-{m:02d}" for m in range(1, len(values) + 1)),
        rows=(PeriodRow(labels=labels, values=values),),
    )


def test_an_amount_is_in_euros_rounded_to_the_cent_and_a_label_loses_its_extra_spaces() -> None:
    labels = ("2", "Sous-total de niveau 2", "Dépenses", "", "Charges de la dette  ")
    rows = read_rows(labelled(("-80820222556,9801", "1137842143"), labels), "f.csv")
    assert [row.amount for row in rows] == [Decimal("-80820222556.98"), Decimal("1137842143.00")]
    assert (rows[0].level, rows[0].sub_category, rows[0].line_label) == (
        2,
        None,
        "Charges de la dette",
    )


@pytest.mark.parametrize(
    ("values", "labels", "message"),
    [
        (("",), SOLDE, "month 2013-01: the amount is empty"),
        (("1",), ("1", "Nul", "c", "s", "l"), "the level 1 and the level text 'Nul' differ"),
        (("1",), ("x", "Nul", "c", "s", "l"), "the level 'x' is not a number"),
        (("1",), ("0", "Nul", "c", "s", " "), "the category or the line label is empty"),
    ],
    ids=["empty-amount", "level-text-differs", "level-not-a-number", "empty-label"],
)
def test_a_line_that_breaks_a_rule_of_the_file_is_refused(
    values: tuple[str, ...], labels: tuple[str, ...], message: str
) -> None:
    with pytest.raises(BuildError, match=message):
        read_rows(labelled(values, labels), "f.csv")


def test_the_pinned_files_build_every_month_to_through() -> None:
    require_pinned(SOURCE_ID)
    manifest = load_manifest()
    files = {SOURCE_ID: sorted((RAW / SOURCE_ID).iterdir())}
    table = assemble(files, manifest)
    through = manifest[SOURCE_ID].last_update
    assert through is not None
    last = through.through[FILE_2024]
    assert len(table) == 26 * len(months_between("2013-01", last))
    assert not table.duplicated(list(KEYS["state_monthly"])).any()
    SCHEMAS["state_monthly"].validate(table)
    solde = table[table["line_label"] == "Solde budgétaire"].set_index(["year", "month"])
    assert solde.loc[(2013, 12), "amount_eur"] == Decimal("-74867970256.23")
    assert solde.loc[(2023, 12), "amount_eur"] == Decimal("-172972201009.24")


def test_a_line_with_two_hierarchy_levels_stops_the_build() -> None:
    line = ("Dépenses", "Budget général", "Dépenses de personnel")
    rows = [Row("2013-01", 2, *line, Decimal(1)), Row("2013-02", 3, *line, Decimal(2))]
    with pytest.raises(BuildError, match="'Dépenses de personnel' has two hierarchy levels"):
        check_continuity(rows)
