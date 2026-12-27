"""What the pages on the budget accounting of the State share: its name, its words and a table.

The words are the ones of `docs/wording_rules.md`. The labels are the ones that the marts of the
dataset `finance` publish, so `tests/test_page_recettes_et_solde.py` checks them against the
builders. `tests/test_page_budget_flows.py` checks the names of the missions against the
nomenclature.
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

MISSION_NAMES = {
    "Agriculture": "Agriculture, alimentation, forêt et affaires rurales",
    "Constitutional public authorities": "Pouvoirs publics",
    "Culture": "Culture",
    "Defence": "Défense",
    "Development aid": "Aide publique au développement",
    "Ecology and sustainable development": "Écologie, développement et mobilité durables",
    "Economy": "Économie",
    "External action": "Action extérieure de l’État",
    "Future investments": "Investir pour la France de 2030",
    "General and territorial administration": "Administration générale et territoriale de l’État",
    "Government action": "Direction de l’action du Gouvernement",
    "Health": "Santé",
    "Health crisis emergency plan": "Plan d’urgence face à la crise sanitaire",
    "Immigration, asylum and integration": "Immigration, asile et intégration",
    "Justice": "Justice",
    "Labour and employment": "Travail, emploi et administration des ministères sociaux",
    "Media, books and cultural industries": "Médias, livre et industries culturelles",
    "Overseas": "Outre-mer",
    "Public broadcasting": "Audiovisuel public",
    "Public finance management": "Gestion des finances publiques",
    "Public transformation and civil service": "Transformation et fonction publiques",
    "Recovery plan 2021": "Plan de relance",
    "Relations with local authorities": "Relations avec les collectivités territoriales",
    "Research and higher education": "Recherche et enseignement supérieur",
    "School education": "Enseignement scolaire",
    "Security": "Sécurités",
    "Solidarity and equal opportunities": "Solidarité, insertion et égalité des chances",
    "Special pension schemes": "Régimes sociaux et de retraite",
    "Sport, youth and community life": "Sport, jeunesse et vie associative",
    "State advice and audit": "Conseil et contrôle de l’État",
    "State financial commitments": "Engagements financiers de l’État",
    "Tax refunds and relief": "Remboursements et dégrèvements d’impôts locaux",
    "Territorial cohesion and housing": "Cohésion des territoires",
    "Unallocated credits": "Crédits non répartis",
    "Veterans and remembrance": "Anciens combattants, mémoire et liens avec la Nation",
}
"""The name of each mission family of the budget général: its latest mission label in the
nomenclature, because a mission changes its name over the years. Two names differ. The mission
« Remboursements et dégrèvements » also holds the refunds of State taxes, which the net spending
leaves out. « Outre-mer » has the capitals of the finance law, not those of the latest label."""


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
