"""Build the table `nomenclature` from the label frames of the State budget parsers.

`state_budget_lines` has no label column, so each parser returns a label frame next to its
budget rows (docs page "State budget model", rule 1). The build merges the frames of each year
into one row for each year and programme of the budget rows, fills the labels that the rules
allow, and takes `mission_family` from the two reviewed files of this folder.
"""

import re
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from core.parse.records import read_records
from core.tables.schemas import LABEL_FRAME, LABEL_FRAME_KEY, NOMENCLATURE
from core.tables.writer import validate_table

TABLES_DIR = Path(__file__).parent
KEY = ["year", "programme_code"]
LABEL_COLUMNS = ("programme_label", "mission_label")
_SPACES = re.compile(r"\s+")


class NomenclatureError(ValueError):
    """The frames or the family files break a rule of the nomenclature build."""


def normalise_label(label: str) -> str:
    """Give the form in which the build compares two labels.

    `’` becomes `'`, each run of white space becomes one space, the spaces at the ends go, and
    the text is case-folded.

    Args:
        label: A programme or mission label as published.

    Returns:
        The label in its compared form.
    """
    return _SPACES.sub(" ", label.replace("’", "'")).strip().casefold()


@dataclass(frozen=True)
class Nomenclature:
    """The table `nomenclature` and the lists of its build."""

    #: One row for each year and programme of the budget rows, valid against `NOMENCLATURE`.
    table: pd.DataFrame
    #: Programme labels taken from a later year, with the columns `year`, `programme_code`,
    #: `programme_label` and `from_year` (the year that gave the label).
    filled_labels: pd.DataFrame
    #: Mission labels taken from a bill, with the columns `year`, `programme_code`,
    #: `mission_label` and `source_id` (the bill).
    bill_labels: pd.DataFrame
    #: Each label of a year and programme whose files give labels that still differ when
    #: compared, with the columns `year`, `programme_code`, `source_id`, `column`, `label` and
    #: `kept` (true for the label of the table).
    label_differences: pd.DataFrame
    #: Label frame rows with no budget row (they give no table row), with the columns `year`,
    #: `programme_code` and `source_id`.
    frames_without_rows: pd.DataFrame

    def null_counts(self) -> pd.DataFrame:
        """Count the null mission codes and mission labels of each year.

        Returns:
            One row for each year, with the counts in `mission_code` and `mission_label`.
        """
        nulls = self.table[["mission_code", "mission_label"]].isna()
        return nulls.groupby(self.table["year"]).sum()


def build_nomenclature(
    labels: pd.DataFrame,
    budget_rows: pd.DataFrame,
    bills: pd.DataFrame,
    mission_families: pd.DataFrame,
    programme_families: pd.DataFrame,
) -> Nomenclature:
    """Merge the label frames of each year into the table `nomenclature`.

    Args:
        labels: The label frames of the parsers, end to end; a row repeated in the frames of
            one source counts once.
        budget_rows: The budget rows of the same parsers; the build reads `year`,
            `programme_code`, `budget_part`, `stage` and `source_id`. A source with an
            `executed` row in a year is an execution file of that year.
        bills: Mission labels of the bills, as `read_bill` gives them; they fill a null mission
            label of the same year and programme.
        mission_families: `mission_label` and `mission_family`, one row for each mission label.
        programme_families: `year`, `programme_code`, `mission_family` and `source`, one row
            for each year and programme with a null mission label.

    Returns:
        The table and the lists of the build.

    Raises:
        NomenclatureError: If a programme has two budget parts or two mission codes in a year,
            two files of a year give two labels and none is an execution file, a programme
            label stays null, a bill gives two mission labels for a programme, or the family
            files miss a row, repeat a row, have an empty cell or hold a row that matches
            nothing.
    """
    labels = labels.drop_duplicates(ignore_index=True)
    validate_table(labels, "label_frame", schema=LABEL_FRAME, key=LABEL_FRAME_KEY)
    pairs = budget_rows[[*KEY, "budget_part"]].drop_duplicates(ignore_index=True)
    parts = pd.concat([pairs, labels[[*KEY, "budget_part"]]])
    _fail_if({"two budget parts in one year": _repeats(parts, "budget_part")})
    executed = budget_rows.loc[budget_rows["stage"] == "executed", ["year", "source_id"]]
    merged, differences = _merge_years(
        labels, set(zip(executed["year"], executed["source_id"], strict=True))
    )
    table = pairs.merge(merged, on=KEY, how="left")
    table, filled = _fill_programme_labels(table, merged)
    table, from_bills = _fill_mission_labels(table, bills)
    table["mission_family"] = _families(table, mission_families, programme_families)
    table = table[list(NOMENCLATURE.columns)].sort_values(KEY, ignore_index=True)
    without = labels.merge(pairs[KEY], how="left", indicator=True)
    return Nomenclature(
        table=validate_table(table, "nomenclature"),
        filled_labels=filled,
        bill_labels=from_bills,
        label_differences=differences,
        frames_without_rows=without.loc[without["_merge"] == "left_only", [*KEY, "source_id"]],
    )


