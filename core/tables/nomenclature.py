"""Build the table `nomenclature` from the label frames of the State budget parsers.

`state_budget_lines` has no label column, so each parser returns a label frame next to its
budget rows (docs page "State budget model", rule 1). The build merges the frames of each year
into one row for each year and programme of the budget rows, fills the labels that the rules
allow, and takes `mission_family` from the two reviewed family files of this folder. The
finance laws of 2012 to 2017 give the programme labels that no file of the year gives (for 2015,
none of the next year either). The
mission code of 2011, 2012, 2024 and 2025 comes from four datasets of data.economie.gouv.fr (the
lists of the finance laws of 2011 and 2012, and the bills of 2024 and 2025).
"""

import re
from collections.abc import Collection
from dataclasses import dataclass, fields
from pathlib import Path

import pandas as pd

from core.parse.records import read_records
from core.tables.schemas import LABEL_FRAME, LABEL_FRAME_KEY, NOMENCLATURE
from core.tables.writer import validate_table

TABLES_DIR = Path(__file__).parent
KEY = ["year", "programme_code"]
LABEL_COLUMNS = ("programme_label", "mission_label")
#: The years whose voted amounts use the programmes of the next year, so that a file of the next
#: year gives their programme labels (docs page "State budget model", voted 2010, 2015 and 2023).
NEXT_YEAR_YEARS = (2010, 2015)
REVIEWED_FILES = ("mission_families", "programme_families")
#: The columns of the mission labels and codes that a bill or a mission list gives.
MISSION_FRAME = ("programme_code", "mission_label", "mission_code", "year", "source_id")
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


def squeeze_label(label: str) -> str:
    """Give the form in which the build finds a cut label: the compared form with no white space.

    No-break spaces go too, because a file can write `« Ségur »` where another writes `«Ségur»`.

    Args:
        label: A programme or mission label as published.

    Returns:
        The compared form of the label (`normalise_label`) with all white space removed.
    """
    return "".join(normalise_label(label).split())


@dataclass(frozen=True)
class Nomenclature:
    """The table `nomenclature` and the lists of its build."""

    #: One row for each year and programme of the budget rows, valid against `NOMENCLATURE`.
    table: pd.DataFrame
    #: Programme labels of 2010 and 2015 taken from the next year, with the columns `year`,
    #: `programme_code`, `programme_label`, `from_year` (the year that gave the label) and
    #: `source_id` (the file that gave it).
    filled_labels: pd.DataFrame
    #: Mission labels taken from a bill, with the columns `year`, `programme_code`,
    #: `mission_label` and `source_id` (the bill).
    bill_labels: pd.DataFrame
    #: Each label of a year and programme whose files give labels that still differ when
    #: compared, with the columns `year`, `programme_code`, `source_id`, `column`, `label` and
    #: `kept` (true for the label of the table).
    label_differences: pd.DataFrame
    #: Programme labels taken from the finance law of the year, with the columns `year`,
    #: `programme_code`, `programme_label`, `reference` (the place in the law) and `source_id`.
    law_labels: pd.DataFrame
    #: Labels kept by the rule of the longer label, with the columns `year`, `programme_code`,
    #: `column`, `source_id` and `label` (the kept label, in the text of that file).
    longer_labels: pd.DataFrame
    #: Mission codes taken from a dataset, with the columns `year`, `programme_code`,
    #: `mission_code` and `source_id` (the dataset).
    dataset_codes: pd.DataFrame
    #: Programmes of a year that a dataset covers and whose mission code stays null, with the
    #: columns `year`, `programme_code`, `reason` (`not in the dataset`, `no mission label` or
    #: `mission labels differ`), `mission_label` (of the table) and `dataset_label` (of the
    #: dataset, null where it does not give the programme).
    codes_left_null: pd.DataFrame
    #: Label frame rows with no budget row (they give no table row), with the columns `year`,
    #: `programme_code` and `source_id`.
    frames_without_rows: pd.DataFrame
    #: Programmes with a table row that only a bill gives (no other file of the year has them),
    #: with the columns `year`, `programme_code` and `source_id` (the bill).
    bill_only: pd.DataFrame

    def to_folder(self, directory: Path) -> None:
        """Write the table and each list as a Parquet file named after its field.

        Args:
            directory: The folder to write; it is created if it is missing.
        """
        directory.mkdir(parents=True, exist_ok=True)
        for field in fields(self):
            getattr(self, field.name).to_parquet(directory / f"{field.name}.parquet", index=False)

    @classmethod
    def from_folder(cls, directory: Path) -> "Nomenclature":
        """Read the files that `to_folder` wrote.

        Args:
            directory: The folder of the files.

        Returns:
            The table and the lists.

        Raises:
            FileNotFoundError: If a file is missing.
        """
        return cls(
            **{f.name: pd.read_parquet(directory / f"{f.name}.parquet") for f in fields(cls)}
        )

    def null_counts(self) -> pd.DataFrame:
        """Count the null mission codes and mission labels of each year.

        Returns:
            One row for each year, with the counts in `mission_code` and `mission_label`.
        """
        nulls = self.table[["mission_code", "mission_label"]].isna()
        return nulls.groupby(self.table["year"]).sum()


