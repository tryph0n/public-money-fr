"""The pages of the site: the home page first, then the pages of the menu in order."""

from web.model import Page
from web.pages import a_propos_des_donnees, home

PAGES: tuple[Page, ...] = (
    home.PAGE,
    *(project.PAGE for project in home.PROJECTS),
    a_propos_des_donnees.PAGE,
)
