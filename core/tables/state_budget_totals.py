"""Check the totals of `state_budget_lines` of 2023 to 2025 against the finance and settlement laws.

The figures of the laws are read by hand and kept in `state_budget_law_figures.csv`, with the
law, the article and the URL of each. A total of the table is compared with its figure within
0.50 euro for each non-empty amount cell summed. The producer rounded a cell in scientific
notation, so a total that includes one is compared with another margin: the most that the rounding
of its scientific cells can lose, half a unit of the last digit that each shows. Within that margin
the total is not comparable; above it, it failed. The cells are found in the raw files, because the
table has no flag for them.

Run `uv run python -m core.tables.state_budget_totals --table <state_budget_lines.parquet>
--raw-dir <raw cache> --lock <lockfile>` to print the result table.
"""

import argparse
import csv
import io
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import NamedTuple

import pandas as pd

from core.fetch.lockfile import Lockfile
from core.parse.budget_rows import (
    TOLERANCE_PER_CELL,
    budget_part_of_programme,
    programme_code_of_cell,
)
from core.parse.decoding import detect_delimiter, normalise_line_ends, read_text
from core.parse.numbers import ScientificCell, find_scientific_cells
from core.tables import execution_ba, execution_g5
from core.tables.build import raw_cache_files

FIGURES = Path(__file__).with_name("state_budget_law_figures.csv")
#: The source of each year, whose files hold the executed and the voted amounts.
SOURCE_OF_YEAR = {2023: "execution-2023", 2024: "plrg-2024-execution", 2025: "execution-2025"}
_ANNEX = re.compile(r"^Annexe(?P<annex>[12])-Etat_(?P<credit>AE|CP)-\d{4}\.csv$")
_ANNEX_BUDGET = re.compile(
    r"^(?P<name>BACEA-Dev_AEN|BACEA-Dev_CPN|BAPOIA-Synt_AE|BAPOIA-Synt_CP)-\d{4}\.csv$"
)
_PROGRAMME = re.compile(r"^(\d{3})\s*-\s*")
_TITLE = re.compile(r"^Titre\s+(\d+)\b")


class Total(NamedTuple):
    """One total of the table: year, stage, budget part and credit type."""

    year: int
    stage: str
    budget_part: str
    credit_type: str


@dataclass
class Cells:
    """The amount cells of raw files that belong to the totals."""

    non_empty: Counter[Total] = field(default_factory=Counter, init=False)
    scientific: dict[Total, list[tuple[str, ScientificCell]]] = field(
        default_factory=lambda: defaultdict(list), init=False
    )
    #: Cells in scientific notation that belong to no total of the table.
    elsewhere: list[tuple[str, ScientificCell]] = field(default_factory=list, init=False)


@dataclass(frozen=True)
class Result:
    """The comparison of one total with its figure of the law."""

    total: Total
    figure: Decimal
    law: str
    article: str
    url: str
    table_sum: Decimal
    cells: int
    scientific: tuple[tuple[str, ScientificCell], ...]

    @property
    def difference(self) -> Decimal:
        """The sum of the table less the figure."""
        return self.table_sum - self.figure

    @property
    def tolerance(self) -> Decimal:
        """0.50 euro for each non-empty amount cell summed."""
        return TOLERANCE_PER_CELL * self.cells

    @property
    def margin(self) -> Decimal:
        """The most that the rounding of the scientific cells can lose; 0 if there is none."""
        return sum((rounding_margin(cell.text) for _, cell in self.scientific), Decimal(0))

    @property
    def outcome(self) -> str:
        """`passed`, `not comparable` or `failed`.

        A total with a scientific cell is `not comparable` if the difference is within the
        margin of its rounding, and `failed` above it.
        """
        if self.scientific:
            return "not comparable" if abs(self.difference) <= self.margin else "failed"
        return "passed" if abs(self.difference) <= self.tolerance else "failed"


def rounding_margin(text: str) -> Decimal:
    """Give half a unit of the last digit that a cell in scientific notation shows.

    Args:
        text: The cell, for example `1,37324E+11`.

    Returns:
        The most that the producer lost by rounding it, 500000 for the example.
    """
    number = Decimal(text.strip().replace(",", "."))
    last_digit = number.adjusted() - (len(number.as_tuple().digits) - 1)
    return Decimal("0.5").scaleb(last_digit)


def total_of_cell(name: str, year: int, row: dict[str, str], column: str) -> Total | None:
    """Give the total that an amount cell belongs to.

    Args:
        name: The name of the raw file, for example `Annexe1-Etat_CP-2023.csv`.
        year: The year of the source.
        row: The cells of the line of the cell, by column name.
        column: The column of the cell.

    Returns:
        The total, or None if the file, the column or the row feeds no total of the table (the
        mission file, the revenue file, a memo line, a column that is not voted or executed).
    """
    if annex := _ANNEX.match(name):
        credit = annex["credit"]
        stage = {"LFI": "voted", execution_g5.EXECUTED[credit]: "executed"}.get(column)
        voted_from = execution_g5.VOTED_FROM
        if annex["annex"] == "1":
            part = "BG"
        else:
            try:
                part = budget_part_of_programme(programme_code_of_cell(row["Programme"]))
            except ValueError:
                return None
    elif budget := _ANNEX_BUDGET.match(name):
        credit = execution_ba.CREDIT_OF_FILE[budget["name"]]
        stage = execution_ba.STAGES.get(column)
        voted_from = execution_ba.VOTED_FROM
        if not (_PROGRAMME.match(row["Programme"]) and _TITLE.match(row["Libelle"])):
            return None
        part = "BA"
    else:
        return None
    if stage not in ("voted", "executed"):
        return None
    if stage == "voted" and year < voted_from:
        return None
    return Total(year, stage, part, credit)