def drop_bill_labels(labels: pd.DataFrame, bill_sources: Collection[str]) -> pd.DataFrame:
    """Drop the labels of a bill for a programme that another file of the year gives.

    A bill can differ from the finance law and its execution, so it gives `nomenclature` only
    the programmes that no other file of their year gives, and changes no label, code or part
    of a programme that another file gives (docs page "State budget model", rule 1).

    Args:
        labels: The label frames of the State budget parsers, joined.
        bill_sources: The source ids of the bills.

    Returns:
        The label frame rows, without the rows of a bill for a year and programme that the
        frame of another source gives.
    """
    of_bill = labels["source_id"].isin(list(bill_sources))
    others = labels.loc[~of_bill, KEY].drop_duplicates()
    known = labels[KEY].merge(others, how="left", indicator=True)["_merge"].eq("both").to_numpy()
    return labels[~(of_bill.to_numpy() & known)].reset_index(drop=True)


def build_nomenclature(
    labels: pd.DataFrame,
    budget_rows: pd.DataFrame,
    bills: pd.DataFrame,
    mission_codes: pd.DataFrame,
    mission_families: pd.DataFrame,
    programme_families: pd.DataFrame,
    law_labels: pd.DataFrame,
    bill_sources: Collection[str] = (),
) -> Nomenclature:
    """Merge the label frames of each year into the table `nomenclature`.

    Args:
        labels: The label frames of the parsers, end to end; a row repeated in the frames of
            one source counts once.
        budget_rows: The budget rows of the same parsers; the build reads `year`,
            `programme_code`, `budget_part`, `stage` and `source_id`. A source with an
            `executed` row in a year is an execution file of that year.
        bills: Mission labels of the bills, as `bill_missions` gives them; they fill a null
            mission label of the same year and programme.
        mission_codes: Mission codes of the datasets of the years that they cover, as
            `bill_missions` and `read_mission_list` give them, one dataset for each year: a null
            mission code of the table takes the code of the dataset of its year where the dataset
            gives the programme and the mission labels agree.
        mission_families: `mission_label` and `mission_family`, one row for each mission label.
        programme_families: `year`, `programme_code`, `mission_family` and `source`, one row
            for each year and programme with a null mission label.
        law_labels: `year`, `programme_code`, `programme_label`, `reference` and `source_id`,
            as `nomenclature_finance_laws.law_labels` gives them, one row for each year and
            programme that no file of the year labels (for 2010 and 2015, no file of the next
            year either).
        bill_sources: The source ids of the bills of `state_budget_lines`. The rows of `labels`
            of these sources are the programmes that no other file of the year gives
            (`drop_bill_labels` dropped the others), and the build lists them.

    Returns:
        The table and the lists of the build.

    Raises:
        NomenclatureError: If a programme has two budget parts or two mission codes in a year,
            two files of a year give two labels, neither is the start of the other and none is
            an execution file, a programme label stays null (a label of a later year fills
            nothing), a bill gives two mission labels
            for a programme, a dataset gives two mission codes or two mission labels for a
            programme, a label of a finance law matches no row or a file of its year gives it,
            or the reviewed files miss a row, repeat a row, have an empty cell or hold a row
            that matches nothing.
    """
    files = {
        "mission_families.csv": mission_families,
        "programme_families.csv": programme_families,
    }
    _fail_if(
        {"empty cells in": [name for name, frame in files.items() if frame.isna().to_numpy().any()]}
    )
    labels = labels.drop_duplicates(ignore_index=True)
    validate_table(labels, "label_frame", schema=LABEL_FRAME, key=LABEL_FRAME_KEY)
    parts = pd.concat([budget_rows[[*KEY, "budget_part"]], labels[[*KEY, "budget_part"]]])
    _fail_if({"two budget parts in one year": _repeats(parts, "budget_part")})
    executed_rows = budget_rows.loc[budget_rows["stage"] == "executed", ["year", "source_id"]]
    executed = set(zip(executed_rows["year"], executed_rows["source_id"], strict=True))
    merged, differences, longer = _merge_years(labels, executed)
    pairs = _first_files(budget_rows, executed, bill_sources)
    table = pairs.merge(merged, on=KEY, how="left")
    table, filled, from_laws = _fill_programme_labels(table, merged, law_labels)
    table, from_bills = _fill_mission_labels(table, bills)
    table, from_datasets, left_null = _fill_mission_codes(table, mission_codes)
    table["mission_family"] = _families(table, mission_families, programme_families)
    table = table[list(NOMENCLATURE.columns)].sort_values(KEY, ignore_index=True)
    without = labels.merge(pairs[KEY], how="left", indicator=True)
    of_bill = labels.loc[labels["source_id"].isin(list(bill_sources)), [*KEY, "source_id"]]
    return Nomenclature(
        table=validate_table(table, "nomenclature"),
        filled_labels=filled,
        bill_labels=from_bills[[*KEY, "mission_label", "source_id"]],
        dataset_codes=from_datasets,
        codes_left_null=left_null,
        label_differences=differences,
        law_labels=from_laws,
        longer_labels=longer,
        frames_without_rows=without.loc[without["_merge"] == "left_only", [*KEY, "source_id"]],
        bill_only=of_bill.drop_duplicates().merge(pairs[KEY]).reset_index(drop=True),
    )


