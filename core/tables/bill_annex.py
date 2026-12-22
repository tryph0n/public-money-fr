"""Parsers of the annex budget (BA) bill files of 2013 to 2015.

Each bill gives the five annex budget programmes (612, 613, 614, 623, 624) with the credits of
title 2 and of the other titles, in AE and in CP, and their totals. The bills of 2013 and 2014
are records datasets (`records.json`); the bill of 2015 is a CSV attachment of the dataset of
its other files, with a preamble (`Gestion;2015`, `Type Budget;Budgets annexes`). The title 2
columns give `T2` and the other titles give `other`, as for the vote of the same years. The
totals are not loaded: each row is checked against the sum of its two columns.

The bill of 2015 also gives the programme labels of the annex budgets through its file of the
nomenclature by destination, so that `nomenclature` gets the five programmes that no other file
of 2015 gives.
"""

from pathlib import Path

import pandas as pd

from core.parse.budget_rows import (
    BudgetRowError,
    annex_records,
    is_empty,
    map_budget_rows,
    non_empty_amount_cells,
)
from core.parse.decoding import read_table_by_line
from core.parse.pivot import expected_year, read_pivot
from core.sources.manifest import Source
from core.tables.voted_2010_2014 import annex_rows, read_voted
from core.tables.voted_annex_2016_2017 import parse_annex_file

#: The part of every row of these files.
PART = "BA"
#: The amount columns of a records dataset, with their credit type.
RECORD_COLUMNS = (
    ("ae_titre_2", "AE"),
    ("ae_autres_titres", "AE"),
    ("cp_titre_2", "CP"),
    ("cp_autres_titres", "CP"),
)
#: The amount columns of the CSV file, with their credit type.
FILE_COLUMNS = (
    ("ae titre 2", "AE"),
    ("ae autres titres", "AE"),
    ("cp titre 2", "CP"),
    ("cp autres titres", "CP"),
)
#: The nomenclature file of 2015 by destination. Its header is on line 1 and its rows give the
#: programmes of every budget part, so only the rows of the annex budgets are read.
NOMENCLATURE_FILE = "PLF 2015 - Nomenclature par destination.csv"
#: The file of the annex budgets of 2015.
FILE_2015 = (
    "PLF 2015 - Dotations des budgets annexes (BA) par mission et titre 2  autres titres.csv"
)
NOMENCLATURE_COLUMNS = ("Phase", "Type de Mission", "Mission", "Code Programme", "Programme")

_COLUMNS_NOTE = (
    "The {kind} give one {unit} for each programme with the credits of title 2 and of the "
    "other titles, in AE and in CP. Each row gives T2 from {t2} and other from {other}; all "
    "are bill. {totals} are not loaded: each row is checked against the sum of its two "
    "columns, and a difference fails. A 0 gives a row of 0 and an empty cell gives no row. "
    "Project choice: the stage amendments stays empty, because no file gives it and a "
    "difference between the vote and the bill is not a figure of the producer. Amounts are as "
    "published."
)
_P613 = (
    'Source limit ({source}): the credits of programme 613 "Soutien aux prestations de '
    'l\'aviation civile" (annex budget "Contrôle et exploitation aériens") are above état C '
    "of the bill for {year}, by {difference} euros in AE and in CP ({file_ae} euros in AE in "
    "the {where} against {bill_ae} in état C, article {article}). They are kept as published; "
    "the cause is not known, so the sums of the {where} are above the article of the bill."
)
_RECORDS = _COLUMNS_NOTE.format(
    kind="records",
    unit="record",
    t2="ae_titre_2 and cp_titre_2",
    other="ae_autres_titres and cp_autres_titres",
    totals="total_ae and total_cp",
)
_CSV = _COLUMNS_NOTE.format(
    kind="files",
    unit="row",
    t2="AE Titre 2 and CP Titre 2",
    other="AE Autres titres and CP Autres titres",
    totals="Total AE and Total CP",
)
#: The change note of each source, for the part that the annex budget files add to it.
CHANGES = {
    "plf-2013-bill-ba": " ".join(
        (
            _RECORDS,
            _P613.format(
                source="Direction du budget, dataset plf-2013-budgets-annexes-par-programme",
                year="2013",
                difference="192,000,000",
                file_ae="1,735,928,902",
                where="dataset",
                bill_ae="1,543,928,902",
                article="47",
            ),
            "Source limit (Direction du budget, dataset plf-2013-budgets-annexes-par-"
            "programme): the columns ae_titre_2 and cp_titre_2 are 0 for programmes 623 and "
            "624, where état C of the bill gives 34,945,716 and 42,730,675 euros of staff "
            "costs, so these programmes have no title 2 amount; the figures stay as published.",
        )
    ),
    "plf-2014-bill-ba": " ".join(
        (
            _RECORDS,
            _P613.format(
                source="Direction du budget, dataset plf-2014-budgets-annexes-ba-par-mission-"
                "et-titre",
                year="2014",
                difference="165,500,000",
                file_ae="1,723,586,511",
                where="dataset",
                bill_ae="1,558,086,511",
                article="45",
            ),
            "Source limit (Direction du budget, dataset plf-2014-budgets-annexes-ba-par-"
            "mission-et-titre): the columns ae_titre_2 and cp_titre_2 are 0 in the five "
            "records, where état C of the bill gives 1,139,250,953, 34,338,079 and 45,031,062 "
            "euros of staff costs for programmes 613, 623 and 624, so the annex budgets have no "
            "title 2 amount; the figures stay as published.",
        )
    ),
    "plf-2015-bill": " ".join(
        (
            "The file of the annex budgets gives the stage bill for the part BA, in the same "
            "way as the files of the other parts.",
            _CSV,
            _P613.format(
                source="Direction du budget, file PLF 2015 - Dotations des budgets annexes "
                "(BA) par mission et titre 2  autres titres.csv",
                year="2015",
                difference="165,840,000",
                file_ae="1,724,032,847",
                where="file",
                bill_ae="1,558,192,847",
                article="33",
            ),
            "Source limit (Direction du budget, file PLF 2015 - Dotations des budgets annexes "
            "(BA) par mission et titre 2  autres titres.csv): the title 2 columns differ a "
            "little from the staff costs of état C: 1,144,890,832 euros against 1,144,828,220 "
            "for programme 613, and 74,771,956 against 75,403,846 for programme 624. The "
            "figures stay as published. The labels of the five programmes come from the file "
            "PLF 2015 - Nomenclature par destination.csv, which gives no amount; the annex "
            "budget file gives no programme label.",
        )
    ),
}


