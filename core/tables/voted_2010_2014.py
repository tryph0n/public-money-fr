"""Parsers of the voted 2010 to 2014 records (generation G1) into `state_budget_lines` rows.

Each dataset of data.economie.gouv.fr holds one budget part of one finance law (budget général,
CAS, CCF or annex budgets). The part comes from the dataset and the programme code must agree
with it (rule 2 of the State budget model). The datasets of the budget général, the CAS and the
CCF give the bill (`aeplf`, `cpplf`), the amendments (`aeamt`, `cpamt`) and the vote (`aelf`,
`cplf`), by programme, action and title (by category in 2013). The annex budget datasets give
one record for each programme, with title 2 and other-title amounts of the vote.
The columns of the year before are loaded only from the dataset of 2011, which gives voted 2010.
"""

import re
from pathlib import Path

import pandas as pd

from core.parse.budget_rows import (
    BudgetRowError,
    check_programmes,
    find_year_before_column,
    lines_of,
    map_credit_rows,
)
from core.parse.records import read_records
from core.parse.workbook import is_empty
from core.sources.manifest import Source
from core.tables.annex import (
    ANNEX_FIELDS,
    ANNEX_TOTALS,
    annex_rows,
)

STAGES = {
    "bill": ("aeplf", "cpplf"),
    "amendments": ("aeamt", "cpamt"),
    "voted": ("aelf", "cplf"),
}
VOTED_OF_YEAR_BEFORE_IN = 2011
AMOUNT_FIELDS = (
    *(column for pair in STAGES.values() for column in pair),
    *(f"{kind}_{year}" for kind in ("aelf", "cplf") for year in range(2009, 2014)),
    "cplf_n1",
    *ANNEX_FIELDS,
    *ANNEX_TOTALS,
)
CODE_FIELDS = ("programme", "titre", "categorie")
_ID_YEAR = re.compile(r"voted-(\d{4})-")

CHANGES = (
    "The datasets give one record for each programme, action and title; those of the annex "
    "budgets give one record for each programme. Source limit (Direction du budget, the "
    "datasets of the finance law for 2013, except that of the annex budgets): they give a "
    "category in place of the title. Rows are summed to year, part, programme, title group, "
    "stage and credit type: title 2 gives T2 and the other titles give other; in 2013 the "
    "first digit of the category gives the title and category 0 gives other. aeplf and cpplf "
    "give bill, aeamt and cpamt give amendments, aelf and cplf give voted; each record is "
    "checked against bill plus amendments equal to voted, and a difference fails. The columns "
    "of the year before are loaded only in the dataset of 2011, as voted 2010; in the other "
    "datasets they are not loaded. Source limit (Direction du budget, the dataset of the "
    "general budget of the finance law for 2011): its columns of 2010 give the credits in the "
    "programmes of 2011 and leave out the mission 'Plan de relance de l'économie'. So the voted "
    "amounts of 2010 for the general budget, 378,607,060,452 euros in AE and 375,318,937,490 in "
    "CP, are not those of the finance law for 2010, 380,947,060,452 and 379,420,937,490. Do not "
    "compare them with the executed amounts of 2010. The annex budget datasets give voted "
    "from their title 2 and other-title columns, and each record is checked against its total. "
    "Source gap (Direction du budget, the datasets of this source): the records have no "
    "programme label, so the programme label is empty, and they give the mission as a label, "
    "with no code. Amounts are as published."
)


def entry_year(source: Source) -> int:
    """Give the finance-law year of a manifest entry of the voted records.

    The year is in the id (`voted-2014-bg`) and in the last year of the entry. The entry of
    2011 starts in 2010, which its columns of the year before give; the others give one year.

    Args:
        source: The manifest entry.

    Returns:
        The finance-law year.

    Raises:
        BudgetRowError: If the id gives no year, or the years of the entry are not those of
            the file of that year.
    """
    found = _ID_YEAR.match(source.id)
    if not found:
        raise BudgetRowError(f"{source.id}: no finance-law year in the id")
    year = int(found.group(1))
    first = year - 1 if year == VOTED_OF_YEAR_BEFORE_IN else year
    if (source.first_year, source.last_year) != (first, year):
        raise BudgetRowError(
            f"{source.id}: years {source.first_year} to {source.last_year}, "
            f"expected {first} to {year}"
        )
    return year


def read_voted(path: Path, source_id: str) -> pd.DataFrame:
    """Read the records of a voted dataset (amounts exact, codes as text)."""
    return read_records(path, source_id, amount_fields=AMOUNT_FIELDS, code_fields=CODE_FIELDS)


def previous_year_columns(table: pd.DataFrame, year: int, source_id: str) -> tuple[str, str]:
    """Find the AE and CP columns of the year before, and check that they name the year before.

    Args:
        table: The records read by `read_voted`.
        source_id: Manifest id of the dataset.
        year: The finance-law year of the dataset.

    Returns:
        The AE column (`aelf_<year-1>`) and the CP column (`cplf_<year-1>`, or `cplf_n1` in the
        dataset of 2011).

    Raises:
        BudgetRowError: If a column is missing or twice, or its year is not `year - 1`, because
            a wrong file must not load under another year.
    """
    accepted = ("n1",) if year == VOTED_OF_YEAR_BEFORE_IN else ()
    ae, cp = (
        find_year_before_column(
            table.columns,
            field,
            year,
            separator="_",
            source=source_id,
            error=BudgetRowError,
            other_labels=("n1",),
            accepted_labels=accepted,
        )
        for field in ("aelf", "cplf")
    )
    return ae, cp


