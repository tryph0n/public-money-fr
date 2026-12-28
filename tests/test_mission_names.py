"""The French names of the missions (`web.state_budget.MISSION_NAMES`) against the nomenclature."""

import pandas as pd

from tests.test_import_boundaries import ROOT
from web.state_budget import MISSION_NAMES
from web.typography import french


def test_each_mission_family_has_a_name_that_is_a_label_of_the_nomenclature() -> None:
    missions = pd.read_csv(ROOT / "core" / "tables" / "mission_families.csv")
    programmes = pd.read_csv(ROOT / "core" / "tables" / "programme_families.csv")
    names = {(family, name.casefold()) for family, name in MISSION_NAMES.items()}
    labels = {(r.mission_family, french(r.mission_label).casefold()) for r in missions.itertuples()}

    assert set(MISSION_NAMES) == {*missions["mission_family"], *programmes["mission_family"]}
    assert {family for family, _ in names - labels} == {"Economic recovery plan 2009"}
