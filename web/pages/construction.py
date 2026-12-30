from web.model import PageLink, Paragraph, Strong
from web.pages import a_propos_des_donnees


def under_construction() -> Paragraph:
    """Returns the paragraph that gives the state of a page that shows no data yet."""
    about = a_propos_des_donnees.PAGE
    return Paragraph(
        Strong("En construction."),
        " Cette page n’affiche pas encore de données. La page « ",
        PageLink(about.title, about.path),
        " » dit d’où viennent les données.",
    )
