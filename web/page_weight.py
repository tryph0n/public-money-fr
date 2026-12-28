"""Weight check: `uv run python -m web.page_weight [folder]` weighs each page of a built site.

The weight of a page is what a first visit downloads: the page, its scripts, its styles, its
icon, its fonts, its images and the data files that a chart loads by URL. The check reads the
built files, with no browser and no network, prints the weight of each page, and exits 1 when a
page is above the limit or loads a file that the site does not hold.

- A file that a page only links, or that a script fetches when the reader asks for it (the data of a
  download, `web/static/download.js`), is not in the weight of a first visit.
- A file that a script loads by a name that it computes is not seen: only the HTML, the styles and
  the specs of the charts say what they load.
- The headers of the answers are not counted (a few hundred bytes for each file).
"""

import argparse
import gzip
import json
import logging
import re
from collections.abc import Iterator
from html.parser import HTMLParser
from pathlib import Path

from web.build import DEFAULT_FOLDER
from web.charts import data_urls

logger = logging.getLogger(__name__)

#: The most bytes that a first visit of a page may download. The median mobile page of the web
#: weighed 2,311 KB in October 2024
#: (https://almanac.httparchive.org/en/2024/page-weight#request-bytes); a page of this site shows
#: numbers and charts, with no photo and no advertising, so it stays under half of that. A page
#: with a chart loads about 385,000 bytes before its own content (the chart scripts are three
#: quarters of them), so about 615,000 bytes stay for its HTML, which holds the tables and the
#: rows of the charts. The heaviest page weighs about two thirds of the limit with the marts of
#: 2026-12-28.
COMMON_LIMIT = 1_000_000

#: GitHub Pages sends these files compressed with gzip, and the others (a `woff2` font is already
#: compressed) as they are. A type that is not in the list counts at its full size.
COMPRESSED_SUFFIXES = frozenset({".html", ".css", ".js", ".json", ".csv", ".svg", ".txt"})
#: The default level of zlib. The level of the server is not published; a lower one gives a larger
#: file, so the check does not take the best level.
GZIP_LEVEL = 6

#: The attributes that make a browser load a file, for each element. A `link` loads its `href`
#: only for some values of `rel`.
LOADING_ATTRIBUTES = {
    "script": ("src",),
    "img": ("src", "srcset"),
    "source": ("src", "srcset"),
    "iframe": ("src",),
    "embed": ("src",),
    "audio": ("src",),
    "video": ("src", "poster"),
    "track": ("src",),
    "input": ("src",),
    "object": ("data",),
    "image": ("href",),
    "use": ("href",),
}
LOADING_RELS = frozenset(
    {
        "stylesheet",
        "icon",
        "apple-touch-icon",
        "manifest",
        "preload",
        "modulepreload",
        "prefetch",
        "preconnect",
        "dns-prefetch",
    }
)

CSS_COMMENT = re.compile(r"/\*.*?\*/", re.DOTALL)
CSS_URL = re.compile(r"""url\(\s*['"]?([^'")]*)|@import\s+['"]([^'"]*)""", re.IGNORECASE)


class PageFileError(Exception):
    """A page loads a file that the site does not hold."""


class _Loads(HTMLParser):
    """Collects what the HTML of a page loads: addresses, inline styles and JSON blocks."""

    def __init__(self) -> None:
        super().__init__()
        self.urls: list[str] = []
        self._in_style = False
        self._in_json = False
        self._text = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = {name: value for name, value in attrs if value}
        self._in_style = tag == "style"
        self._text = ""
        self._in_json = tag == "script" and values.get("type") == "application/json"
        for name in LOADING_ATTRIBUTES.get(tag, ()):
            value = values.get(name, "")
            self.urls += srcset_urls(value) if name == "srcset" else [value]
        if tag == "link" and LOADING_RELS.intersection(values.get("rel", "").lower().split()):
            self.urls.append(values.get("href", ""))
        self.urls += css_urls(values.get("style", ""))

    def handle_data(self, data: str) -> None:
        self._text += data

    def handle_endtag(self, tag: str) -> None:
        if self._in_style:
            self.urls += css_urls(self._text)
        elif self._in_json:
            self.urls += data_urls(json.loads(self._text))
        self._in_style = self._in_json = False