def read_families(directory: Path = TABLES_DIR) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Read the two reviewed family files.

    Args:
        directory: The folder of `mission_families.csv` and `programme_families.csv`.

    Returns:
        The mission families and the programme families, as text with `year` as int16.
    """
    missions = pd.read_csv(directory / "mission_families.csv", dtype="string")
    programmes = pd.read_csv(directory / "programme_families.csv", dtype="string")
    return missions, programmes.astype({"year": "int16"})


def read_bill(path: Path, source_id: str, year: int) -> pd.DataFrame:
    """Read the mission label of each programme of a bill (PLF records); no amount is read.

    Args:
        path: The `records.json` file of the bill.
        source_id: The manifest id of the bill.
        year: The year of the bill.

    Returns:
        The columns `year`, `programme_code`, `mission_label` and `source_id`, one row a record.
    """
    records = read_records(path, source_id, amount_fields=(), code_fields=("programme",))
    frame = pd.DataFrame(
        {"programme_code": records["programme"], "mission_label": records["mission"]}
    )
    return frame.astype("string").assign(year=year, source_id=source_id).astype({"year": "int16"})


def _merge_years(
    labels: pd.DataFrame, executed: set[tuple[int, str]]
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Keep the first value of each column for each year and programme, execution files first."""
    is_executed = [
        pair in executed for pair in zip(labels["year"], labels["source_id"], strict=True)
    ]
    frame = labels.assign(executed=is_executed)
    frame = frame.sort_values(["executed", "source_id"], ascending=[False, True])
    found = []
    for column in LABEL_COLUMNS:
        given = frame.dropna(subset=[column])
        compared = given[column].map(normalise_label)
        counts = compared.groupby([given["year"], given["programme_code"]]).transform("nunique")
        differ = given[counts > 1]
        found.append(
            differ[[*KEY, "source_id", "executed"]].assign(
                column=column, label=differ[column], kept=~differ.duplicated(KEY)
            )
        )
    differences = pd.concat(found, ignore_index=True)
    with_execution = differences.groupby([*KEY, "column"])["executed"].any()
    _fail_if(
        {
            "two mission codes in one year": _repeats(frame, "mission_code"),
            "two labels in one year and no execution file": _pairs(
                with_execution[~with_execution].index.to_frame()
            ),
        }
    )
    merged = frame.groupby(KEY, sort=False)[[*LABEL_COLUMNS, "mission_code"]].first()
    return merged.reset_index(), differences.drop(columns="executed")


def _fill_programme_labels(
    table: pd.DataFrame, merged: pd.DataFrame
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Fill a null programme label from the nearest later year that gives one."""
    need = table.loc[table["programme_label"].isna(), KEY]
    known = merged.dropna(subset=["programme_label"]).rename(columns={"year": "from_year"})
    later = need.merge(known[["from_year", "programme_code", "programme_label"]])
    later = later[later["from_year"] > later["year"]].sort_values("from_year").drop_duplicates(KEY)
    missing = need.merge(later[KEY], how="left", indicator=True)
    unfilled = _pairs(missing[missing["_merge"] == "left_only"])
    _fail_if({"no file of the year or of a later year gives the programme label": unfilled})
    filled = later.sort_values(KEY, ignore_index=True)
    return _fill(table, filled, "programme_label"), filled


def _fill_mission_labels(
    table: pd.DataFrame, bills: pd.DataFrame
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Fill a null mission label from the bill of the same year that gives the programme."""
    given = bills.dropna(subset=["mission_label"])
    compared = given[KEY].assign(label=given["mission_label"].map(normalise_label))
    _fail_if({"two mission labels in one bill": _repeats(compared, "label")})
    need = table.loc[table["mission_label"].isna(), KEY]
    found = need.merge(given.drop_duplicates(KEY)).sort_values(KEY, ignore_index=True)
    return _fill(table, found, "mission_label"), found


def _families(table: pd.DataFrame, missions: pd.DataFrame, programmes: pd.DataFrame) -> pd.Series:
    """Give the family of each row, and fail on a missing row or a stale row of the files."""
    keys = missions["mission_label"].map(normalise_label, na_action="ignore")
    compared = table["mission_label"].map(normalise_label, na_action="ignore")
    rows = table.loc[compared.isna(), KEY].merge(programmes, how="outer", indicator=True)
    files = {"mission_families.csv": missions, "programme_families.csv": programmes}
    _fail_if(
        {
            "empty cells in": [
                name for name, frame in files.items() if frame.isna().to_numpy().any()
            ],
            "two rows in mission_families.csv for": sorted(set(keys[keys.duplicated()])),
            "no row in mission_families.csv for": sorted(set(compared.dropna()) - set(keys)),
            "rows of mission_families.csv that match no mission label": sorted(
                set(keys) - set(compared.dropna())
            ),
            "two rows in programme_families.csv for": _pairs(
                programmes[programmes.duplicated(KEY)]
            ),
            "null mission label and no row in programme_families.csv for": _pairs(
                rows[rows["_merge"] == "left_only"]
            ),
            "rows of programme_families.csv that match no null mission label": _pairs(
                rows[rows["_merge"] == "right_only"]
            ),
        }
    )
    families = dict(zip(keys, missions["mission_family"], strict=True))
    from_label = compared.map(families).astype("string")
    from_programme = table[KEY].merge(programmes, how="left")["mission_family"]
    return from_label.fillna(from_programme)


def _fill(table: pd.DataFrame, found: pd.DataFrame, column: str) -> pd.DataFrame:
    """Fill the null values of a column of the table from the rows found for them."""
    values = table[KEY].merge(found[[*KEY, column]], how="left")[column]
    return table.assign(**{column: table[column].fillna(values)})


def _repeats(frame: pd.DataFrame, column: str) -> list[str]:
    """Name the years and programmes that hold two values of a column."""
    counts = frame.groupby(KEY)[column].nunique()
    return _pairs(counts[counts > 1].index.to_frame())


def _pairs(frame: pd.DataFrame) -> list[str]:
    """Name the years and programmes of a frame as `year/code`, sorted."""
    return sorted({f"{y}/{c}" for y, c in zip(frame["year"], frame["programme_code"], strict=True)})


def _fail_if(problems: dict[str, list[str]]) -> None:
    """Raise one error that names each problem with items."""
    if found := [f"{name}: {items}" for name, items in problems.items() if items]:
        raise NomenclatureError("; ".join(found))
