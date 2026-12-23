"""Builder of `state_revenue_lines`: the State revenue by line, year and stage.

Each shape of revenue file has a parser from the table of text to the rows of the table: one
for the 2024 file, which has a level column, and one for the 2023 and 2025 files, which have
none. The load rules are in the docstring of each parser.
"""

import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

import pandas as pd

from core.parse.decoding import read_table_by_line
from core.parse.numbers import (
    SPACES,
    check_euros,
    is_scientific,
    parse_amount,
    scientific_value,
    to_euros,
)
from core.sources.manifest import Source
from core.tables.build import Builder, naming_file

logger = logging.getLogger(__name__)

TABLE = "state_revenue_lines"
DATASET = "core"

SOURCE_2024 = "plrg-2024-execution"
FILE_2024 = "Annexe1-Etat_Recettes.csv"
YEAR_2024 = 2024
SOURCE_2023 = "execution-2023"
FILE_2023 = "Annexe1-Etat_Recettes-2023.csv"
SOURCE_2025 = "execution-2025"
FILE_2025 = "Annexe1-Etat_Recettes 2025.csv"
BUDGET_PART = "BG"

LEVEL_2024 = "Niveau hiérarchique de la ligne"
STAGE_COLUMNS_2024 = {
    "LFI": "voted",
    "LFR/LFG": "amending_laws",
    "Total des recettes**": "collected",
    "Total des recouvrements": "collected_gross",
}

CHANGES_2024 = (
    "Source limit (DGFiP, file Annexe1-Etat_Recettes.csv): the file shows 0 in LFI for the "
    "refunds line (line 18, Autres remboursements et dégrèvements d'impôts d'État; the row at "
    "file line 302, which the file labels as a second (total) of section 17), while the finance "
    "law of 2024 gives -7,791,909,018 euros for it, so the voted tax revenue of the table is "
    "that amount above the law. The same row holds the refunds of line 18 in the collected "
    "column (-8,716,547,654.12 euros) and, because its label starts with 17, its line_code is "
    "17, so a sum of section 17 at hierarchy level 3 by line_code must leave it out. "
    "All rows of Annexe1-Etat_Recettes.csv are loaded, the rows labelled (total) included, "
    "with one row for each amount column that the table holds: LFI gives voted, LFR/LFG gives "
    "amending_laws, Total des recettes** gives collected and Total des recouvrements gives "
    "collected_gross. Total des prévisions is not loaded: it is LFI plus LFR/LFG in every row. "
    "Project choice: collected holds the net amount, the concept of LFI (the notice of the "
    "file says gross revenue minus the refunds and tax reliefs of the State), and the file "
    "fills it at hierarchy levels 3 and 4 only; collected_gross holds Total des recouvrements, "
    "the amount before those refunds and tax reliefs are deducted. Amounts are as published. "
    "The label is the execution line where it is filled, else the forecast line, without "
    "surrounding spaces."
)


@dataclass(frozen=True)
class RevenueShape:
    """The columns and the rules of one revenue file that has no level column."""

    year: int
    source_id: str
    forecast_column: str
    #: Amount column of the file mapped to the stage that it gives.
    stage_columns: Mapping[str, str]
    #: Whether an amount cell that holds only `-` means that the file gives no amount.
    dash_is_gap: bool


SHAPE_2023 = RevenueShape(
    year=2023,
    source_id=SOURCE_2023,
    forecast_column="Ligne_prevision",
    stage_columns={
        "LFI": "voted",
        "LFR": "amending_laws",
        "Total_recouvrement": "collected_gross",
    },
    dash_is_gap=False,
)
SHAPE_2025 = RevenueShape(
    year=2025,
    source_id=SOURCE_2025,
    forecast_column="Ligne_de_prevision",
    stage_columns={"Total_des_recouvrements": "collected_gross"},
    dash_is_gap=True,
)

