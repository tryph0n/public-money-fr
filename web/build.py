"""Build command: `uv run python -m web.build [folder]` writes the site as static files."""

import argparse
import logging
from pathlib import Path

from web.catalog import PAGES
from web.writer import write_site

DEFAULT_FOLDER = Path("data/site")

logger = logging.getLogger(__name__)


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
    written = write_site(PAGES, folder)
    logger.info("wrote %d files into %s", len(written), folder)
    return 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    raise SystemExit(main())
