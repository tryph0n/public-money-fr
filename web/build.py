"""Build command: `uv run python -m web.build [folder]` writes the site as static files.

This module is the one place of the site that reads the marts. It calls the loader
(`core.publish.reader`) for the marts that each page names, and gives them to the function of the
page. The marts come from the Hub, or from a local folder when the setting of the loader names one.

- A mart that is not published yet does not stop the build: the site deploys on each merge, before
  the monthly refresh publishes the marts of a new page. The page says so in the part that reads it.
- Any other error of a mart (the Hub does not answer, a file that cannot be read) stops the build
  before it writes a file. A deploy then puts nothing online and the last site stays, with its data.
"""

import argparse
import dataclasses
import logging
from collections.abc import Sequence
from pathlib import Path

from core.publish.mart import Mart
from core.publish.reader import MartError, MartNotPublished, load_mart
from web.catalog import PAGES
from web.model import MartRef, Marts, Page
from web.writer import write_site

DEFAULT_FOLDER = Path("data/site")

logger = logging.getLogger(__name__)


def read_marts(page: Page) -> Marts:
    """Read the marts that a page names, each with the columns that the page declares only.

    Raises:
        MartError: If a mart cannot be read for another reason than "not published yet".
    """
    marts: dict[MartRef, Mart | None] = {}
    for ref in page.marts:
        try:
            mart = load_mart(ref.dataset, ref.table, ref.columns)
        except MartNotPublished as error:
            logger.warning("%s shows a mart as not published yet: %s", page.path, error)
            marts[ref] = None
        else:
            marts[ref] = dataclasses.replace(mart, rows=mart.rows[list(ref.columns)])
    return marts


def build_site(pages: Sequence[Page], folder: Path) -> list[Path]:
    """Write the site into a folder: the home page first, then the pages of the menu in order.

    Every mart is read before the first file is written.

    Returns:
        The written files.

    Raises:
        MartError: If a mart cannot be read for another reason than "not published yet".
    """
    return write_site([(page, page.content(read_marts(page))) for page in pages], folder)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m web.build", description="Write the static site into a folder."
    )
    parser.add_argument(
        "folder",
        nargs="?",
        type=Path,
        default=DEFAULT_FOLDER,
        help="output folder (default: %(default)s)",
    )
    folder = parser.parse_args(argv).folder
    try:
        written = build_site(PAGES, folder)
    except MartError as error:
        logger.error("no site written: %s", error)
        return 1
    logger.info("wrote %d files into %s", len(written), folder)
    return 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    raise SystemExit(main())
