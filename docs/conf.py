from pathlib import Path

from sphinx.application import Sphinx
from sphinx.errors import ExtensionError

from core.cli import commands_page
from core.publish.catalogue import TABLE_FILE, write_catalogue
from core.sources.manifest import ManifestError

project = "public-money-fr"
author = "tryph0n"
copyright = "2026, tryph0n"

extensions = [
    "myst_parser",
    "sphinx.ext.autodoc",
    "sphinx.ext.autosummary",
    "sphinx.ext.intersphinx",
    "sphinx.ext.napoleon",
]

autosummary_generate = True
autodoc_member_order = "bysource"
nitpicky = True
# A Markdown link can then open a section of a page, for example develop.md#publishing.
myst_heading_anchors = 2

# nitpicky fails the build on a type it cannot link. When a library type appears in a core
# signature, add one line for that library here (name: (docs URL, None)).
intersphinx_mapping = {
    "python": ("https://docs.python.org/3", None),
    "pandas": ("https://pandas.pydata.org/docs/", None),
}

# The publisher protocol names a huggingface_hub class under its private module path, which
# the library's documentation inventory does not list. The table writer names two pandera types
# in its signatures; pandera has no inventory in the mapping.
nitpick_ignore = [
    ("py:class", "huggingface_hub._commit_api.CommitOperationAdd"),
    ("py:class", "pandera.api.checks.Check"),
    ("py:class", "pandera.api.pandas.container.DataFrameSchema"),
]

source_suffix = {".md": "markdown", ".rst": "restructuredtext"}
templates_path = ["_templates"]
exclude_patterns = ["_build", f"_generated/catalogue/{TABLE_FILE}"]

html_theme = "furo"

CATALOGUE_DIR = Path(__file__).parent / "_generated" / "catalogue"
CLI_PAGE = Path(__file__).parent / "_generated" / "cli.md"


def write_catalogue_pages(app: Sphinx) -> None:
    """Write the catalogue pages from the manifest before Sphinx reads the sources."""
    try:
        write_catalogue(CATALOGUE_DIR, link_prefix="_generated/catalogue/")
    except ManifestError as error:
        raise ExtensionError(f"source manifest: {error}") from error


def write_cli_page(app: Sphinx) -> None:
    """Write the page Commands: the help of each command and the exit codes of the command line."""
    CLI_PAGE.parent.mkdir(parents=True, exist_ok=True)
    CLI_PAGE.write_text(commands_page(), encoding="utf-8")


def setup(app: Sphinx) -> None:
    app.connect("builder-inited", write_catalogue_pages)
    app.connect("builder-inited", write_cli_page)
