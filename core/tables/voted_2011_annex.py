"""Parser of the voted 2011 annex budget attachment (generation G1) into `state_budget_lines` rows.

The dataset of the annex budgets of the finance law of 2011 has no record, but one CSV
attachment by annex budget, programme and action, with the AE and CP of the finance law of 2010
(in the nomenclature of 2011), the bill, the amendments and the finance law of 2011. The file
has no title column, so its rows get the title group `unsplit`. The annex budget and the
programme are written on the first row of their group only; the lines `Total <programme>`,
`Total <annex budget>` and `Total` are checks of the rows above them, not rows.
"""

import re
from decimal import Decimal
from pathlib import Path

import pandas as pd

from core.parse.budget_rows import BudgetRowError, is_empty
from core.parse.decoding import read_table, read_text
from core.parse.numbers import parse_amount
from core.tables.annex import check_programmes
from core.tables.voted_2010_2014 import STAGES, map_runs, previous_year_columns

HEADER_LINE = 4
PART = "BA"
TEXT_COLUMNS = {
    "budget annexe": "annexe",
    "libellé": "mission",
    "programme": "programme",
    "libellé programme": "programme_label",
    "action": "action",
    "libellé action": "action_label",
}
_GESTION = re.compile(r"^gestion;(\d{4})(;|$)", re.IGNORECASE)

CHANGES = (
    "The attachment gives one row for each annex budget, programme and action; the annex budget "
    "and the programme of the rows below the first row of a group are those of the group. "
    "Rows are summed to year, programme, title group, stage and credit type. Source gap "
    '(Direction du budget, attachment "Loi de finances initiale 2011,budgets annexes .csv" of '
    "the dataset loi-de-finances-initiale-2011-budgets-annexes): the file has no title column, "
    "so every row gives unsplit and the annex budgets of 2010 and 2011 have no title 2 split. "
    "aeplf and cpplf give bill, aeamt and cpamt give amendments, aelf and cplf "
    "give voted of 2011; the columns of 2010 give voted of 2010 only. The lines Total "
    "<programme>, Total <annex budget> and Total give no row; each is checked against the rows "
    "above it, and a difference fails. The mission label is the label of the annex budget. "
    "Amounts are as published."
)


def read_attachment(path: Path, source_id: str, year: int) -> pd.DataFrame:
    """Read the attachment as a table of text, with plain column names.

    Args:
        path: The CSV attachment (Windows-1252).
        source_id: Manifest id of the entry, named in the errors.
        year: The finance-law year (`entry_year`).

    Returns:
        A table with the columns `annexe`, `mission`, `programme`, `programme_label`, `action`,
        `action_label`, and the amount columns in lower case (`aelf_2010`, `aeplf`).

    Raises:
        BudgetRowError: If the first line is not `GESTION` with the year of the entry.
    """
    first = read_text(path).splitlines()[0]
    found = _GESTION.match(first.strip())
    if not found or int(found.group(1)) != year:
        raise BudgetRowError(f"{source_id}: first line {first!r}, expected GESTION;{year}")
    table = read_table(path, header_line=HEADER_LINE)
    return table.rename(
        columns=lambda name: TEXT_COLUMNS.get(
            name.strip().lower(), name.strip().lower().replace(" ", "_")
        )
    )


def _sum(rows: list[dict[str, str]], column: str) -> Decimal:
    cells = (parse_amount(row[column]) for row in rows)
    return sum((cell for cell in cells if cell is not None), Decimal(0))