CHANGES_2023 = (
    "Source gap (DGFiP, file Annexe1-Etat_Recettes-2023.csv): the file has no row for the "
    "refunds line (line 18, Autres remboursements et dégrèvements d'impôts d'État), which the "
    "finance law of 2023 gives at -7,599,510,036 euros, so the voted tax revenue of the table "
    "is that amount above the law. "
    "Source limit (DGFiP, file Annexe1-Etat_Recettes-2023.csv): the producer rounded 5 loaded "
    "amount cells to at most six significant digits and wrote them in scientific notation "
    "(LFI at file lines 322 and 335: -2,6931E+10 and -2,4994E+10; Total_recouvrement at "
    "lines 131, 472 and 524: 1,728E+11, -1,8156E+10 and -2,693E+10); they are loaded with the "
    "digits they show, so a total that holds one is not exact to the euro. "
    "Project choice: LFI gives voted, LFR gives amending_laws and Total_recouvrement gives "
    "collected_gross, because the notice of the file does not say that this column is net of "
    "the refunds and tax reliefs of the State, so its concept is not known to be that of LFI. "
    "Project choice: Total_prevision is not loaded, because the table has no stage for it. "
    "Project choice: the label is the execution line unless it is the text 0, else the "
    "forecast line, without surrounding spaces, because the file gives 0 as the execution "
    "line in 134 rows that hold the voted amounts of a forecast line, and this rule leaves no "
    "label repeated; the one row whose forecast line and execution line are both 0 keeps the "
    "label 0. Source gap (DGFiP, file Annexe1-Etat_Recettes-2023.csv): the file has no level "
    "column, so hierarchy_level is null."
)
CHANGES_2025 = (
    "Source gap (DGFiP, file Annexe1-Etat_Recettes 2025.csv): the producer gives no amount "
    "in the cell at line 175 of the file (it shows - padded with spaces), so the table has no "
    "row for it. "
    "Project choice: Total_des_recouvrements gives collected_gross, because collected holds a "
    "net amount only where the notice says that the column is net, and the notice of the file "
    "says it only of the forecasts and of the total of revenue (Total des recettes), a column "
    "that the file does not hold. Source gap (DGFiP, file Annexe1-Etat_Recettes 2025.csv): "
    "the file has no voted or amending column, so the table has no voted or amending_laws "
    "row for 2025. Source gap (DGFiP, file Annexe1-Etat_Recettes 2025.csv): the file has no "
    "level column, so hierarchy_level is null. The label is the execution line unless it is "
    "the text 0, else the forecast line, without surrounding spaces."
)


def _read_amount(text: str, shape: RevenueShape, where: str) -> Decimal | None:
    """Read one amount cell of a file with no level column, as published.

    `where` is the place of the cell (line and column), named in the error.
    """
    cleaned = text.translate(str.maketrans("", "", SPACES))
    if shape.dash_is_gap and cleaned == "-":
        return None
    if is_scientific(cleaned):
        return scientific_value(cleaned)
    return parse_amount(text, where)


def parse_revenue_shape(table: pd.DataFrame, shape: RevenueShape) -> pd.DataFrame:
    """Turn the table of text of a revenue file with no level column into revenue rows.

    Every row is loaded. `hierarchy_level` is null. `line_label` is `Ligne_d'execution` unless
    it is the text `0`, else the forecast line, with surrounding spaces (non-breaking spaces
    included) removed. `line_code` is the digits before ` - ` at the start of the label, else
    null. `category` is `Categorie` as published and `budget_part` is `BG`. Each column of
    `shape.stage_columns` gives one row for each row of the file; the other amount columns
    are not loaded. An empty cell gives no row, and neither does a cell that holds only `-`
    if `shape.dash_is_gap`. A cell in scientific notation is loaded with the value it shows.

    Args:
        table: The file read as text, indexed by the line of each row in the file
            (`core.parse.decoding.read_table_by_line`).
        shape: The column names, the stage map and the dash rule of the file.

    Returns:
        The rows of `state_revenue_lines`, in the order of the file and then of the stages.

    Raises:
        AmountError: If an amount cell is not an amount (a lone `-` included unless the shape
            allows it) or has more than 2 decimals; the message gives the line and the column.
    """
    execution = table["Ligne_d'execution"].str.strip()
    label = execution.where(execution != "0", table[shape.forecast_column].str.strip())
    base = pd.DataFrame(
        {
            "year": shape.year,
            "budget_part": BUDGET_PART,
            "hierarchy_level": pd.Series(pd.NA, index=table.index, dtype="Int8"),
            "line_label": label,
            "line_code": label.str.extract(r"^([0-9]+) - ", expand=False),
            "category": table["Categorie"],
        }
    )
    return _stack(
        base,
        table,
        shape.stage_columns,
        shape.source_id,
        lambda text, where: _read_amount(text, shape, where),
    )


def _euros(read: Callable[[str, str], Decimal | None], text: str, where: str) -> Decimal | None:
    """Read one cell and check it as euros, so that every error of the cell names its place."""
    amount = read(text, where)
    return None if amount is None else check_euros(amount, where)


