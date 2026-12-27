from web.model import SITE_NAME, Content, Marts, Page, PageLink, Paragraph, Section
from web.pages import (
    a_propos_des_donnees,
    election_2027,
    finances_publiques,
    recettes_et_solde,
    securite,
)

PROJECTS = (finances_publiques, securite, election_2027)


def content(marts: Marts) -> Content:
    return Content(
        blocks=(
            Paragraph(
                "Trois projets de données ouvertes sur l’argent public. "
                "Chacun répond à une question. Le site est en construction : "
                "seule la page « ",
                PageLink(recettes_et_solde.PAGE.title, recettes_et_solde.PAGE.path),
                " » montre des données, les autres pages des projets sont encore vides.",
            ),
        ),
        sections=tuple(
            Section(project.PAGE.title, (project.QUESTION,), path=project.PAGE.path)
            for project in PROJECTS
        ),
        closing=(
            Paragraph(
                "Voir aussi la page « ",
                PageLink(a_propos_des_donnees.PAGE.title, a_propos_des_donnees.PAGE.path),
                " ».",
            ),
        ),
    )


PAGE = Page(
    path="index.html",
    title=SITE_NAME,
    heading=f"{SITE_NAME} de la France",
    content=content,
)