def srcset_urls(value: str) -> list[str]:
    """Return the addresses of a `srcset`: a browser loads one of them, the check counts all."""
    return [part.split()[0] for part in value.split(",") if part.strip()]


def css_urls(css: str) -> list[str]:
    """Return the addresses that a style sheet loads (`url()` and `@import`), comments left out."""
    return [a or b for a, b in CSS_URL.findall(CSS_COMMENT.sub("", css))]


def is_built_relative_path(folder: Path, value: str) -> bool:
    """Whether `value` is a relative path (no scheme, no leading slash, no `..`) to a built file."""
    if re.match(r"[A-Za-z][A-Za-z0-9+.-]*:", value) or value.startswith("/") or ".." in value:
        return False
    return (folder / value).is_file()


def _local_urls(urls: list[str]) -> Iterator[str]:
    """Yield the addresses that need a file: not one written in the page, nor a part of it."""
    for url in urls:
        address = url.strip().partition("#")[0]
        if address and not address.lower().startswith("data:"):
            yield address


def page_files(folder: Path, path: str) -> list[Path]:
    """Return the files that a first visit of a page loads, each one once, the page first.

    Args:
        folder: The folder of the built site.
        path: The path of the page in the folder.

    Raises:
        PageFileError: If the page, or a style sheet that it loads, loads a file of another host or
            a file that the build did not write. The message names each one.
    """
    files = [folder / path]
    problems = []
    # The list grows while the loop reads it: a style sheet adds the files that it loads.
    for file in files:
        if file.suffix == ".html":
            loads = _Loads()
            loads.feed(file.read_text(encoding="utf-8"))
            loads.close()
            urls = loads.urls
        elif file.suffix == ".css":
            urls = css_urls(file.read_text(encoding="utf-8"))
        else:
            continue
        for url in _local_urls(urls):
            if not is_built_relative_path(file.parent, url):
                name = file.relative_to(folder).as_posix()
                problems.append(f"{name} loads {url}, which is not a file of the site")
            elif file.parent / url not in files:
                files.append(file.parent / url)
    if problems:
        raise PageFileError("; ".join(problems))
    return files


def file_weight(file: Path) -> int:
    """Return the bytes that the server sends for a file: compressed for a text, else its size."""
    if file.suffix not in COMPRESSED_SUFFIXES:
        return file.stat().st_size
    return len(gzip.compress(file.read_bytes(), compresslevel=GZIP_LEVEL, mtime=0))


def page_weight(folder: Path, path: str) -> int:
    """Return the bytes that a first visit of a page downloads.

    Raises:
        PageFileError: See `page_files`.
    """
    return sum(file_weight(file) for file in page_files(folder, path))


def limit_error(path: str, weight: int, limit: int) -> str | None:
    """Return what to say of a page above its limit, or None for a page that is not."""
    if weight <= limit:
        return None
    return (
        f"{path} weighs {weight:,} bytes, above the limit of {limit:,} bytes "
        '(docs/develop.md, "Weight of a page")'
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m web.page_weight", description="Weigh each page of a built site."
    )
    parser.add_argument(
        "folder",
        nargs="?",
        type=Path,
        default=DEFAULT_FOLDER,
        help="folder of the built site (default: %(default)s)",
    )
    folder = parser.parse_args(argv).folder
    paths = sorted(file.relative_to(folder).as_posix() for file in folder.glob("**/*.html"))
    if not paths:
        logger.error("no page in %s: build the site first (python -m web.build)", folder)
        return 1
    errors = []
    for path in paths:
        try:
            weight = page_weight(folder, path)
        except PageFileError as error:
            errors.append(str(error))
            continue
        print(f"{path}: {weight:,} bytes, {weight / COMMON_LIMIT:.0%} of the limit")
        if error_text := limit_error(path, weight, COMMON_LIMIT):
            errors.append(error_text)
    for text in errors:
        logger.error("%s", text)
    return 1 if errors else 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    raise SystemExit(main())
