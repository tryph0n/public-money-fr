"""The pages of the site and the header that shows them: a new page is one entry here.

The pages of a project are listed in `web.pages.projects`, in the order of its tabs.
"""

from web.model import Site
from web.pages import a_propos_des_donnees, election_2027, home, projects, securite

SITE = Site(
    home=home.PAGE,
    menu=(
        projects.FINANCES_PUBLIQUES,
        securite.PAGE,
        election_2027.PAGE,
        a_propos_des_donnees.PAGE,
    ),
)
