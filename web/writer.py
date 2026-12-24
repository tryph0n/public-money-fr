"""The writer: turns the content of a page (`web.model`) into an HTML file.

The engine escapes every text (`autoescape=True`): a label from an outside source that holds
`<script>` comes out as text. The templates and the style sheet are files of this package, so a
page loads nothing from another host.
"""

import shutil
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from web.model import Block, Code, Link, LinkLine, Note, Page, PageLink, Paragraph

PACKAGE_DIR = Path(__file__).resolve().parent
STATIC_DIR = PACKAGE_DIR / "static"


KINDS: dict[type, str] = {
    str: "text",
    Code: "code",
    Link: "link",
    PageLink: "page_link",
    Paragraph: "paragraph",
    Note: "note",
    LinkLine: "link_line",
}


def kind(item: Block | str | Code | Link | PageLink) -> str:
    """Return the name of the template branch for a block or an inline part."""
    return KINDS[type(item)]


ENVIRONMENT = Environment(
    loader=FileSystemLoader(PACKAGE_DIR / "templates"),
    autoescape=True,
    undefined=StrictUndefined,
    keep_trailing_newline=True,
    trim_blocks=True,
    lstrip_blocks=True,
)
ENVIRONMENT.globals["kind"] = kind


def render_page(page: Page, menu: tuple[Page, ...]) -> str:
    """Return the HTML of `page`; `menu` lists the pages of the menu, `page` among them."""
    return ENVIRONMENT.get_template("page.html").render(page=page, menu=menu)


def write_site(pages: tuple[Page, ...], folder: Path) -> list[Path]:
    """Write each page and the style sheet into `folder`; return the files written."""
    folder.mkdir(parents=True, exist_ok=True)
    written = []
    for page in pages:
        target = folder / page.path
        target.write_text(render_page(page, pages), encoding="utf-8")
        written.append(target)
    for asset in sorted(STATIC_DIR.iterdir()):
        written.append(Path(shutil.copy(asset, folder / asset.name)))
    return written
