"""Build command: `uv run python -m web.build [folder]` writes the site as static files.

This module is the one place of the site that reads the marts. It calls the loader
(`core.publish.reader`) for the marts that each page names, and gives them to the function of the
page. The marts come from the Hub, or from a local folder when the setting of the loader names one.

- A mart that is not published yet does not stop the build: the site deploys on each merge, before
  the monthly refresh publishes the marts of a new page. The page says so in the part that reads it,
  and its folder shows its question with no answer.
- Any other error of a mart (the Hub does not answer, a file that cannot be read) stops the build
  before it writes a file. A deploy then puts nothing online and the last site stays, with its data.
  A published mart with no source id, or one that the manifest does not hold, is such an error
  (`web.sources.SourceError`).
- A page with a published mart gets the block « Sources et méthode » from the build (`web.sources`),
  so a page author cannot forget the credit that a licence asks for. A page with no published mart
  has none.
- A page that declares downloads (`Content.downloads`) gets a data file and a button for each, with
  the credit of the sources of its marts, from the build (`web.download`). A download that the
  script could not apply, one on a page with no block of sources, or a page with a chart or a table
  and no download, stops the build before it writes a file (`web.download.DownloadError`).
"""

import argparse
import dataclasses
import logging
from collections.abc import Mapping
from pathlib import Path

from core.publish.mart import Mart
from core.publish.reader import MartError, MartNotPublished, load_mart
from core.sources.manifest import Source, load_manifest
from web.catalog import SITE
from web.download import DownloadError
from web.layout import section_id
from web.model import MartRef, Marts, Page, Site
from web.pages import a_propos_des_donnees
from web.sources import SourceError, sources_note
from web.writer import write_site

DEFAULT_FOLDER = Path("data/site")
METHOD_PATH = f"{a_propos_des_donnees.PAGE.path}#{section_id(a_propos_des_donnees.METHOD_HEADING)}"

logger = logging.getLogger(__name__)

#: The former name of each renamed column, by table and by its new name. The site deploys on each
#: merge, and the files on the Hub keep the former names until the next run of `data-refresh`.
#: Remove this constant and `load_renamed` at the change that freezes version 1.0 of the data
#: (issue #311): the published files then have the new names.
FORMER_NAMES = {
    "budget_growth_forecasts": {"growth_gap": "growth_error"},
    "highlights": {"growth_gap_points": "growth_error_points"},
}


def load_renamed(ref: MartRef) -> Mart:
    """Read a mart, also from a file that still has the former names of `FORMER_NAMES`.

    Raises:
        MartError: As `load_mart`; `MartNotPublished` when the file has neither name of a column.
    """
    former = FORMER_NAMES.get(ref.table, {})
    try:
        return load_mart(ref.dataset, ref.table, ref.columns)
    except MartNotPublished as error:
        if former.keys().isdisjoint(error.missing_columns):
            raise
    mart = load_mart(ref.dataset, ref.table, [former.get(name, name) for name in ref.columns])
    current = {old: new for new, old in former.items()}
    return dataclasses.replace(mart, rows=mart.rows.rename(columns=current))


def read_marts(page: Page) -> Marts:
    """Read the marts that a page names, each with the columns that the page declares only.

    Raises:
        MartError: If a mart cannot be read for another reason than "not published yet".
    """
    marts: dict[MartRef, Mart | None] = {}
    for ref in page.marts:
        try:
            mart = load_renamed(ref)
        except MartNotPublished as error:
            logger.warning("%s shows a mart as not published yet: %s", page.path, error)
            marts[ref] = None
        else:
            marts[ref] = dataclasses.replace(mart, rows=mart.rows[list(ref.columns)])
    return marts


def build_site(
    site: Site, folder: Path, manifest: Mapping[str, Source] | None = None
) -> list[Path]:
    """Write the site into a folder. Every mart is read before the first file is written.

    Args:
        site: The pages and the menu.
        folder: The folder to write into.
        manifest: The sources by id; the manifest of the project when omitted.

    Returns:
        The written files.

    Raises:
        MartError: If a mart cannot be read for another reason than "not published yet".
        SourceError: If a published mart gives no usable source, or a page names marts and no
            method page.
        DownloadError: If the downloads or the tables of a page are not usable.
    """
    sources = load_manifest() if manifest is None else manifest
    contents = {}
    notes = {}
    file_notes = {}
    for page in site.pages:
        if page.marts and page.method is None:
            raise SourceError(
                f"page {page.path!r} names marts and no method page: set `method` of the page"
            )
        marts = read_marts(page)
        content = page.content(marts)
        if None in marts.values():
            content = dataclasses.replace(content, summary=None)
        contents[page.path] = content
        if page.method is not None and (
            note := sources_note(marts, sources, page.method, METHOD_PATH)
        ):
            notes[page.path] = note
            file_notes[page.path] = {
                download.name: file_note
                for download in contents[page.path].downloads
                if (
                    file_note := sources_note(
                        {ref: mart for ref, mart in marts.items() if ref in download.marts},
                        sources,
                        page.method,
                        METHOD_PATH,
                    )
                )
            }
    return write_site(site, contents, folder, notes, file_notes)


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
        written = build_site(SITE, folder)
    except (MartError, SourceError, DownloadError) as error:
        logger.error("no site written: %s", error)
        return 1
    logger.info("wrote %d files into %s", len(written), folder)
    return 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    raise SystemExit(main())
