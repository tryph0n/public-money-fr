"""What the pages on the budget of the State share: its name, its words and a table.

The words are the ones of `docs/wording_rules.md`. The words of a code of the project are here when
a page and its CSV file both write them (`web.file_columns`). The labels are the ones that the marts
of the dataset `finance` publish, so `tests/test_page_recettes_et_solde.py` checks them against the
builders. `tests/test_mission_names.py` checks the names of the missions against the nomenclature.
"""

from collections.abc import Iterable
from typing import Any

import pandas as pd

from web.amounts import billions
from web.model import Break, Column, Row, Table

WORLD = "comptabilité budgétaire de l’État"
FONDS = "Fonds de concours et attribution de produits"
FONDS_EXPLAINED = (
    "fonds de concours et les attributions de produits "
    "(argent versé à l’État pour un usage précis, ou en paiement d’un service)"
)
REFUNDS_EXPLAINED = "l’argent rendu aux contribuables et les impôts annulés"
"""What the « remboursements et dégrèvements d’impôts » are, in the words of a reader."""
PROGRAMME_EXPLAINED = (
    "Un programme regroupe les crédits d’un ministère pour une action ou un ensemble "
    "cohérent d’actions"
)
"""What a programme is, with no full stop (organic law on finance laws, article 7)."""
GENERAL_BUDGET = f"{WORLD}, budget général"
"""The accounting system of a chart that draws the budget général only."""
CREDITS_SOURCES = ("Direction du budget", "DGFiP", "Assemblée nationale")
"""Who publishes the credits and the staff ceilings, voted and executed, by programme."""
SITUATION_SOURCES = ("DGFiP (situations mensuelles budgétaires de l’État)",)
"""Who publishes the revenue, the spending and the balance of the State, by year and by month."""
BREAK = Break(2023)
"""The break of the net amounts: the source then stops taking off the refunds of local taxes."""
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
    "Advances to State services and public bodies": (
        "Prêts et avances à divers services de l’État ou organismes gérant des services publics"
    ),
    "Advances to local authorities": (
        "Avances aux collectivités territoriales et aux collectivités régies par les articles "
        "73, 74 et 76 de la Constitution"
    ),
    "Advances to public broadcasting": "Avances à l’audiovisuel public",
    "Advances to social security bodies": "Avances aux organismes de sécurité sociale",
    "Agricultural and rural development": "Développement agricole et rural",
    "Agriculture": "Agriculture, alimentation, forêt et affaires rurales",
    "Air traffic control and operations": "Contrôle et exploitation aériens",
    "Apprenticeship funding": (
        "Financement national du développement et de la modernisation de l’apprentissage"
    ),
    "Clean vehicle fund advances": "Avances au fonds d’aide à l’acquisition de véhicules propres",
    "Clean vehicle grants": "Aides à l’acquisition de véhicules propres",
    "Constitutional public authorities": "Pouvoirs publics",
    "Contracted national passenger transport": (
        "Services nationaux de transport conventionnés de voyageurs"
    ),
    "Culture": "Culture",
    "Defence": "Défense",
    "Development aid": "Aide publique au développement",
    "Ecology and sustainable development": "Écologie, développement et mobilité durables",
    "Economic recovery plan 2009": "Plan de relance de l’économie",
    "Economy": "Économie",
    "Energy transition": "Transition énergétique",
    "External action": "Action extérieure de l’État",
    "Forest commitments against climate change": (
        "Engagements en faveur de la forêt dans le cadre de la lutte contre le changement "
        "climatique"
    ),
    "Future investments": "Investir pour la France de 2030",
    "General and territorial administration": "Administration générale et territoriale de l’État",
    "Government action": "Direction de l’action du Gouvernement",
    "Greek debt relief": "Participation de la France au désendettement de la Grèce",
    "Health": "Santé",
    "Health crisis emergency plan": "Plan d’urgence face à la crise sanitaire",
    "Immigration, asylum and integration": "Immigration, asile et intégration",
    "International monetary agreements": "Accords monétaires internationaux",
    "Justice": "Justice",
    "Labour and employment": "Travail, emploi et administration des ministères sociaux",
    "Loans to foreign States": "Prêts à des États étrangers",
    "Loans to individuals and private bodies": (
        "Prêts et avances à des particuliers ou à des organismes privés"
    ),
    "Media, books and cultural industries": "Médias, livre et industries culturelles",
    "Official publications and administrative information": (
        "Publications officielles et information administrative"
    ),
    "Overseas": "Outre-mer",
    "Pensions": "Pensions",
    "Public broadcasting": "Audiovisuel public",
    "Public finance management": "Gestion des finances publiques",
    "Public transformation and civil service": "Transformation et fonction publiques",
    "Radio spectrum": (
        "Gestion et valorisation des ressources tirées de l’utilisation du spectre hertzien, "
        "des systèmes et des infrastructures de télécommunications de l’État"
    ),
    "Recovery plan 2021": "Plan de relance",
    "Relations with local authorities": "Relations avec les collectivités territoriales",
    "Research and higher education": "Recherche et enseignement supérieur",
    "Road traffic and parking control": "Contrôle de la circulation et du stationnement routiers",
    "Rural electrification": (
        "Financement des aides aux collectivités pour l’électrification rurale"
    ),
    "School education": "Enseignement scolaire",
    "Security": "Sécurités",
    "Solidarity and equal opportunities": "Solidarité, insertion et égalité des chances",
    "Special pension schemes": "Régimes sociaux et de retraite",
    "Sport, youth and community life": "Sport, jeunesse et vie associative",
    "State advice and audit": "Conseil et contrôle de l’État",
    "State financial commitments": "Engagements financiers de l’État",
    "State real estate": "Gestion du patrimoine immobilier de l’État",
    "State shareholdings": "Participations financières de l’État",
    "Tax refunds and relief": "Remboursements et dégrèvements",
    "Territorial cohesion and housing": "Cohésion des territoires",
    "Unallocated credits": "Crédits non répartis",
    "Veterans and remembrance": "Anciens combattants, mémoire et liens avec la Nation",
}
"""The name of each mission family, for every page: its latest mission label in the nomenclature,
because a mission changes its name over the years. « Outre-mer » has the capitals of the finance
law, not those of the latest label, and « Plan de relance de l’économie » is the name of the mission
in the finance law of 2010, because the nomenclature gives that family no label."""
FLOW_NAMES = {
    **MISSION_NAMES,
    "Tax refunds and relief": "Remboursements et dégrèvements d’impôts locaux",
}
"""The names of the missions in the flows of the budget, which leave out the refunds of State taxes
that the mission « Remboursements et dégrèvements » also holds."""
NO_FLOW_REASONS = {
    "text_line_missing": (
        "il manque dans le fichier de la source un des montants à montrer, par exemple une "
        "recette ou un prélèvement"
    ),
    "spending_missing": "nous n’avons pas les dépenses exécutées du budget général de cette année",
    "negative_flow": (
        "un des montants est négatif, et une bande ne peut pas montrer un montant négatif"
    ),
    "not_balanced": "les deux côtés devraient être égaux et ne le sont pas",
}
"""Why a year has no flows, for each `reason` of the mart of the flows."""
KIND_NAMES = {"loans_and_advances": "prêts et avances", "guarantees": "garanties"}
"""The programmes whose credits do not measure a service."""
BUDGET_SERIES_NAMES = {
    "had": "Ce que l’État avait",
    "decided": "Budget voté",
    "done": "Dépensé",
}
"""The three amounts of one year that « Vue d’ensemble » compares."""
PLAN_NAMES = {
    "stability_programme": "programme de stabilité",
    "programming_law": "loi de programmation",
    "medium_term_plan": "plan à moyen terme",
}
"""The documents in which the State sets targets for several years."""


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


def compared_totals(rows: pd.DataFrame) -> pd.DataFrame:
    """Return the rows of a file with no answer in `is_marked` for a total that has no sum.

    The mart writes no mark there, and « non » would say that the total is equal to its lines.
    """
    marks = rows["is_marked"].astype(object).where(rows["gap_eur"].notna(), None)
    return rows.assign(is_marked=marks)
