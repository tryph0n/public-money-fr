"""Tests of the section « D’où vient l’argent et où il va » of the page « Recettes et solde »."""

import pandas as pd

from tests.test_import_boundaries import ROOT
from web.state_budget import MISSION_NAMES
from web.typography import french

#: The families of the special accounts and of the annex budgets, which the mart gives as a balance,
#: and a plan of the budget général that ended before its first year.
WITHOUT_FLOW = {
    "Advances to State services and public bodies",
    "Advances to local authorities",
    "Advances to public broadcasting",
    "Advances to social security bodies",
    "Agricultural and rural development",
    "Air traffic control and operations",
    "Apprenticeship funding",
    "Clean vehicle fund advances",
    "Clean vehicle grants",
    "Contracted national passenger transport",
    "Economic recovery plan 2009",
    "Energy transition",
    "Forest commitments against climate change",
    "Greek debt relief",
    "International monetary agreements",
    "Loans to foreign States",
    "Loans to individuals and private bodies",
    "Official publications and administrative information",
    "Pensions",
    "Radio spectrum",
    "Road traffic and parking control",
    "Rural electrification",
    "State real estate",
    "State shareholdings",
}


def test_each_mission_family_with_a_flow_has_a_name_of_the_nomenclature() -> None:
    missions = pd.read_csv(ROOT / "core" / "tables" / "mission_families.csv")
    programmes = pd.read_csv(ROOT / "core" / "tables" / "programme_families.csv")
    names = {(family, name.casefold()) for family, name in MISSION_NAMES.items()}
    labels = {(r.mission_family, french(r.mission_label).casefold()) for r in missions.itertuples()}

    families = {*missions["mission_family"], *programmes["mission_family"]}
    assert families - set(MISSION_NAMES) == WITHOUT_FLOW
    assert {family for family, _ in names - labels} == {"Tax refunds and relief"}