def read_reviewed_files(directory: Path = TABLES_DIR) -> dict[str, pd.DataFrame]:
    """Read the two reviewed files of the build.

    Args:
        directory: The folder of `mission_families.csv` and `programme_families.csv`.

    Returns:
        Each file as text, with `year` as int16, by the name of its argument of
        `build_nomenclature`.
    """
    files = {
        name: pd.read_csv(directory / f"{name}.csv", dtype="string") for name in REVIEWED_FILES
    }
    return {
        name: frame.astype({"year": "int16"}) if "year" in frame else frame
        for name, frame in files.items()
    }


def bill_missions(labels: pd.DataFrame, source_ids: Collection[str]) -> pd.DataFrame:
    """Give the mission label and code of each programme of the label frames of some bills.

    Args:
        labels: The label frames of the parsers, end to end.
        source_ids: The bills whose label frames give the mission codes of their year.

    Returns:
        The columns of `MISSION_FRAME`, one row for each year, programme and bill.
    """
    rows = labels.loc[labels["source_id"].isin(list(source_ids))]
    return rows[list(MISSION_FRAME)].reset_index(drop=True)


def read_mission_list(path: Path, source_id: str, year: int) -> pd.DataFrame:
    """Read the mission label and code of each programme of a nomenclature list of a finance law.

    Args:
        path: The `records.json` file of the list (`lfi-2011-nomenclature-mission-programme`
            and the list of 2012).
        source_id: The manifest id of the list.
        year: The year of the finance law.

    Returns:
        The same columns as `bill_missions`, one row a record.

    Raises:
        NomenclatureError: If a record gives another year than `year`.
    """
    records = read_records(path, source_id, amount_fields=(), code_fields=("code_de_programme",))
    other = records.loc[records["annee"].astype("string") != str(year), "annee"]
    _fail_if({f"{source_id} gives a year other than {year}": sorted(set(other.astype(str)))})
    return _mission_frame(
        records["code_de_programme"],
        records["mission"],
        records["code_de_mission"],
        source_id,
        year,
    )


