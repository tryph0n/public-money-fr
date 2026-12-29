"""The projects of the site: each one's name and its pages, in the order of its tabs.

`web.catalog` puts these projects in the header, and the home page reads the name of the project,
so a page added to a project shows in its tabs, its numbers and its browser title with no other
change.
"""

from web.model import Project
from web.pages import (
    administrations_publiques,
    budget_execute,
    budget_vote,
    ce_que_l_etat_possede_et_doit,
    depenses,
    ecarts_marquants,
    finances_publiques,
    recettes_et_solde,
)

FINANCES_PUBLIQUES = Project(
    name="Finances publiques",
    pages=(
        finances_publiques.PAGE,
        recettes_et_solde.PAGE,
        depenses.PAGE,
        ce_que_l_etat_possede_et_doit.PAGE,
        administrations_publiques.PAGE,
        budget_vote.PAGE,
        budget_execute.PAGE,
        ecarts_marquants.PAGE,
    ),
)
