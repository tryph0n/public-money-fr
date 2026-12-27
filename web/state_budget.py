"""What the pages on the budget accounting of the State share: its name, its words and a table.

The words are the ones of `docs/wording_rules.md`. The labels are the ones that the marts of the
dataset `finance` publish, so `tests/test_page_recettes_et_solde.py` checks them against the
builders.
"""

from collections.abc import Iterable
from typing import Any

from web.amounts import billions
from web.model import Column, Row, Table

WORLD = "comptabilité budgétaire de l’État"
FONDS = "Fonds de concours et attribution de produits"
FONDS_EXPLAINED = (
    "fonds de concours et les attributions de produits "
    "(argent versé à l’État pour un usage précis, ou en paiement d’un service)"
)
BREAK_YEAR = 2023
TEXT_NAMES = {
    "LFI": "budget voté",
    "Exécution": "budget exécuté",
    "Dernière LFR/LFG": "dernière loi rectificative ou de gestion",
}
TOTAL_NAMES = {
    "Total dépenses nettes du budget général": "dépenses nettes du budget général",
    "Total prélèvements sur recettes": "prélèvements sur les recettes",
    "Total recettes fiscales": "recettes fiscales",
}


def doubtful_totals(rows: Iterable[tuple[str, Any, Any, Any]]) -> Table:
    """Return the table of the totals whose lines do not add up, with the sum of the lines.

    Args:
        rows: For each total, its name, the total as published, the sum of its lines and the gap
            (total minus sum), the three in euros.
    """
    return Table(
        "Total",
        (
            Column("Total publié (Md€)", 2),
            Column("Somme des lignes (Md€)", 2),
            Column("Écart : total moins somme (Md€)", 2),
        ),
        tuple(
            Row(name, (billions(total), billions(lines), billions(gap)))
            for name, total, lines, gap in rows
        ),
        caption="Totaux dont la somme des lignes ne retombe pas sur le total publié",
    )
