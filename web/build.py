"""Build command: `uv run python -m web.build [folder]` writes the site as static files."""

import logging
import sys
from pathlib import Path

from web.catalog import PAGES
from web.writer import write_site

DEFAULT_FOLDER = Path("data/site")

logger = logging.getLogger(__name__)


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) > 1:
        logger.error("usage: python -m web.build [folder]")
        return 2
    folder = Path(args[0]) if args else DEFAULT_FOLDER
    written = write_site(PAGES, folder)
    logger.info("wrote %d files into %s", len(written), folder)
    return 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    raise SystemExit(main())
