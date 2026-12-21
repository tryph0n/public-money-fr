"""Parser of the voted staff records of 2023, one record for each programme and job category.

The source `voted-2023-staff` holds the ETPT of the bill, of the amendments and of the voted
law in three fields. The vote of each record must equal the bill plus the amendments, the rule
that the credits of 2023 follow, so a record where it does not stops the build and the owner
chooses which figure is `voted`.
"""

from collections.abc import Hashable, Mapping
from pathlib import Path
from typing import Any

import pandas as pd

from core.fetch.adapters import RECORDS_FILE
from core.parse.budget_rows import budget_part_of_value
from core.parse.numbers import normalise_code
from core.parse.records import read_records
from core.sources.manifest import Source

YEAR_FIELD = "annee"
PART_FIELD = "budget"
PROGRAMME_FIELD = "code_programme"
CATEGORY_FIELD = "code_categorie_d_emploi"
#: The fields of the stages, with `{year}` for the year of the source.
STAGE_FIELDS = {
    "bill": "etpt_plf_{year}",
    "amendments": "etpt_amendements_{year}",
    "voted": "etpt_lfi_{year}",
}
PARTS = ("BG", "BA")

CHANGES = (
    "Project choices: the field etpt_plf_2023 gives bill, etpt_amendements_2023 gives amendments "
    "and etpt_lfi_2023 gives voted. The records give one row for each programme and job "
    "category, so the categories of a programme are summed for each stage; the codes and "
    "labels of the ministry, the mission and the category, the programme label and the field "
    "extraction_du are not loaded, because the table is by programme. A record with the three "
    "values empty gives no row. In every other record the bill plus the amendments equals the "
    "voted law, which the build checks: a record with one or two values empty, or with a "
    "different sum, stops the build. Unit: the label of the fields says ETPT."
)


class StaffRecordError(ValueError):
    """A record of the voted staff of 2023 breaks a rule of the parser."""


def _vote_problem(
    number: int, record: Mapping[Hashable, Any], fields: Mapping[str, str]
) -> str | None:
    """Describe why the vote of a record cannot be taken as bill plus amendments, if so."""
    bill, amendments, voted = (record[fields[stage]] for stage in STAGE_FIELDS)
    if bill is None and amendments is None and voted is None:
        return None
    where = (
        f"record {number} (programme {record[PROGRAMME_FIELD]}, category {record[CATEGORY_FIELD]})"
    )
    if None in (bill, amendments, voted):
        return (
            f"{where}: bill {bill}, amendments {amendments}, voted {voted}: the check "
            "bill plus amendments equals voted cannot run on an empty value"
        )
    if bill + amendments != voted:
        return f"{where}: bill {bill} plus amendments {amendments} is not voted {voted}"
    return None


def parse_staff_records(path: Path, source: Source) -> pd.DataFrame:
    """Parse the records export of the voted staff of 2023.

    Args:
        path: The `records.json` file written by the fetcher.
        source: The manifest entry; its year gives the field names and the year of the rows.

    Returns:
        The rows with the columns `year`, `budget_part`, `programme_code`, `stage` and `fte`
        (a `Decimal`), one for each record and stage with a value.

    Raises:
        StaffRecordError: If a record has another year, a field is missing, or the bill plus
            the amendments differs from the voted law, or a record has one or two of the three
            values empty; the message names every such record.
        BudgetRowError: If a record has an unknown budget part, or a part that is not `BG` or
            `BA`.
        RecordsError: If a number has an exponent or is not exact.
    """
    year = source.last_year
    fields = {stage: name.format(year=year) for stage, name in STAGE_FIELDS.items()}
    table = read_records(
        path,
        source.id,
        amount_fields=list(fields.values()),
        code_fields=(PROGRAMME_FIELD, CATEGORY_FIELD),
    )
    needed = [YEAR_FIELD, PART_FIELD, PROGRAMME_FIELD, CATEGORY_FIELD, *fields.values()]
    missing = [name for name in needed if name not in table.columns]
    if missing:
        raise StaffRecordError(f"{source.id}: no field {missing} in the records")
    rows: list[dict[str, Any]] = []
    problems: list[str] = []
    for number, record in enumerate(table.to_dict("records"), start=1):
        if normalise_code(str(record[YEAR_FIELD])) != str(year):
            raise StaffRecordError(f"record {number}: year {record[YEAR_FIELD]}, expected {year}")
        if problem := _vote_problem(number, record, fields):
            problems.append(problem)
            continue
        part = budget_part_of_value(record[PART_FIELD])
        if part not in PARTS:
            raise StaffRecordError(f"record {number}: budget part {part}, expected BG or BA")
        rows.extend(
            {
                "year": year,
                "budget_part": part,
                "programme_code": record[PROGRAMME_FIELD],
                "stage": stage,
                "fte": record[field],
            }
            for stage, field in fields.items()
            if record[field] is not None
        )
    if problems:
        raise StaffRecordError("; ".join(problems))
    return pd.DataFrame(rows, columns=["year", "budget_part", "programme_code", "stage", "fte"])


def load_staff(source: Source, paths: Mapping[str, Path]) -> pd.DataFrame:
    """Load the records of a source (`voted-2023-staff`).

    Args:
        source: The manifest entry.
        paths: The local files of the entry, by file name.

    Returns:
        The rows of `parse_staff_records`.
    """
    return parse_staff_records(paths[RECORDS_FILE], source)
