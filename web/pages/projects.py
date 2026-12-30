"""The projects of the site: each one's name and its pages, in the order of its tabs.

`web.catalog` puts these projects in the header, and `web.model.Project` says what else reads this
list, so a page added to a project shows there with no other change.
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
    about=(
        "Ce que le Parlement vote, ce que l’État encaisse et dépense, ce qu’il possède et doit."
    ),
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