def _mission_frame(
    programmes: pd.Series, missions: pd.Series, codes: pd.Series, source_id: str, year: int
) -> pd.DataFrame:
    frame = pd.DataFrame(
        {"programme_code": programmes, "mission_label": missions, "mission_code": codes}
    )
    return frame.astype("string").assign(year=year, source_id=source_id).astype({"year": "int16"})


def _first_files(
    budget_rows: pd.DataFrame, executed: set[tuple[int, str]], bill_sources: Collection[str]
) -> pd.DataFrame:
    """Give the budget part of each year and programme and the file that the table names for it.

    Of the files with a budget row of the programme in the year: an execution file first, a bill
    last, then the first source id.
    """
    rows = budget_rows[[*KEY, "budget_part", "source_id"]].drop_duplicates()
    rank = rows["source_id"].isin(list(bill_sources)).map({True: 2, False: 1})
    rank[_is_executed(rows, executed)] = 0
    ordered = rows.assign(rank=rank).sort_values([*KEY, "rank", "source_id"])
    return ordered.drop_duplicates(KEY).drop(columns="rank").reset_index(drop=True)


def _is_executed(frame: pd.DataFrame, executed: set[tuple[int, str]]) -> list[bool]:
    """Mark the rows of an execution file of their year."""
    return [pair in executed for pair in zip(frame["year"], frame["source_id"], strict=True)]