def parse_records(path: Path, source: Source) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Parse the records of a bill dataset of the annex budgets (2013 or 2014).

    Args:
        path: The `records.json` file written by the fetcher.
        source: The manifest entry of the dataset; its year is the year of the bill.

    Returns:
        The rows of `state_budget_lines`, of the stage `bill` and the part `BA`, and the label
        frame, which has the mission label of each programme (the records give no programme
        label and no mission code).

    Raises:
        RecordsError: If a number has an exponent or an amount is not exact (the message names
            the record and the field).
        KeyError: If a field is missing from every record.
        BudgetRowError: If a programme code is empty or not three digits (the message names the
            record), a programme is not of an annex budget, or a record is not its total.
    """
    return annex_rows(
        read_voted(path, source.id),
        source_id=source.id,
        year=expected_year(source),
        stage="bill",
    )


def record_cells(path: Path, source: Source) -> pd.DataFrame:
    """List the non-empty bill cells of a records dataset, one row for each.

    Args:
        path: The `records.json` file.
        source: The manifest entry of the dataset.

    Returns:
        A frame with the columns `budget_part` and `credit_type`.
    """
    table = read_voted(path, source.id)
    text = table[[column for column, _ in RECORD_COLUMNS]].map(
        lambda cell: "" if is_empty(cell) else str(cell)
    )
    return non_empty_amount_cells(text, pd.Series(PART, index=text.index), RECORD_COLUMNS)


def parse_file(path: Path, source: Source) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Parse the annex budget file of a bill (2015).

    Args:
        path: The CSV file, with its preamble.
        source: The manifest entry of the file; its year is the year that the preamble must
            give.

    Returns:
        The rows of `state_budget_lines`, of the stage `bill` and the part `BA`, and an empty
            label frame: the programme and mission labels of the annex budgets come from the
            nomenclature file of the same bill (`parse_nomenclature`), and a second frame with
            the same key would fail the label check.

    Raises:
        PivotError: If the preamble year is not the year of the entry, the budget part is
            unknown, an amount is in scientific notation, or a programme code is not three
            digits (the message names the file and the line).
        BudgetRowError: If the preamble part is not `BA`, a programme is not of an annex
            budget, or a row is not its total (the message names the file and the lines).
        AmountError: If a cell is not an exact amount.
    """
    rows, labels = parse_annex_file(path, source, year=expected_year(source), stage="bill")
    return rows, labels.iloc[0:0]


def file_cells(path: Path, source: Source) -> pd.DataFrame:
    """List the non-empty bill cells of the annex budget file, one row for each.

    Args:
        path: The CSV file.
        source: The manifest entry of the file.

    Returns:
        A frame with the columns `budget_part` and `credit_type`.
    """
    rows = read_pivot(path, expected_year(source)).rows
    return non_empty_amount_cells(rows, pd.Series(PART, index=rows.index), FILE_COLUMNS)


def parse_nomenclature(path: Path, source: Source) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Read the labels of the annex budget programmes of the nomenclature file of the bill.

    The file lists the actions of every budget part, with the programme label and the mission
    label; only the rows of the annex budgets are read, and no amount, so the first frame is
    empty.

    Args:
        path: The file `PLF 2015 - Nomenclature par destination.csv`.
        source: The manifest entry of the file; its year is the year of the `Phase` column.

    Returns:
        An empty frame of `state_budget_lines` rows, and the label frame with the programme
        label and the mission label of each annex budget programme.

    Raises:
        BudgetRowError: If a column is missing (the message names it), a row has another year
            (`Phase`), an unknown budget part, or a programme code that is not three digits
            (the message names the line).
    """
    year = expected_year(source)
    table = read_table_by_line(path, na_values=("",))
    missing = [name for name in NOMENCLATURE_COLUMNS if name not in table.columns]
    if missing:
        raise BudgetRowError(f"{source.id}: no column {missing}")
    annex = annex_records(table, "Type de Mission")
    return map_budget_rows(
        annex.assign(year=annex["Phase"].str.removeprefix("PLF ")),
        year=year,
        source_id=source.id,
        year_column="year",
        programme_column="Code Programme",
        amount_columns={},
        part_column="Type de Mission",
        programme_label_column="Programme",
        mission_label_column="Mission",
        row_name="line",
    )


def no_cells(path: Path, source: Source) -> pd.DataFrame:
    """List the bill cells of a file that gives no amount: none.

    Args:
        path: The file.
        source: The manifest entry of the file.

    Returns:
        An empty frame with the columns `budget_part` and `credit_type`.
    """
    return pd.DataFrame({"budget_part": [], "credit_type": []})
