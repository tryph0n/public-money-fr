"""The pages of the site: the home page first, then the pages of the menu in order."""

from web.model import Page
from web.pages import a_propos_des_donnees, election_2027, finances_publiques, home, securite

PAGES: tuple[Page, ...] = (
    home.PAGE,
    finances_publiques.PAGE,
    securite.PAGE,
    election_2027.PAGE,
    a_propos_des_donnees.PAGE,
)
