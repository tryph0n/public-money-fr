from web.model import SITE_NAME, Content, Marts, Page, PageLink, Paragraph, Section
from web.pages import a_propos_des_donnees, election_2027, finances_publiques, projects, securite

PROJECTS = (finances_publiques, securite, election_2027)


def content(marts: Marts) -> Content:
    names = (projects.FINANCES_PUBLIQUES.name, securite.PAGE.title, election_2027.PAGE.title)
    return Content(
        blocks=(
            Paragraph(
                "Trois projets de données ouvertes sur l’argent public. "
                "Chacun répond à une question. "
                f"Le projet « {projects.FINANCES_PUBLIQUES.name} » montre ses données : ce que le "
                "Parlement vote, ce que l’État dépense et encaisse, ce qu’il possède et doit. "
                f"Les pages « {securite.PAGE.title} » et « {election_2027.PAGE.title} » sont "
                "encore en construction."
            ),
        ),
        sections=tuple(
            Section(name, (module.QUESTION,), path=module.PAGE.path)
            for name, module in zip(names, PROJECTS, strict=True)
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
