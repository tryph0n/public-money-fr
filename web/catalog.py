"""The pages of the site and the menu that shows them: a new page is one entry here."""

from web.model import MenuGroup, Site
from web.pages import (
    a_propos_des_donnees,
    administrations_publiques,
    budget_execute,
    budget_vote,
    ce_que_l_etat_possede_et_doit,
    depenses,
    ecarts_marquants,
    election_2027,
    finances_publiques,
    home,
    recettes_et_solde,
    securite,
)

SITE = Site(
    home=home.PAGE,
    menu=(
        MenuGroup(
            # The name of the project, as on the home page.
            heading=finances_publiques.PAGE.title,
            pages=(
                finances_publiques.PAGE,
                depenses.PAGE,
                recettes_et_solde.PAGE,
                budget_vote.PAGE,
                budget_execute.PAGE,
                ce_que_l_etat_possede_et_doit.PAGE,
                administrations_publiques.PAGE,
                ecarts_marquants.PAGE,
            ),
        ),
        securite.PAGE,
        election_2027.PAGE,
        a_propos_des_donnees.PAGE,
    ),
)
