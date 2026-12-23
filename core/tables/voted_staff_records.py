"""Parser of the voted staff records of 2011, 2012, 2013 and 2014.

The records give one row for each programme, action and job category.

The datasets of the Direction du budget on data.economie.gouv.fr hold the ETPT of the bill, of
the amendments and of the voted law in three fields, in two families of names (`etp*` in 2011
to 2013, `etpt_*` in 2014). The records have no year field and no budget field, so the year
comes from the manifest entry (`source.last_year`) and the budget part from the layout of the
source (`FILES`), which a new year of the same shape extends. The vote of each record must
equal the bill plus the amendments, so a record where it does not stops the build: it shows an
error of the portal. The records of 2013 hold two such errors: `FILES` gives their layout a
correction (`core.tables.voted_staff_corrections`) that runs between the read step and the rows
step, and the totals of the producer's files that the corrected sums must equal.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

from core.fetch.adapters import RECORDS_FILE
from core.parse.records import read_records
from core.sources.manifest import Source
from core.tables import voted_staff_corrections as corrections
from core.tables.build import naming_file
from core.tables.staff_rows import (
    StaffFileError,
    require_fields,
    staff_frame,
    staff_row,
    vote_problem,
)

PROGRAMME_FIELD = "programme"
MISSION_FIELD = "mission"
ACTION_FIELD = "action"
CATEGORY_FIELD = "categorie_d_emploi"
#: A record with no programme is a total when its mission starts with this word.
TOTAL_PREFIX = "Total"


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

    #: The year of the source; `parse_staff_records` refuses a manifest entry of another year.
    year: int
    #: The id of the dataset on data.economie.gouv.fr, named in the limits of the note.
    dataset: str
    family: FieldFamily
    #: `BG` or `BA`, read in the title or the description of the dataset.
    part: str
    #: Where the unit is proved, for the change note.
    unit: str
    #: A limit or an error of the source, with the correction that the project chose if any,
    #: for the change note.
    limit: str = ""
    #: The change note of the stages, when the fields do not give them as they are.
    stages: str = ""
    #: Corrects the records between the read step and the rows step.
    correction: corrections.Correction | None = None
    #: The totals of the producer's file that the sums of the rows must equal.
    totals: corrections.StageTotals | None = None
    #: Why the field of the previous year is not loaded, for the change note.
    previous_reason: str = "because each year is read from its own dataset"


def _ceiling_unit(dataset: str, year: int, part: str, ceiling: int, article: str) -> str:
    return (
        f"Source limit (Direction du budget, dataset {dataset}): the title of the dataset says "
        f"ETP, not ETPT. It is loaded as ETPT because the sum of {ETP.voted} equals the "
        f"ceiling of authorised jobs of the {part} in the finance law of {year}, {ceiling:,} "
        f"ETPT, which the law states in ETPT (article {article}, the text adopted by the "
        "parliament)."
    )


_ETPT_UNIT = "Unit: the title of the dataset and the names of the fields say ETPT."
_LAW_2011 = "86 of the text adopted by the Senate on 15 December 2010"
_LAW_2012 = "69 of the text adopted by the Assemblée nationale on 21 December 2011"
#: The ids of the datasets, as the manifest gives them (the last two are cut by the portal).
_D2011 = "loi-de-finances-initiale-2011-emplois-temps-plein"
_D2012_BG = "lfi-2012-dotation-bg-en-etp-par-programme"
_D2012_BA = "lfi-2012-dotation-ba-en-etp-par-programme"
_D2014_BG = "lfi-2014-dotation-en-etpt-par-programme-du-budget-general-de-la-loi-de-finances-"
_D2014_BA = "lfi-2014-dotation-en-etpt-par-programme-des-budgets-annexes-de-la-loi-de-finance"
_D2013_BG = "lfi-2013-dotation-bg-en-etp-par-programme"
_D2013_BA = "lfi-2013-dotation-ba-en-etp-par-programme"
_D2013_BG_MINISTRY = "lfi-2013-dotation-bg-en-etp-par-ministere"
_D2013_BA_MINISTRY = "lfi-2013-dotation-ba-en-etp-par-ministere"
_BG_2013 = corrections.GENERAL_BUDGET_2013
_BA_2013 = corrections.ANNEX_BUDGETS_2013
_PLF_2012 = "projet-de-loi-de-finances-pour-2012-plf-2012-donnees-des-annexes-projet-annuel-d"


def _unit_2013(dataset: str, part: str, voted: int, later_year: int) -> str:
    return (
        f"Source limit (Direction du budget, dataset {dataset}): the title of the dataset says "
        f"ETP, not ETPT. It is loaded as ETPT because the voted total of the {part}, {voted:,}, "
        f"is the sum of the column ETPT PLF of the attachment of the dataset {_PLF_2012} for "
        f"2013, and the field etpt_lf_2013 of the records of 2014 sums to {later_year:,}."
    )


_PREVIOUS_2010 = (
    "because 2010 has no dataset of its own and the field leaves out staff that the law counts: "
    "it sums to 1,995,676 ETPT, against 2,007,291 in article 39 of the finance law for 2010 "
    "(-11,615, with a tolerance of 568). Programmes 185 and 209 are 0 on every record, but the "
    "budget report of the Senate gives them 1,236 and 2,667 ETPT. Programmes 139, 140 and 230 "
    "are 1,252, 6,171 and 274 ETPT below the bill for 2010; the probable cause is that the "
    "field leaves out the trainee posts that were removed in September 2010 and still count "
    "for eight months, but no source found states it"
)
_PREVIOUS_2011_ANNEX = (
    "because the field differs from the law (12,097 ETPT, against 12,118 in article 86 of the "
    "finance law for 2011), and state_budget_lines reads the credits of 2011 from their own file"
)
_NO_ANNEX_2011 = (
    f" Source gap (Direction du budget, dataset {_D2011}): the dataset gives the general "
    "budget only, and no staff file of the annex budgets of 2011 is on the open portals, so the "
    "table has no annex budget row for 2011."
)


def _totals_text(totals: corrections.StageTotals) -> str:
    return f"bill {totals.bill:,}, amendments {totals.amendments:,}, voted {totals.voted:,}"


_BG_2013_STAGES = (
    "the field {bill} gives bill, {amendments} gives amendments, and voted is computed as "
    "{bill} plus {amendments}; the field {voted} is not loaded."
)
_BG_2013_ERROR = (
    f" Source error (Direction du budget, dataset {_D2013_BG}): the field etplf of the records "
    "is ten times the voted total; it sums to 19,030,610 on the programme records, against "
    f"{_BG_2013.voted:,} in the file 'LFI 2013 Dotation BG en ETP par Ministère .csv' of the "
    f"Direction du budget by ministry (dataset {_D2013_BG_MINISTRY}), which gives the right "
    "totals. Project "
    "choice: the voted amount is the bill plus the amendments, as for 2023; this correction is a "
    "choice of the project, not a correction by the producer. The build stops if a sum of the "
    f"table differs from the totals of that file ({_totals_text(_BG_2013)})."
)
_BA_2013_ERROR = (
    f" Source error (Direction du budget, dataset {_D2013_BA}): the portal read the dot between "
    "thousands as a decimal point, so each value of 1,000 or more has a fractional part (3.016 "
    "for 3,016), and the field etplf sums to 1,589.281 on the programme records. The records "
    f"by ministry of the Direction du budget (dataset {_D2013_BA_MINISTRY}) give the right "
    f"total, {_BA_2013.voted:,}. Project choice: each value with a fractional part is multiplied "
    "by 1,000; this correction is a choice of the project, not a correction by the producer. "
    "The build stops if a sum of the table differs from the totals of those records "
    f"({_totals_text(_BA_2013)})."
)

FILES: dict[str, RecordsFile] = {
    "voted-2011-staff": RecordsFile(
        2011,
        _D2011,
        ETP,
        "BG",
        _ceiling_unit(_D2011, 2011, "general budget", 1_962_343, _LAW_2011),
        _NO_ANNEX_2011,
        previous_reason=_PREVIOUS_2010,
    ),
    "voted-2012-staff-bg": RecordsFile(
        2012,
        _D2012_BG,
        ETP,
        "BG",
        _ceiling_unit(_D2012_BG, 2012, "general budget", 1_922_505, _LAW_2012),
    ),
    "voted-2012-staff-ba": RecordsFile(
        2012,
        _D2012_BA,
        ETP,
        "BA",
        _ceiling_unit(_D2012_BA, 2012, "annex budgets", 11_985, _LAW_2012),
        previous_reason=_PREVIOUS_2011_ANNEX,
    ),
    "voted-2013-staff-bg": RecordsFile(
        2013,
        _D2013_BG,
        ETP,
        "BG",
        _unit_2013(_D2013_BG, "general budget", _BG_2013.voted, 1_903_051),
        _BG_2013_ERROR,
        _BG_2013_STAGES,
        corrections.voted_from_bill_and_amendments,
        corrections.GENERAL_BUDGET_2013,
    ),
    "voted-2013-staff-ba": RecordsFile(
        2013,
        _D2013_BA,
        ETP,
        "BA",
        _unit_2013(_D2013_BA, "annex budgets", _BA_2013.voted, 11_860),
        _BA_2013_ERROR,
        correction=corrections.thousands_read_as_decimals,
        totals=corrections.ANNEX_BUDGETS_2013,
    ),
    "voted-2014-staff-bg": RecordsFile(2014, _D2014_BG, ETPT, "BG", _ETPT_UNIT),
    "voted-2014-staff-ba": RecordsFile(2014, _D2014_BA, ETPT, "BA", _ETPT_UNIT),
}

_STAGES = "the field {bill} gives bill, {amendments} gives amendments and {voted} gives voted."
_VOTE_CHECK = (
    " In every record the bill plus the amendments equals the voted law, which the build "
    "checks: a record that differs stops the build."
)
_CHANGES = (
    "Project choices: {stages} The field {previous}, the previous year, is not loaded, "
    "{previous_reason}. The records give one row for each programme, "
    "action and job category, so they are summed by programme for each stage, and the mission, "
    "the action and the job category are not loaded, because the table is by programme. The "
    "records with no programme are totals and are not loaded, because a sum would count them "
    "twice.{check} {unit}{limit}"
)


def changes(source_id: str) -> str:
    """Give the change note of a source of voted staff records.

    Args:
        source_id: The manifest id, a key of `FILES`.
    """
    layout = FILES[source_id]
    fields = layout.family.stage_fields()
    return _CHANGES.format(
        stages=(layout.stages or _STAGES).format(**fields),
        check="" if layout.stages else _VOTE_CHECK,
        previous=layout.family.previous.format(previous=layout.year - 1),
        previous_reason=layout.previous_reason,
        unit=layout.unit,
        limit=layout.limit,
    )


def _value(cell: Any) -> Any:
    """Give `None` for a cell that the records leave empty."""
    return None if pd.isna(cell) else cell


def read_staff_records(path: Path, source: Source) -> pd.DataFrame:
    """Read the records of a source of `FILES` as a table and apply the correction of its layout.

    Args:
        path: The `records.json` file written by the fetcher.
        source: The manifest entry, a key of `FILES`.

    Returns:
        One row for each record, with the fields as published, corrected if the layout has a
        correction.

    Raises:
        StaffFileError: If a field is missing or the manifest year is not that of the layout.
        RecordsError: If a number has an exponent or is not exact.
    """
    layout = FILES[source.id]
    if source.last_year != layout.year:
        raise StaffFileError(
            f"{source.id}: year {source.last_year}, the layout is of {layout.year}"
        )
    fields = layout.family.stage_fields()
    table = read_records(
        path,
        source.id,
        amount_fields=list(fields.values()),
        code_fields=(PROGRAMME_FIELD, ACTION_FIELD, CATEGORY_FIELD),
    )
    require_fields(table, source.id, [PROGRAMME_FIELD, MISSION_FIELD, *fields.values()])
    return layout.correction(table, fields) if layout.correction else table


def staff_rows(table: pd.DataFrame, source: Source) -> pd.DataFrame:
    """Give the rows of the records of `read_staff_records`, one for each record and stage.

    Args:
        table: The records, corrected.
        source: The manifest entry, a key of `FILES`; its year gives the year of the rows.

    Returns:
        The rows with the columns `year`, `budget_part`, `programme_code`, `stage` and `fte`
        (a `Decimal`), one for each record and stage with a value.

    Raises:
        StaffFileError: If a record with no programme is not a total, or the bill plus the
            amendments differs from the voted law or one or two of the three values are empty;
            the message names the source and every such record with its programme.
        BudgetRowError: If a record has a programme code that is not three digits; the message
            names the source and the record.
    """
    layout = FILES[source.id]
    fields = layout.family.stage_fields()
    rows: list[dict[str, Any] | None] = []
    problems: list[str] = []
    for number, record in zip(table.index, table.to_dict("records"), strict=True):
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


def parse_staff_records(path: Path, source: Source) -> pd.DataFrame:
    """Parse the records export of the voted staff of a source of `FILES`.

    Args:
        path: The `records.json` file written by the fetcher.
        source: The manifest entry, a key of `FILES`; its year gives the year of the rows.

    Returns:
        The rows of `staff_rows` of the corrected records.

    Raises:
        StaffFileError: As `read_staff_records` and `staff_rows`, and if the layout has totals
            and a sum of the rows differs from one of them; the message gives both numbers.
        BudgetRowError: If a record has a programme code that is not three digits; the message
            names the source and the record.
        RecordsError: If a number has an exponent or is not exact.
    """
    rows = staff_rows(read_staff_records(path, source), source)
    if totals := FILES[source.id].totals:
        corrections.check_totals(rows, source.id, totals)
    return rows


def load_staff(source: Source, paths: Mapping[str, Path]) -> pd.DataFrame:
    """Load the records of a source of `FILES`.

    Args:
        source: The manifest entry.
        paths: The local files of the entry, by file name.

    Returns:
        The rows of `parse_staff_records`.

    Raises:
        BuildError: As `naming_file`, for a file (the message starts with the file name).
    """
    path = paths[RECORDS_FILE]
    with naming_file(path):
        return parse_staff_records(path, source)