def _merge_years(
    labels: pd.DataFrame, executed: set[tuple[int, str]]
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Keep one value of each column for each year and programme, with the file that gives it.

    The longer label wins where each label of a year and programme is the start of it (in the
    form of `squeeze_label`); else the first value wins, execution files first.
    """
    frame = labels.assign(executed=_is_executed(labels, executed))
    frame = frame.sort_values(["executed", "source_id"], ascending=[False, True])
    merged = frame[KEY].drop_duplicates()
    merged = merged.merge(_first_values(frame, "mission_code"), on=KEY, how="left")
    found = []
    for column in LABEL_COLUMNS:
        given = frame.dropna(subset=[column])
        squeezed = given[column].map(squeeze_label)
        longer = _is_longer_group(squeezed, [given["year"], given["programme_code"]])
        size = squeezed.str.len().where(longer, 0)
        given = given.assign(longer=longer, size=size).sort_values(
            "size", ascending=False, kind="stable"
        )
        merged = merged.merge(_first_values(given, column), on=KEY, how="left")
        compared = given[column].map(normalise_label)
        counts = compared.groupby([given["year"], given["programme_code"]]).transform("nunique")
        differ = given[counts > 1]
        found.append(
            differ[[*KEY, "source_id", "executed", "longer"]].assign(
                column=column, label=differ[column], kept=~differ.duplicated(KEY)
            )
        )
    differences = pd.concat(found, ignore_index=True)
    chosen = differences.groupby([*KEY, "column"])[["executed", "longer"]].any()
    _fail_if(
        {
            "two mission codes in one year": _repeats(frame, "mission_code"),
            "two labels in one year and no execution file": _pairs(
                chosen[~chosen.any(axis=1)].index.to_frame()
            ),
        }
    )
    won = differences.loc[differences["kept"] & differences["longer"]]
    return (
        merged,
        differences.drop(columns=["executed", "longer"]),
        won[[*KEY, "column", "source_id", "label"]].reset_index(drop=True),
    )


def _first_values(frame: pd.DataFrame, column: str) -> pd.DataFrame:
    """Give the first value of a column for each year and programme, and its source."""
    given = frame.dropna(subset=[column]).drop_duplicates(KEY)
    return given[[*KEY, column, "source_id"]].rename(columns={"source_id": _source_of(column)})


def _source_of(column: str) -> str:
    """Name the column of the table that holds the source of a value column."""
    return f"{column}_source_id"


def _is_longer_group(squeezed: pd.Series, groups: list[pd.Series]) -> pd.Series:
    """Mark the rows of each group whose labels differ and are all starts of the longest one."""
    size = squeezed.str.len()
    longest = squeezed.where(size == size.groupby(groups).transform("max")).groupby(groups)
    starts = [
        long.startswith(short)
        for short, long in zip(squeezed, longest.transform("first"), strict=True)
    ]
    all_starts = pd.Series(starts, index=squeezed.index).groupby(groups).transform("all")
    return all_starts & (squeezed.groupby(groups).transform("nunique") > 1)


def _fill_programme_labels(
    table: pd.DataFrame, merged: pd.DataFrame, laws: pd.DataFrame
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Fill a null programme label from the next year (2010 and 2015 only), else from the law."""
    need = table.loc[table["programme_label"].isna(), KEY]
    known = merged.dropna(subset=["programme_label"])
    known = known.assign(
        from_year=known["year"],
        year=known["year"] - 1,
        source_id=known[_source_of("programme_label")],
    )
    known = known[known["year"].isin(NEXT_YEAR_YEARS)]
    filled = need.merge(known[[*KEY, "programme_label", "from_year", "source_id"]])
    missing = need.merge(filled[KEY], how="left", indicator=True)
    match = missing.loc[missing["_merge"] == "left_only", KEY].merge(
        laws, how="outer", indicator="found"
    )
    unused = match.loc[match["found"] == "right_only", KEY].merge(
        table[KEY], how="left", indicator=True
    )
    _fail_if(
        {
            "labels of a finance law with no budget row": _pairs(
                unused[unused["_merge"] == "left_only"]
            ),
            "labels of a finance law that a file gives": _pairs(unused[unused["_merge"] == "both"]),
            "no file of the year (2010 and 2015: of the next year) and no finance law "
            "gives the programme label": _pairs(match[match["found"] == "left_only"]),
        }
    )
    filled = filled.sort_values(KEY, ignore_index=True)
    from_laws = match.loc[match["found"] == "both", laws.columns].sort_values(
        KEY, ignore_index=True
    )
    table = _fill(_fill(table, filled, "programme_label"), from_laws, "programme_label")
    return table, filled, from_laws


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


def _fill_mission_codes(
    table: pd.DataFrame, datasets: pd.DataFrame
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Fill a null mission code from the dataset of the same year, where the labels agree."""
    given = datasets.dropna(subset=["mission_code"])
    compared = given[KEY].assign(
        label=given["mission_label"].map(normalise_label, na_action="ignore")
    )
    _fail_if(
        {
            "two mission codes in one dataset": _repeats(given, "mission_code"),
            "two mission labels in one dataset": _repeats(compared.dropna(), "label"),
        }
    )
    need = table.loc[
        table["year"].isin(datasets["year"]) & table["mission_code"].isna(),
        [*KEY, "mission_label"],
    ]
    asked = need.merge(
        given.drop_duplicates(KEY)[[*KEY, "mission_label", "mission_code", "source_id"]],
        on=KEY,
        how="left",
        suffixes=("", "_dataset"),
    )
    own = asked["mission_label"].map(normalise_label, na_action="ignore")
    theirs = asked["mission_label_dataset"].map(normalise_label, na_action="ignore")
    agree = (own == theirs).fillna(False).astype(bool)
    reason = pd.Series("mission labels differ", index=asked.index)
    reason[asked["mission_code"].isna()] = "not in the dataset"
    reason[asked["mission_label"].isna() & asked["mission_code"].notna()] = "no mission label"
    left = asked.loc[~agree].assign(reason=reason[~agree])
    left = left.rename(columns={"mission_label_dataset": "dataset_label"})
    found = asked.loc[agree, [*KEY, "mission_code", "source_id"]].reset_index(drop=True)
    return (
        _fill(table, found, "mission_code"),
        found,
        left[[*KEY, "reason", "mission_label", "dataset_label"]].reset_index(drop=True),
    )


def _families(table: pd.DataFrame, missions: pd.DataFrame, programmes: pd.DataFrame) -> pd.Series:
    """Give the family of each row, and fail on a missing row or a stale row of the files."""
    keys = missions["mission_label"].map(normalise_label, na_action="ignore")
    compared = table["mission_label"].map(normalise_label, na_action="ignore")
    rows = table.loc[compared.isna(), KEY].merge(programmes, how="outer", indicator=True)
    _fail_if(
        {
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
    """Fill the null values of a column of the table, and their source, from the rows found."""
    values = table[KEY].merge(found[[*KEY, column, "source_id"]], how="left")
    source = _source_of(column)
    return table.assign(
        **{
            column: table[column].fillna(values[column]),
            source: table[source].fillna(values["source_id"]),
        }
    )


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