def split_rows(table: pd.DataFrame, amounts: list[str], source_id: str) -> pd.DataFrame:
    """Keep the rows of the actions, fill their group cells, and check the `Total` lines.

    Args:
        table: The table of `read_attachment`.
        amounts: The amount columns.
        source_id: Manifest id of the entry, named in the errors.

    Returns:
        The rows of the actions, each with its annex budget, mission label, programme and
        programme label.

    Raises:
        BudgetRowError: If a line is neither an action row nor a `Total` line, a `Total`
            line is not that of the group above it or has no rows above it, a group has no
            `Total` line, a line comes after the grand `Total`, or a total differs from the
            sum of the rows above it. A total with an empty cell is not compared on that cell.
    """
    rows: list[dict[str, str]] = []
    group: dict[str, str] = {}
    totals = {"programme": 0, "annexe": 0}
    open_groups = {"programme": False, "annexe": False}
    closed = False
    for number, record in enumerate(table.to_dict("records"), start=HEADER_LINE + 1):
        cells = {
            str(name): ("" if is_empty(value) else str(value).strip())
            for name, value in record.items()
        }
        label = cells["programme"] or cells["mission"] or cells["annexe"]
        if closed:
            raise BudgetRowError(f"{source_id}: line {number} comes after the Total line")
        if cells["action"]:
            if (cells["annexe"] or cells["programme"]) and open_groups["programme"]:
                raise BudgetRowError(
                    f"{source_id}: programme {group['programme']} has no Total line"
                )
            if cells["annexe"] and open_groups["annexe"]:
                raise BudgetRowError(
                    f"{source_id}: annex budget {group['mission']!r} has no Total line"
                )
            if not (group.get("programme") or cells["programme"]):
                raise BudgetRowError(f"{source_id}: line {number} has no programme")
            if cells["annexe"]:
                group.update(
                    annexe=cells["annexe"],
                    mission=cells["mission"],
                    programme="",
                    programme_label="",
                )
                totals["annexe"] = len(rows)
                open_groups["annexe"] = True
            if cells["programme"]:
                group.update(programme=cells["programme"], programme_label=cells["programme_label"])
                totals["programme"] = len(rows)
                open_groups["programme"] = True
            rows.append(
                {
                    **cells,
                    **{k: group[k] for k in ("annexe", "mission", "programme", "programme_label")},
                }
            )
            continue
        if not label.startswith("Total"):
            raise BudgetRowError(
                f"{source_id}: line {number} is neither an action nor a Total line"
            )
        if cells["programme"]:
            if not open_groups["programme"]:
                raise BudgetRowError(f"{source_id}: line {number} {label!r} has no rows above it")
            expected = f"Total {group.get('programme')}"
            checked = rows[totals["programme"] :]
            open_groups["programme"] = False
        elif cells["mission"]:
            if open_groups["programme"]:
                raise BudgetRowError(
                    f"{source_id}: programme {group['programme']} has no Total line"
                )
            expected = f"Total {group.get('mission')}"
            checked = rows[totals["annexe"] :]
            open_groups["annexe"] = False
        else:
            if open_groups["annexe"]:
                raise BudgetRowError(
                    f"{source_id}: annex budget {group['mission']!r} has no Total line"
                )
            expected, checked = "Total", rows
            closed = True
        if label != expected:
            raise BudgetRowError(f"{source_id}: line {number} {label!r}, expected {expected!r}")
        for column in amounts:
            total = parse_amount(cells[column])
            if total is not None and total != _sum(checked, column):
                raise BudgetRowError(
                    f"{source_id}: {label!r} is {total} in {column}, its rows give "
                    f"{_sum(checked, column)}"
                )
    if not closed:
        raise BudgetRowError(f"{source_id}: the file has no Total line at its end")
    return pd.DataFrame(rows)


def parse_voted_annex_attachment(
    table: pd.DataFrame, *, source_id: str, year: int
) -> dict[tuple[int, str, str, str], tuple[pd.DataFrame, pd.DataFrame]]:
    """Turn the attachment of the annex budgets of the finance law of 2011 into rows.

    Args:
        table: The table of `read_attachment`.
        source_id: Manifest id of the entry.
        year: The finance-law year (`entry_year`), 2011.

    Returns:
        For each `(year, stage, part, credit type)`, the rows of `state_budget_lines` (title
        group `unsplit`) and the label frame (programme label, and the annex budget label as
        mission label). The stages are `bill`, `amendments` and `voted` of 2011, and `voted`
        of 2010.

    Raises:
        BudgetRowError: If the year of the first line is not `year`, a column of the year
            before is not 2010, a programme code does not start with `6`, a line has an
            unknown shape, a total differs from its rows, or an amount is not exact.
    """
    previous = previous_year_columns(table, year, source_id)
    amounts = [name for pair in STAGES.values() for name in pair] + list(previous)
    rows = split_rows(table, amounts, source_id)
    rows["programme"] = rows["programme"].str.strip()
    check_programmes(rows, PART, source_id)
    runs = [
        (year, stage, {ae: (stage, "AE"), cp: (stage, "CP")}) for stage, (ae, cp) in STAGES.items()
    ]
    runs.append((year - 1, "voted", {previous[0]: ("voted", "AE"), previous[1]: ("voted", "CP")}))
    return map_runs(
        rows.assign(budget_part=PART),
        runs,
        source_id=source_id,
        part=PART,
        programme_label_column="programme_label",
        mission_label_column="mission",
    )