def records_off_vote(table: pd.DataFrame) -> list[int]:
    """List the records whose bill plus amendments is not the vote, in AE or in CP.

    Args:
        table: The records read by `read_voted`.

    Returns:
        The record numbers (the index of `table`) that differ; a credit type with an empty cell
        is not compared.
    """
    off = []
    for number, row in zip(table.index.tolist(), table.to_dict("records"), strict=True):
        for bill, amendments, voted in zip(*(STAGES[s] for s in STAGES), strict=True):
            cells = (row[bill], row[amendments], row[voted])
            if not any(is_empty(cell) for cell in cells) and cells[0] + cells[1] != cells[2]:
                off.append(number)
                break
    return off


def map_runs(
    flat: pd.DataFrame,
    runs: list[tuple[int, str, dict[str, tuple[str, str]]]],
    *,
    source_id: str,
    part: str,
    row_name: str,
    **columns: str | None,
) -> dict[tuple[int, str, str, str], tuple[pd.DataFrame, pd.DataFrame]]:
    """Map the records of one budget part once for each year and stage that they give.

    One file can hold the amounts of several years, and the row mapper checks one year per
    call, so each run gets its own year.

    Args:
        flat: The records, with a `programme` column and a `budget_part` column.
        runs: For each run, its year, its stage and its amount columns with their
            `(stage, credit type)`.
        source_id: Manifest id of the dataset.
        part: The budget part of the records.
        row_name: The word that names the index of `flat` in an error (`record` for records
            indexed by their number, `line` for a file indexed by its line).
        **columns: The other column arguments of `map_credit_rows` (title, category and
            label columns).

    Returns:
        For each `(year, stage, part, credit type)`, the rows and the label frame.
    """
    out = {}
    for run_year, stage, amount_columns in runs:
        got = map_credit_rows(
            flat.assign(year=run_year),
            parts=(part,),
            part_column="budget_part",
            amount_columns=amount_columns,
            year=run_year,
            source_id=source_id,
            year_column="year",
            programme_column="programme",
            row_name=row_name,
            **columns,
        )
        out.update({(run_year, stage, *key): value for key, value in got.items()})
    return out


def parse_voted(
    table: pd.DataFrame, *, source_id: str, year: int, part: str
) -> dict[tuple[int, str, str, str], tuple[pd.DataFrame, pd.DataFrame]]:
    """Turn the records of a budget général, CAS or CCF dataset into rows.

    The title group comes from `titre`, or from `categorie` (2013). The rows of a stage and
    a year are summed to programme and title group; an empty amount gives no row and a
    negative amount is kept. The dataset of 2011 also gives voted 2010, from its columns of
    the year before; the other datasets do not load them.

    Args:
        table: The records read by `read_voted`.
        source_id: Manifest id of the dataset.
        year: The finance-law year (`entry_year`).
        part: The budget part of the dataset (`BG`, `CAS` or `CCF`).

    Returns:
        For each `(year, stage, part, credit type)`, the rows of `state_budget_lines` and the
        label frame (mission label from `mission`, no programme label).

    Raises:
        BudgetRowError: If a programme is null, missing or not three digits, or of another
            part (the message names the record), a record has no title or
            category, a title is unknown, the column of the year before is not the year
            before, or a record's bill plus amendments is not its vote.
    """
    previous = previous_year_columns(table, year, source_id)
    off = records_off_vote(table)
    if off:
        raise BudgetRowError(
            f"{source_id}: bill plus amendments differs from the vote in {len(off)} records, "
            f"first records {off[:5]}"
        )
    check_programmes(table, part, source_id, row_name="record")
    title = "titre" if "titre" in table.columns else "categorie"
    if title not in table.columns:
        raise BudgetRowError(f"{source_id}: no field titre or categorie in the records")
    empty = table[title].map(is_empty)
    if empty.any():
        raise BudgetRowError(
            f"{source_id}: record {lines_of(table.index, empty)}: no titre or categorie"
        )
    flat = table.assign(budget_part=part)
    runs = [
        (year, stage, {ae: (stage, "AE"), cp: (stage, "CP")}) for stage, (ae, cp) in STAGES.items()
    ]
    if year == VOTED_OF_YEAR_BEFORE_IN:
        runs.append(
            (year - 1, "voted", {previous[0]: ("voted", "AE"), previous[1]: ("voted", "CP")})
        )
    return map_runs(
        flat,
        runs,
        source_id=source_id,
        part=part,
        row_name="record",
        title_column="titre" if title == "titre" else None,
        category_column="categorie" if title == "categorie" else None,
        mission_label_column="mission",
    )


def parse_voted_annex(
    table: pd.DataFrame, *, source_id: str, year: int
) -> dict[tuple[int, str, str, str], tuple[pd.DataFrame, pd.DataFrame]]:
    """Turn the records of an annex budget dataset into rows (stage `voted`, part `BA`).

    Args:
        table: The records read by `read_voted`.
        source_id: Manifest id of the dataset.
        year: The finance-law year (`entry_year`).

    Returns:
        For each `(year, stage, part, credit type)`, the rows and the label frame (mission
        label from `mission`, no programme label).

    Raises:
        BudgetRowError: As `annex_rows`.
    """
    rows, labels = annex_rows(table, source_id=source_id, year=year, stage="voted")
    return {
        (year, "voted", "BA", credit): (rows[rows["credit_type"] == credit], labels)
        for credit in ("AE", "CP")
    }
