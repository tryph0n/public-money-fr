"""The home page: its title, and what the site has beside its projects.

The template adds the projects and the folders of their pages, from the catalogue and from the
summary of each page (`web.folders`), so a page added to a project shows here with no change.
"""

from web.layout import section_id
from web.model import SITE_NAME, Content, Marts, Page, PageLink, Paragraph, Section
from web.pages import a_propos_des_donnees, election_2027, securite

ABOUT = a_propos_des_donnees.PAGE


def entry(page: Page, subject: str) -> Paragraph:
    """Return the link to a page and its subject, with its state until it reads a mart.

    The entry keeps the id that the section of the page had here before (`Paragraph.id`).
    """
    state = "" if page.marts else "En construction, aucune donnée pour l’instant. "
    return Paragraph(
        PageLink(page.title, page.path), f" {state}{subject}", id=section_id(page.title)
    )


def content(marts: Marts) -> Content:
    rest = Section(
        "Le reste du site",
        (
            entry(
                securite.PAGE,
                "Les moyens que l’État donne à la sécurité, comparés à ses engagements publiés.",
            ),
            entry(
                election_2027.PAGE,
                "Les chiffres avancés par les candidats, comparés aux comptes publiés de la "
                "France.",
            ),
            Paragraph(
                PageLink(ABOUT.title, ABOUT.path),
                " Comment le travail est fait, ses limites, et ",
                PageLink(
                    "les sources des données", ABOUT.path, a_propos_des_donnees.RAW_DATA_HEADING
                ),
                ".",
            ),
        ),
    )
    return Content(sections=(rest,))


PAGE = Page(
    path="index.html",
    title=SITE_NAME,
    heading="L’argent public de la France, question par question",
    content=content,
    description=(
        "Ce que le Parlement vote et ce que l’État dépense, encaisse et doit, année par année, "
        "d’après les données publiées."
    ),
)