def _stack(
    base: pd.DataFrame,
    table: pd.DataFrame,
    stage_columns: Mapping[str, str],
    source_id: str,
    read: Callable[[str, str], Decimal | None],
) -> pd.DataFrame:
    """Make one row for each non-empty amount of each stage column, and set the column types.

    `read` gets the text of a cell and its place (`line N, column 'C'`, the line being the
    index of the table), and returns the amount or None. Each amount is checked as euros with its
    place, then stored with 2 decimals.
    """
    parts = []
    for column, stage in stage_columns.items():
        amounts = pd.Series(
            [
                _euros(read, text, f"line {line}, column {column!r}")
                for line, text in table[column].items()
            ],
            index=table.index,
            dtype=object,
        ).dropna()
        amounts = pd.Series(to_euros(amounts, source_id), index=amounts.index, dtype=object)
        parts.append(
            base.loc[amounts.index].assign(
                stage=stage,
                amount_eur=amounts,
                source_id=source_id,
            )
        )
    rows = pd.concat(parts).sort_index(kind="stable").reset_index(drop=True)
    rows["year"] = rows["year"].astype("int16")
    rows["hierarchy_level"] = rows["hierarchy_level"].astype("Int8")
    for column in ("budget_part", "line_label", "line_code", "category", "stage", "source_id"):
        rows[column] = rows[column].astype("string")
    return rows


def parse_revenue_2024(table: pd.DataFrame, source_id: str = SOURCE_2024) -> pd.DataFrame:
    """Turn the table of text of `Annexe1-Etat_Recettes.csv` (2024) into revenue rows.

    Every row is loaded, the rows labelled `(total)` included. `hierarchy_level` is
    `Niveau hiérarchique de la ligne` as published. `line_label` is `Ligne d'exécution` where
    it is filled, else `Ligne de prévision`, with surrounding spaces (non-breaking spaces
    included) removed. `line_code` is the digits before ` - ` at the start of the label, else
    null. `category` is `Catégorie` as published and `budget_part` is `BG`. Each column of
    `STAGE_COLUMNS_2024` gives one row for each row of the file; `Total des prévisions` is not
    loaded. An empty amount cell gives no row.

    Args:
        table: The file read as text, indexed by the line of each row in the file
            (`core.parse.decoding.read_table_by_line`).
        source_id: Manifest id of the file.

    Returns:
        The rows of `state_revenue_lines`, in the order of the file and then of the stages.

    Raises:
        AmountError: If an amount cell is not an exact amount (a scientific notation or a
            lone `-` included) or has more than 2 decimals; the message gives the line and the
            column.
    """
    execution = table["Ligne d'exécution"].str.strip()
    label = execution.where(execution != "", table["Ligne de prévision"].str.strip())
    base = pd.DataFrame(
        {
            "year": YEAR_2024,
            "budget_part": BUDGET_PART,
            "hierarchy_level": table[LEVEL_2024].astype("int8"),
            "line_label": label,
            "line_code": label.str.extract(r"^([0-9]+) - ", expand=False),
            "category": table["Catégorie"],
        }
    )
    return _stack(base, table, STAGE_COLUMNS_2024, source_id, parse_amount)


def _path(files: Mapping[str, list[Path]], source_id: str, name: str) -> Path:
    return next(path for path in files[source_id] if path.name == name)


def _build(files: Mapping[str, list[Path]], sources: Mapping[str, Source]) -> pd.DataFrame:
    frames = []
    for source_id, name, parse in (
        (SOURCE_2023, FILE_2023, lambda t: parse_revenue_shape(t, SHAPE_2023)),
        (SOURCE_2024, FILE_2024, parse_revenue_2024),
        (SOURCE_2025, FILE_2025, lambda t: parse_revenue_shape(t, SHAPE_2025)),
    ):
        path = _path(files, source_id, name)
        with naming_file(path):
            rows = parse(read_table_by_line(path))
        logger.info("%s: %s gives %d rows", source_id, name, len(rows))
        frames.append(rows)
    return pd.concat(frames, ignore_index=True)


def builders() -> list[Builder]:
    """Return the builders of the shared revenue tables (entry point of the package)."""
    changes = {SOURCE_2023: CHANGES_2023, SOURCE_2024: CHANGES_2024, SOURCE_2025: CHANGES_2025}
    return [
        Builder(TABLE, DATASET, (SOURCE_2023, SOURCE_2024, SOURCE_2025), _build, changes=changes)
    ]
