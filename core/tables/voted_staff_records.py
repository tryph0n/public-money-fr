"""Parser of the voted staff records of 2011, 2012 and 2014.

The records give one row for each programme, action and job category.

The datasets of the Direction du budget on data.economie.gouv.fr hold the ETPT of the bill, of
the amendments and of the voted law in three fields, in two families of names (`etp*` in 2011
and 2012, `etpt_*` in 2014). The records have no year field and no budget field, so the year
and the budget part come from the layout of the source (`FILES`), which a new year of the same
shape extends. The vote of each record must equal the bill plus the amendments, so a record
where it does not stops the build: it shows an error of the portal, as in the records of 2013.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

from core.fetch.adapters import RECORDS_FILE
from core.parse.records import read_records
from core.sources.manifest import Source
from core.tables.staff_rows import StaffFileError, staff_frame, staff_row, vote_problem

PROGRAMME_FIELD = "programme"
MISSION_FIELD = "mission"
ACTION_FIELD = "action"
CATEGORY_FIELD = "categorie_d_emploi"
#: A record with no programme is a total when its mission starts with this word.
TOTAL_PREFIX = "Total"
STAGES = ("bill", "amendments", "voted")


@dataclass(frozen=True)
class FieldFamily:
    """The names of the staff fields of one family of datasets."""

    #: The field of each stage, in the order of `STAGES`.
    bill: str
    amendments: str
    voted: str
    #: The field of the previous year, with `{previous}` for that year.
    previous: str

    def stage_fields(self) -> dict[str, str]:
        """Give the field of each stage."""
        return {"bill": self.bill, "amendments": self.amendments, "voted": self.voted}


ETP = FieldFamily("etpplf", "etpamt", "etplf", "etplf_{previous}")
ETPT = FieldFamily("etpt_plf", "etpt_amt", "etpt_lf", "etpt_lf_{previous}")


@dataclass(frozen=True)
class RecordsFile:
    """The layout of one records dataset, and what its change note says about its unit."""

    year: int
    family: FieldFamily
    #: `BG` or `BA`, read in the title or the description of the dataset.
    part: str
    #: Where the unit is proved, for the change note.
    unit: str
    #: A limit of the source that is not a choice of the project, for the change note.
    limit: str = ""


def _ceiling_unit(source_id: str, year: int, part: str, ceiling: int, article: str) -> str:
    return (
        f"Source limit (Direction du budget, source {source_id}): the title of the dataset says "
        f"ETP, not ETPT. It is loaded as ETPT because the sum of {ETP.voted} equals the "
        f"ceiling of authorised jobs of the {part} in the finance law of {year}, {ceiling:,} "
        f"ETPT, which the law states in ETPT (article {article}, the text adopted by the "
        "parliament)."
    )


_ETPT_UNIT = "Unit: the title of the dataset and the names of the fields say ETPT."
_LAW_2011 = "86 of the text adopted by the Senate on 15 December 2010"
_LAW_2012 = "69 of the text adopted by the Assemblée nationale on 21 December 2011"

FILES: dict[str, RecordsFile] = {
    "voted-2011-staff": RecordsFile(
        2011,
        ETP,
        "BG",
        _ceiling_unit("voted-2011-staff", 2011, "general budget", 1_962_343, _LAW_2011),
        " Source limit (Direction du budget, source voted-2011-staff): the dataset gives the "
        "general budget only, and no staff file of the annex budgets of 2011 is on the open "
        "portals, so the table has no annex budget row for 2011.",
    ),
    "voted-2012-staff-bg": RecordsFile(
        2012,
        ETP,
        "BG",
        _ceiling_unit("voted-2012-staff-bg", 2012, "general budget", 1_922_505, _LAW_2012),
    ),
    "voted-2012-staff-ba": RecordsFile(
        2012,
        ETP,
        "BA",
        _ceiling_unit("voted-2012-staff-ba", 2012, "annex budgets", 11_985, _LAW_2012),
    ),
    "voted-2014-staff-bg": RecordsFile(2014, ETPT, "BG", _ETPT_UNIT),
    "voted-2014-staff-ba": RecordsFile(2014, ETPT, "BA", _ETPT_UNIT),
}

_CHANGES = (
    "Project choices: the field {bill} gives bill, {amendments} gives amendments and {voted} "
    "gives voted. The field {previous}, the previous year, is not loaded, because each year is "
    "read from its own dataset. The records give one row for each programme, action and job "
    "category, so they are summed by programme for each stage, and the mission, the action and "
    "the job category are not loaded, because the table is by programme. The records with no "
    "programme are totals and are not loaded, because a sum would count them twice. In every "
    "record the bill plus the amendments equals the voted law, which the build checks: a record "
    "that differs stops the build. {unit}{limit}"
)


def changes(source_id: str) -> str:
    """Give the change note of a source of voted staff records.

    Args:
        source_id: The manifest id, a key of `FILES`.
    """
    layout = FILES[source_id]
    return _CHANGES.format(
        previous=layout.family.previous.format(previous=layout.year - 1),
        unit=layout.unit,
        limit=layout.limit,
        **layout.family.stage_fields(),
    )


def _value(cell: Any) -> Any:
    """Give `None` for a cell that the records leave empty."""
    return None if pd.isna(cell) else cell


def parse_staff_records(path: Path, source: Source) -> pd.DataFrame:
    """Parse the records export of the voted staff of 2011, 2012 or 2014.

    Args:
        path: The `records.json` file written by the fetcher.
        source: The manifest entry, a key of `FILES`; its year gives the year of the rows.

    Returns:
        The rows with the columns `year`, `budget_part`, `programme_code`, `stage` and `fte`
        (a `Decimal`), one for each record and stage with a value.

    Raises:
        StaffFileError: If a field is missing, a record with no programme is not a total, or
            the bill plus the amendments differs from the voted law or a value is empty; the
            message names the source and every such record with its programme.
        RecordsError: If a number has an exponent or is not exact.
    """
    layout = FILES[source.id]
    fields = layout.family.stage_fields()
    table = read_records(
        path,
        source.id,
        amount_fields=list(fields.values()),
        code_fields=(PROGRAMME_FIELD, ACTION_FIELD, CATEGORY_FIELD),
    )
    needed = [PROGRAMME_FIELD, MISSION_FIELD, *fields.values()]
    missing = [name for name in needed if name not in table.columns]
    if missing:
        raise StaffFileError(f"{source.id}: no field {missing} in the records")
    rows: list[dict[str, Any] | None] = []
    problems: list[str] = []
    for number, record in enumerate(table.to_dict("records"), start=1):
        programme = _value(record[PROGRAMME_FIELD])
        where = f"{source.id}: record {number} (programme {programme})"
        if programme is None:
            if not str(_value(record[MISSION_FIELD])).startswith(TOTAL_PREFIX):
                problems.append(f"{where}: no programme and not a total record")
            continue
        amounts = {stage: _value(record[field]) for stage, field in fields.items()}
        if problem := vote_problem(where, *amounts.values()):
            problems.append(problem)
            continue
        rows.extend(
            staff_row(where, source.last_year, stage, source.last_year, layout.part, programme, fte)
            for stage, fte in amounts.items()
        )
    if problems:
        raise StaffFileError("; ".join(problems))
    return staff_frame(rows)


def load_staff(source: Source, paths: Mapping[str, Path]) -> pd.DataFrame:
    """Load the records of a source of `FILES`.

    Args:
        source: The manifest entry.
        paths: The local files of the entry, by file name.

    Returns:
        The rows of `parse_staff_records`.
    """
    return parse_staff_records(paths[RECORDS_FILE], source)