def cells_by_total(name: str, year: int, data: bytes) -> Cells:
    """Find the non-empty and the scientific amount cells of a raw file, by total.

    Args:
        name: The name of the raw file.
        year: The year of the source.
        data: The bytes of the file, with the header on line 1.

    Returns:
        The cells of the file. A scientific cell is found by `find_scientific_cells` and given
        to the total of its line and column.
    """
    text = normalise_line_ends(read_text(data))
    lines = list(io.StringIO(text, newline="\n"))
    reader = csv.reader(lines, delimiter=detect_delimiter(lines[0]))
    header: list[str] = []
    owner: dict[tuple[int, int], Total] = {}
    found = Cells()
    previous = 0
    for cells in reader:
        line, previous = previous + 1, reader.line_num
        if line == 1:
            header = cells
            continue
        row = dict(zip(header, cells, strict=False))
        for index, column in enumerate(header[: len(cells)]):
            total = total_of_cell(name, year, row, column)
            if total is not None and cells[index].strip():
                owner[line, index] = total
                found.non_empty[total] += 1
    for cell in find_scientific_cells(data):
        total = owner.get((cell.line, cell.column_index))
        if total is None:
            found.elsewhere.append((name, cell))
        else:
            found.scientific[total].append((name, cell))
    return found


def read_figures(path: Path = FIGURES) -> list[dict[str, str]]:
    """Read the figures of the laws, one dict for each total."""
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def check_totals(table: pd.DataFrame, cells: Cells, figures: list[dict[str, str]]) -> list[Result]:
    """Compare each figure of the laws with the sum of the table.

    Args:
        table: The rows of `state_budget_lines`.
        cells: The cells of the raw files of the years of the figures.
        figures: The figures, as read by `read_figures`.

    Returns:
        One result for each figure, in the order of the figures.
    """
    sums: dict[Total, Decimal] = defaultdict(Decimal)
    kept = table[table["stage"].isin(("voted", "executed"))]
    for year, stage, part, credit, amount in zip(
        kept["year"].astype(int),
        kept["stage"].astype(str),
        kept["budget_part"].astype(str),
        kept["credit_type"].astype(str),
        kept["amount_eur"].astype(str),
        strict=True,
    ):
        sums[Total(year, stage, part, credit)] += Decimal(amount)
    results = []
    for figure in figures:
        total = Total(
            int(figure["year"]), figure["stage"], figure["budget_part"], figure["credit_type"]
        )
        results.append(
            Result(
                total,
                Decimal(figure["amount_eur"]),
                figure["law"],
                figure["article"],
                figure["url"],
                sums[total],
                cells.non_empty[total],
                tuple(cells.scientific.get(total, ())),
            )
        )
    return results


def read_cells(raw_dir: Path, lock: Lockfile, years: list[int]) -> Cells:
    """Read the cells of the cached raw files of the sources of the years.

    Raises:
        MissingRawError: If the lockfile has no entry for the source of a year, or a raw file is
            not in the raw cache.
    """
    found = Cells()
    for year in years:
        for path in raw_cache_files(SOURCE_OF_YEAR[year], lock, raw_dir):
            one = cells_by_total(path.name, year, path.read_bytes())
            found.non_empty.update(one.non_empty)
            for total, listed in one.scientific.items():
                found.scientific[total].extend(listed)
            found.elsewhere.extend(one.elsewhere)
    return found


def run_check(table: pd.DataFrame, raw_dir: Path, lock: Lockfile) -> tuple[list[Result], Cells]:
    """Compare the table with the figures of the laws and read the cells of the raw files.

    Args:
        table: The rows of `state_budget_lines`.
        raw_dir: The raw cache.
        lock: The lockfile of the raw cache.

    Returns:
        The result of each figure, and the cells read.
    """
    figures = read_figures()
    cells = read_cells(raw_dir, lock, sorted(SOURCE_OF_YEAR))
    return check_totals(table, cells, figures), cells


def main(argv: list[str] | None = None) -> int:
    """Print the result table; the exit code is 1 if a total failed."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--table", type=Path, required=True, help="state_budget_lines.parquet")
    parser.add_argument("--raw-dir", type=Path, required=True, help="the raw cache")
    parser.add_argument("--lock", type=Path, required=True, help="the lockfile of the raw cache")
    args = parser.parse_args(argv)
    results, cells = run_check(pd.read_parquet(args.table), args.raw_dir, Lockfile.load(args.lock))
    print("year stage part credit figure table_sum difference cells tolerance margin result")
    for r in results:
        print(
            *r.total, r.figure, r.table_sum, r.difference, r.cells, r.tolerance, r.margin, r.outcome
        )
        for name, cell in r.scientific:
            print(f"  {name} line {cell.line} column {cell.column}: {cell.text}")
    print(f"{len(cells.elsewhere)} cells in scientific notation feed no total:")
    for name, cell in cells.elsewhere:
        print(f"  {name} line {cell.line} column {cell.column}: {cell.text}")
    return 1 if any(r.outcome == "failed" for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
