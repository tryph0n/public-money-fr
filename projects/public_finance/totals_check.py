"""The check of a total of `legislative_texts` against the sum of its lines.

The table keeps the values as published, also where a total is not the sum of its lines
(`docs/methods.md`, section on `legislative_texts`). A page that shows such a total must mark it
and show the sum of its lines beside it. This module is the one check: the page "Recettes et
solde", the three-way comparison and the list of inconsistencies read its result, so that two
copies cannot disagree.

A line that the file does not give is not zero: when a text gives a total with fewer lines than
the total has (`Dernière LFR/LFG`, which gives totals only, and the net spending of `LFI` 2015,
whose lines are empty), the sum of the lines is missing and the total is not marked.
"""

from dataclasses import dataclass
from decimal import Decimal

import pandas as pd
import pandera.pandas as pa
from pandera.engines import pandas_engine

#: A total is marked when it differs from the sum of its lines by more than this, in euros. The
#: table rounds each amount to the cent, so a gap of some cents can come from rounding.
TOLERANCE_EUR = Decimal(1)


@dataclass(frozen=True)
class CoveredTotal:
    """A total that the check covers and the lines that make it."""

    label: str
    lines: tuple[str, ...]


#: Labels of `legislative_texts` as published: they use two kinds of apostrophe
#: (`Charges de la dette de l’Etat`, `PSR au profit de l'Union européenne`), so import them, do not
#: type them again. A line is selected by its label and its text, not by its level, because the
#: level of a label differs between texts.
PSR_TOTAL = "Total prélèvements sur recettes"
PSR_LINES = ("PSR au profit des collectivités territoriales", "PSR au profit de l'Union européenne")
SPENDING_TOTAL = "Total dépenses nettes du budget général"
SPENDING_LINES = (
    "Dotation des pouvoirs publics",
    "Dépenses de personnel",
    "Dépenses de fonctionnement",
    "Charges de la dette de l’Etat",
    "Dépenses d’investissement",
    "Dépenses d’intervention",
    "Dépenses d’opérations financières",
)
TAX_TOTAL = "Total recettes fiscales"
TAX_LINES = (
    "Impôt sur le revenu",
    "Impôt sur les sociétés",
    "Taxe intérieure de consommation sur les produits énergétiques",
    "Taxe sur la valeur ajoutée",
    "Autres recettes fiscales",
)
COVERED_TOTALS = (
    CoveredTotal(PSR_TOTAL, PSR_LINES),
    CoveredTotal(SPENDING_TOTAL, SPENDING_LINES),
    CoveredTotal(TAX_TOTAL, TAX_LINES),
)

CHECK_COLUMNS = (
    "year",
    "legislative_text",
    "total_label",
    "total_eur",
    "lines_sum_eur",
    "gap_eur",
    "is_marked",
    "source_id",
)


def euros_column(description: str, *, nullable: bool = False) -> pa.Column:
    """Return the column of an amount in euros, as the shared tables hold it."""
    return pa.Column(pandas_engine.Decimal(18, 2), nullable=nullable, description=description)


def check_totals(texts: pd.DataFrame) -> pd.DataFrame:
    """Compare each covered total with the sum of its lines, for each text and year.

    Args:
        texts: The frame of `legislative_texts`.

    Returns:
        One row for each total that a text gives in a year: the published total, the sum of its
        lines (None when the text gives not all the lines), the total minus that sum, and
        whether the gap is above `TOLERANCE_EUR`. A total with no sum of lines is not marked.
        Sorted by year, text and total.

    Raises:
        ValueError: If two rows give one label for a year and a text, because the sum would
            depend on the row that comes first.
    """
    amounts: dict[tuple[int, str, str], Decimal] = {}
    sources: dict[tuple[int, str, str], str] = {}
    for row in texts.to_dict("records"):
        key = (int(row["year"]), row["legislative_text"], row["line_label"])
        if key in amounts:
            raise ValueError(f"legislative_texts gives several rows for {key}")
        amounts[key] = row["amount_eur"]
        sources[key] = row["source_id"]
    rows = []
    for (year, text, label), total in amounts.items():
        covered = next((c for c in COVERED_TOTALS if c.label == label), None)
        if covered is None:
            continue
        lines = [amounts.get((year, text, line)) for line in covered.lines]
        lines_sum = None
        if None not in lines:
            lines_sum = sum((line for line in lines if line is not None), Decimal(0))
        gap = None if lines_sum is None else total - lines_sum
        rows.append(
            {
                "year": year,
                "legislative_text": text,
                "total_label": label,
                "total_eur": total,
                "lines_sum_eur": lines_sum,
                "gap_eur": gap,
                "is_marked": gap is not None and abs(gap) > TOLERANCE_EUR,
                "source_id": sources[(year, text, label)],
            }
        )
    frame = pd.DataFrame(rows, columns=list(CHECK_COLUMNS))
    return frame.sort_values(["year", "legislative_text", "total_label"]).reset_index(drop=True)
