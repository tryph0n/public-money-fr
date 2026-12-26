from web.model import Content, Marts, Page, PageLink, Paragraph, Section
from web.pages import a_propos_des_donnees, election_2027, finances_publiques, securite

PROJECTS = (finances_publiques, securite, election_2027)


def content(marts: Marts) -> Content:
    return Content(
        blocks=(
            Paragraph(
                "Trois projets de données ouvertes sur l'argent public. "
                "Chacun répond à une question. Le site est en construction : "
                "les pages des projets sont encore vides."
            ),
        ),
        sections=tuple(
            Section(project.PAGE.title, (project.QUESTION,), path=project.PAGE.path)
            for project in PROJECTS
        ),
        closing=(
            Paragraph(
                "Voir aussi la page « ",
                PageLink(a_propos_des_donnees.PAGE.menu_label, a_propos_des_donnees.PAGE.path),
                " ».",
            ),
        ),
    )


PAGE = Page(
    path="index.html",
    menu_label="Accueil",
    title="Argent public",
    heading="Argent public de la France",
    content=content,
)
