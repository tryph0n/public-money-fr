from web.model import PageLink, Paragraph, Strong
from web.pages import a_propos_des_donnees


def under_construction(what_it_will_show: str = "") -> Paragraph:
    """Returns the paragraph that gives the state of a project page that shows no data yet.

    Args:
        what_it_will_show: A sentence on what the page will show, when the project has one.
    """
    about = a_propos_des_donnees.PAGE
    sentence = f" {what_it_will_show}" if what_it_will_show else ""
    return Paragraph(
        Strong("En construction."),
        f" Elle n'affiche pas encore de données.{sentence} La page « ",
        PageLink(about.menu_label, about.path),
        " » dit d'où viennent les données.",
    )
