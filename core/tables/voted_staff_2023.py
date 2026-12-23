"""Parser of the voted staff records of 2023, one record for each programme and job category.

The source `voted-2023-staff` holds the ETPT of the bill, of the amendments and of the voted
law in three fields. The vote of each record must equal the bill plus the amendments, the rule
that the credits of 2023 follow, so a record where it does not stops the build and the owner
chooses which figure is `voted`.
"""

from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pandas as pd

from core.fetch.adapters import RECORDS_FILE
from core.parse.records import read_records
from core.sources.manifest import Source
from core.tables.build import naming_file
from core.tables.staff_rows import (
    StaffFileError,
    require_fields,
    staff_frame,
    staff_row,
    vote_problem,
)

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


def parse_staff_records(path: Path, source: Source) -> pd.DataFrame:
    """Parse the records export of the voted staff of 2023.

    Args:
        path: The `records.json` file written by the fetcher.
        source: The manifest entry; its year gives the field names and the year of the rows.

    Returns:
        The rows with the columns `year`, `budget_part`, `programme_code`, `stage` and `fte`
        (a `Decimal`), one for each record and stage with a value.

    Raises:
        StaffFileError: If a record has another year, a field is missing, or the bill plus
            the amendments differs from the voted law, or a record has one or two of the three
            values empty, or a part that is not `BG` or `BA`; the message names the source and
            every such record.
        BudgetRowError: If a record has an unknown budget part, or a programme code that is
            not three digits; the message names the source and the record.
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
    require_fields(table, source.id, needed)
    rows: list[dict[str, Any] | None] = []
    problems: list[str] = []
    for number, record in zip(table.index, table.to_dict("records"), strict=True):
        place = f"{source.id}: record {number}"
        where = f"{place} (programme {record[PROGRAMME_FIELD]}, category {record[CATEGORY_FIELD]})"
        if problem := vote_problem(where, *(record[field] for field in fields.values())):
            problems.append(problem)
            continue
        rows.extend(
            staff_row(
                place,
                year,
                stage,
                record[YEAR_FIELD],
                record[PART_FIELD],
                record[PROGRAMME_FIELD],
                record[field],
            )
            for stage, field in fields.items()
        )
    if problems:
        raise StaffFileError("; ".join(problems))
    return staff_frame(rows)


def load_staff(source: Source, paths: Mapping[str, Path]) -> pd.DataFrame:
    """Load the records of a source (`voted-2023-staff`).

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
