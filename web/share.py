"""What another site shows for a link of a page: a title, a description and the image of the site.

The head of each page declares them in the tags of the Open Graph protocol (https://ogp.me/), which
social networks and chats read. The image is the same on every page; `scripts/build_preview.py`
draws it.
"""

from dataclasses import dataclass

from web import typography
from web.model import Content, Page, Site

SITE_ADDRESS = "https://tryph0n.github.io/public-money-fr/"
"""The address of the site. The tags need it, because they take no relative address."""
IMAGE_FILE = "preview.png"
"""The image, in `web/static/`. The name never changes, because pages of other sites show the image
by its address: a new version keeps it."""
IMAGE_WIDTH, IMAGE_HEIGHT = 1200, 630
"""The size of the image, in pixels."""
IMAGE_TEXT = (
    "Graphique en barres : le budget voté de l’État (contour) et le budget dépensé (barre pleine), "
    "pour chaque année depuis 2013 ; un trait en tirets marque la rupture de 2023, où la mesure "
    "change."
)
"""What the image shows, for a reader who does not see it. It names no last year, so that a new
version of the image leaves it true."""


@dataclass(frozen=True)
class Share:
    """The texts and the image that the head of a page declares, with their French typography.

    The typography is set here because the writer sets it on the text of an element only, and these
    values go in attributes.
    """

    title: str
    description: str
    address: str
    image: str = SITE_ADDRESS + IMAGE_FILE
    image_width: int = IMAGE_WIDTH
    image_height: int = IMAGE_HEIGHT
    image_text: str = typography.french(IMAGE_TEXT)


def share_of(site: Site, page: Page, content: Content) -> Share:
    """Return what a link of the page shows on another site.

    The description is `Page.description`, else the question of the page, which its content or its
    heading holds, else its title, so it is never empty.
    """
    question = content.question.text if content.question else page.heading
    return Share(
        title=typography.french(site.document_title(page)),
        description=typography.french(page.description or question or page.title),
        address=SITE_ADDRESS if page == site.home else SITE_ADDRESS + page.path,
    )
