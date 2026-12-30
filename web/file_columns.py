"""The French names of the columns of the CSV files of the site, and of the codes that they hold.

This is the one place of these names. A page gives the rows of its mart with the columns of the
mart, and the build writes the French names (`web.download`), so one thing has one name in all the
files, and a reader joins the files of two pages. The names follow the words of the pages
(`docs/wording_rules.md`). They have no accent and no space, so a formula or a script takes them as
they are, and a name ends with the unit when the values have one (`_eur`, `_pct`, `_etpt`).

A value that is a code of the project is written in words (`FileColumn.words`). The ids of the
sources, the published codes (`BG`, a programme code, `S13`) and the labels of the sources stay as
the mart gives them, except the three budgets of `TEXT_NAMES`, two of which are acronyms.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from web.state_budget import (
    BUDGET_SERIES_NAMES,
    FLOW_NAMES,
    KIND_NAMES,
    MISSION_NAMES,
    NO_FLOW_REASONS,
    PLAN_NAMES,
    TEXT_NAMES,
)
from web.voted_executed import BASIS_NAMES, NO_VALUE_REASONS


@dataclass(frozen=True)
class FileColumn:
    """A column of a CSV file.

    Attributes:
        name: Its French name.
        words: What the file writes for each code that the mart holds in this column; None when the
            values stay as they are. The build stops on a code that has no words.
    """

    name: str
    words: Mapping[Any, str] | None = None


INDICATORS = {
    "gross_debt": "dette publique",
    "net_debt": "dette publique nette",
    "net_lending": "solde public",
    "net_primary_expenditure_growth": "croissance de la dépense primaire nette",
    "net_primary_expenditure_growth_council": (
        "croissance de la dépense primaire nette recommandée par le Conseil de l’Union européenne"
    ),
}
UNITS = {"eur": "euros", "pct": "%", "pct_gdp": "% du PIB"}
SECTORS = {
    **{code: code for code in ("S13", "S1311", "S1313", "S1314")},
    "state": "État",
    "odac": "organismes divers d’administration centrale (ODAC)",
}
"""The published codes of national accounts stay, and the two parts of `S1311` have no such code."""
BALANCE_SHEET = {
    "assets": "actif",
    "liabilities": "passif",
    "net_position": "situation nette",
}
BASES = {"budget": "fichier budgétaire", **BASIS_NAMES}
PLAN_TESTS = {2: "budget voté", 3: "exécution"}
FLOW_KINDS = {
    "tax_revenue": "impôts et taxes",
    "non_tax_revenue": "recettes non fiscales",
    "fonds_de_concours": "fonds de concours et attributions de produits",
    "budget_balance": "solde budgétaire de l’État",
    "special_accounts_balance": "solde des comptes spéciaux",
    "annex_budgets_balance": "solde des budgets annexes",
    "mission_family": "mission",
    "levy_on_revenue": "prélèvement sur les recettes",
}
FLOW_ENDS = {
    **FLOW_NAMES,
    **{
        label: label
        for label in (
            "Budget général",
            "PSR au profit de l'Union européenne",
            "PSR au profit des collectivités territoriales",
            "Solde budgétaire",
            "Solde des Budgets annexes",
            "Solde des comptes spéciaux",
        )
    },
}
"""Where a flow goes: a mission, whose family the mart names in English, or a line of the source,
whose label stays. The labels are listed, so a mission with no French name stops the build."""
STAFF_REASONS = {
    "no_voted_no_executed": "Ni emplois votés ni ETPT exécutés : il n’y a rien à comparer.",
    "no_voted_part": (
        "Les fichiers utilisés ici ne donnent pas les emplois votés de cette partie du budget "
        "cette année-là : l’écart n’est pas calculable."
    ),
    "no_voted_row": (
        "Le fichier de la loi de finances ne donne pas le nombre d’emplois votés de ce programme : "
        "l’écart n’est pas calculable."
    ),
    "no_executed_part": (
        "Les fichiers utilisés ici ne donnent pas les ETPT exécutés de cette partie du budget "
        "cette année-là : l’écart n’est pas calculable."
    ),
    "no_executed_row": (
        "Le fichier de l’exécution ne donne pas le nombre d’ETPT exécutés de ce programme : "
        "l’écart n’est pas calculable."
    ),
    "voted_zero": (
        "Le nombre d’emplois votés est nul : l’écart en ETPT se calcule, l’écart en pourcentage ne "
        "se calcule pas."
    ),
}
REVENUE_REASONS = {
    "forecast_not_in_file": (
        "Le fichier donne un budget voté de zéro pour cette ligne, que nous ne lisons pas comme "
        "une prévision : l’écart n’est pas calculable."
    ),
    "lines_differ_from_total": (
        "Les lignes de ce texte ne retombent pas sur leur total publié, donc au moins un montant "
        "publié est faux : l’écart n’est pas calculable."
    ),
}
REVENUE_LINE_REASONS = {
    "fonds_de_concours_total_only": (
        "La source donne le budget voté des fonds de concours sur une autre ligne que leur "
        "encaissé : seuls leurs totaux se comparent."
    ),
    "line_18_voted_not_in_file": (
        "La source donne un budget voté de zéro à la ligne 18 (autres remboursements et "
        "dégrèvements d’impôts d’État), et le budget voté du total des recettes fiscales est donc "
        "plus haut que celui de la loi de finances : l’écart n’est pas calculable."
    ),
}
PLAN_REASONS = {
    "no_voted_value": (
        "Aucun article liminaire ne donne le solde voté de ce budget : l’écart n’est pas "
        "calculable."
    ),
    "debt_is_a_stock": (
        "La dette d’une année contient les déficits de toutes les années d’avant : son écart au "
        "plan ne mesure pas le budget que la loi vote."
    ),
    "no_outturn": (
        "La source ne donne pas encore de valeur observée pour cette année : l’écart n’est pas "
        "calculable."
    ),
    "not_in_tables": (
        "Aucune table du site n’a de valeur à comparer pour cet indicateur : l’écart n’est pas "
        "calculable."
    ),
}

COLUMNS = {
    "year": FileColumn("annee"),
    "month": FileColumn("mois"),
    "budget_part": FileColumn("partie"),
    "mission_family": FileColumn("mission", MISSION_NAMES),
    "programme_code": FileColumn("programme"),
    "programme_label": FileColumn("libelle_programme"),
    "line_label": FileColumn("ligne"),
    "legislative_text": FileColumn("budget_de_la_ligne", TEXT_NAMES),
    "voted_eur": FileColumn("budget_vote_eur"),
    "executed_eur": FileColumn("budget_execute_eur"),
    "gap_eur": FileColumn("ecart_eur"),
    "gap_pct": FileColumn("ecart_pct"),
    "total_eur": FileColumn("total_publie_eur"),
    "lines_sum_eur": FileColumn("somme_des_lignes_eur"),
    "is_marked": FileColumn("total_different_de_ses_lignes"),
    "indicator": FileColumn("indicateur", INDICATORS),
    "unit": FileColumn("unite", UNITS),
    "document": FileColumn("document"),
    "document_date": FileColumn("date_du_document"),
    "reference": FileColumn("emplacement_dans_le_document"),
    "source_id": FileColumn("identifiant_de_la_source"),
}
"""The columns that mean one thing in every mart, by their name in the marts."""

COLUMNS_OF_TABLE = {
    "spending_voted_executed_programme": {
        "voted": FileColumn("budget_vote_eur"),
        "executed": FileColumn("budget_execute_eur"),
        "no_gap_reason": FileColumn("raison_sans_ecart", NO_VALUE_REASONS),
        "voted_basis": FileColumn("base_vote", BASES),
        "executed_basis": FileColumn("base_execute", BASES),
        "amending_laws": FileColumn("rectifications_en_cours_d_annee_eur"),
        "carried_over": FileColumn("reports_eur"),
        "regulatory_moves": FileColumn("mouvements_reglementaires_eur"),
        "funds_attached": FileColumn("fonds_de_concours_eur"),
        "opened": FileColumn("credits_ouverts_eur"),
        "missing": FileColumn("manque_eur"),
    },
    "staff_voted_executed": {
        "voted": FileColumn("emplois_votes_etpt"),
        "executed": FileColumn("etpt_executes"),
        "gap_fte": FileColumn("ecart_etpt"),
        "no_gap_reason": FileColumn("raison_sans_ecart", STAFF_REASONS),
    },
    "highlights": {
        "rule": FileColumn("liste"),
        "first_year": FileColumn("premiere_annee"),
        "last_year": FileColumn("derniere_annee"),
        "figures_year": FileColumn("annee_des_chiffres"),
        "programme_kind": FileColumn("mention", KIND_NAMES),
        "gap_gdp_points": FileColumn("ecart_points_pib"),
        "funds_attached_eur": FileColumn("fonds_de_concours_eur"),
        "gap_without_funds_eur": FileColumn("ecart_sans_fonds_eur"),
        "gap_without_funds_pct": FileColumn("ecart_sans_fonds_pct"),
        "commitment_deviation_points": FileColumn("regle_a_points_pib"),
        "stable_balance_gap_points": FileColumn("regle_b_points_pib"),
        "growth_error_points": FileColumn("regle_c_points_croissance"),
        "total_gap_eur": FileColumn("total_moins_somme_des_lignes_eur"),
        "source_ids": FileColumn("identifiants_des_sources"),
    },
    "state_budget_three_way": {
        "series": FileColumn("serie", BUDGET_SERIES_NAMES),
        "amount_eur": FileColumn("montant_eur"),
        "lines_sum_eur": FileColumn("montant_avec_somme_des_lignes_eur"),
        "gap_eur": FileColumn("total_moins_somme_des_lignes_eur"),
    },
    "legislative_totals_check": {
        "total_label": FileColumn("ligne"),
        "gap_eur": FileColumn("total_moins_somme_des_lignes_eur"),
    },
    "revenue_vote_execution": {
        "no_gap_reason": FileColumn("raison_sans_ecart", REVENUE_REASONS),
    },
    "revenue_sections_vote_execution": {
        "hierarchy_level": FileColumn("niveau_de_la_ligne"),
        "category": FileColumn("categorie"),
        "line_code": FileColumn("code_de_la_ligne"),
        "collected_eur": FileColumn("budget_execute_eur"),
        "no_gap_reason": FileColumn("raison_sans_ecart", REVENUE_LINE_REASONS),
    },
    "budget_balance_years": {
        "voted_eur": FileColumn("solde_vote_eur"),
        "executed_eur": FileColumn("solde_execute_eur"),
    },
    "budget_balance_months": {
        "balance_from_january_eur": FileColumn("solde_depuis_janvier_eur"),
        "balance_of_month_eur": FileColumn("solde_du_mois_eur"),
    },
    "budget_flows": {
        "from_label": FileColumn("origine"),
        "to_label": FileColumn("destination", FLOW_ENDS),
        "flow_kind": FileColumn("nature", FLOW_KINDS),
        "amount_eur": FileColumn("montant_eur"),
        "reason": FileColumn("raison_sans_flux", NO_FLOW_REASONS),
        "gap_eur": FileColumn("entrees_moins_sorties_eur"),
    },
    "state_balance_totals": {
        "section": FileColumn("partie_du_bilan", BALANCE_SHEET),
        "amount_eur": FileColumn("montant_eur"),
    },
    "state_negotiable_debt": {"amount_eur": FileColumn("dette_negociable_eur")},
    "state_debt_interest": {"amount_eur": FileColumn("charge_de_la_dette_eur")},
    "long_term_rate_monthly": {"rate_pct": FileColumn("taux_de_marche_pct")},
    "general_government": {
        "sector": FileColumn("secteur", SECTORS),
        "value": FileColumn("valeur"),
        "is_forecast": FileColumn("prevision"),
    },
    "debt_arithmetic": {
        "interest_rate": FileColumn("taux_apparent_de_la_dette_fraction"),
        "gdp_growth": FileColumn("croissance_du_pib_prix_compris_fraction"),
        "previous_debt_ratio": FileColumn("dette_de_l_annee_precedente_pct_pib"),
        "debt_ratio": FileColumn("dette_publique_pct_pib"),
        "primary_balance": FileColumn("solde_primaire_pct_pib"),
        "stable_primary_balance": FileColumn("solde_primaire_qui_stabiliserait_la_dette_pct_pib"),
        "gap": FileColumn("regle_b_points_pib"),
        "stock_flow_adjustment": FileColumn("ajustement_stock_flux_points_pib"),
    },
    "commitment_deviations": {
        "test": FileColumn("plan_compare_a", PLAN_TESTS),
        "target_year": FileColumn("annee"),
        "commitment_type": FileColumn("type_de_plan", PLAN_NAMES),
        "planned_value": FileColumn("valeur_prevue"),
        "planned_source_id": FileColumn("identifiant_de_la_source_du_plan"),
        "compared_value": FileColumn("valeur_comparee"),
        "compared_source_id": FileColumn("identifiant_de_la_source_comparee"),
        "outturn_release_date": FileColumn("date_de_publication_de_l_execution"),
        "deviation": FileColumn("regle_a_points_pib"),
        "no_deviation_reason": FileColumn("raison_sans_ecart", PLAN_REASONS),
    },
    "budget_growth_forecasts": {
        "forecast_growth": FileColumn("croissance_prevue_pct"),
        "realised_growth": FileColumn("croissance_observee_pct"),
        "growth_error": FileColumn("regle_c_points_croissance"),
    },
}
"""The other columns, by mart: their name in the marts is too general for one meaning (`voted`,
`amount_eur`), or their codes are those of one mart. An entry here wins over `COLUMNS`."""


def file_column(tables: Iterable[str], column: str) -> FileColumn | None:
    """Return the French name of a column of the marts of a file, or None when it has none.

    Args:
        tables: The names of the marts that the rows of the file come from.
        column: The name of the column in its mart.
    """
    for table in tables:
        if column in COLUMNS_OF_TABLE.get(table, {}):
            return COLUMNS_OF_TABLE[table][column]
    return COLUMNS.get(column)
