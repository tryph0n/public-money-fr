from pathlib import Path

from sphinx.application import Sphinx
from sphinx.errors import ExtensionError

from core.cli import commands_page
from core.publish.card import CardError
from core.publish.catalogue import TABLE_FILE, write_catalogue
from core.publish.licences_page import licences_page
from core.sources.manifest import ManifestError, load_manifest
from core.tables.build import BuildError, load_builders
from core.tables.coverage import CoverageError
from core.tables.coverage_page import coverage_page
from core.tables.dictionary import dictionary_page

project = "public-money-fr"
author = "tryph0n"
copyright = "2026, tryph0n"

extensions = [
    "myst_parser",
    "sphinx.ext.autodoc",
    "sphinx.ext.autosummary",
    "sphinx.ext.intersphinx",
    "sphinx.ext.napoleon",
    "sphinxcontrib.mermaid",
]

autosummary_generate = True
autodoc_member_order = "bysource"
# A signature shows a default as written in the code (directory: Path = MANIFEST_DIR), not its
# value, which names the folder of the machine that built the docs.
autodoc_preserve_defaults = True
nitpicky = True
# A Markdown link can then open a section of a page, for example develop.md#publishing.
myst_heading_anchors = 2
# GitHub draws a fenced block `mermaid`, and this line makes Sphinx draw the same block, so the
# README and the docs share one diagram. The browser draws it, with the Mermaid script that the
# extension loads from cdn.jsdelivr.net.
myst_fence_as_directive = ["mermaid"]
# The default height, 500px, shrinks a tall diagram until its text is too small to read.
mermaid_height = "auto"
mermaid_width = "min(100%, 34rem)"
mermaid_fullscreen = False
# Smart quotes would turn the apostrophe of a column or file name (Ligne_d'execution) into a curly
# one, and a reader who copies the name would not find the column.
smartquotes = False

# nitpicky fails the build on a type it cannot link. When a library type appears in a core
# signature, add one line for that library here (name: (docs URL, None)).
intersphinx_mapping = {
    "python": ("https://docs.python.org/3", None),
    "pandas": ("https://pandas.pydata.org/docs/", None),
}

# The publisher protocol names a huggingface_hub class under its private module path, which
# the library's documentation inventory does not list. The table writer and the column helpers of
# the schemas name three pandera types in their signatures; pandera has no inventory in the
# mapping.
nitpick_ignore = [
    ("py:class", "huggingface_hub._commit_api.CommitOperationAdd"),
    ("py:class", "huggingface_hub.hf_api.CommitInfo"),
    ("py:class", "huggingface_hub.hf_api.GitRefs"),
    ("py:class", "pandera.api.checks.Check"),
    ("py:class", "pandera.api.pandas.components.Column"),
    ("py:class", "pandera.api.pandas.container.DataFrameSchema"),
    ("py:class", "pyarrow.lib.DataType"),
]

source_suffix = {".md": "markdown", ".rst": "restructuredtext"}
templates_path = ["_templates"]
exclude_patterns = ["_build", f"_generated/catalogue/{TABLE_FILE}"]

html_theme = "furo"
html_static_path = ["_static"]
html_css_files = ["coverage.css"]

CATALOGUE_DIR = Path(__file__).parent / "_generated" / "catalogue"
CLI_PAGE = Path(__file__).parent / "_generated" / "cli.md"
COVERAGE_PAGE = Path(__file__).parent / "_generated" / "coverage.md"
DICTIONARY_PAGE = Path(__file__).parent / "_generated" / "data_dictionary.md"
LICENCES_PAGE = Path(__file__).parent / "_generated" / "licences.md"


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


def write_dictionary_page(app: Sphinx) -> None:
    """Write the page Data dictionary from the table schemas."""
    DICTIONARY_PAGE.parent.mkdir(parents=True, exist_ok=True)
    DICTIONARY_PAGE.write_text(dictionary_page(), encoding="utf-8")


def write_coverage_page(app: Sphinx) -> None:
    """Write the page Coverage and quality from the committed counts, the notes and the builders."""
    try:
        text = coverage_page()
    except (CoverageError, ManifestError) as error:
        raise ExtensionError(f"coverage page: {error}") from error
    COVERAGE_PAGE.parent.mkdir(parents=True, exist_ok=True)
    COVERAGE_PAGE.write_text(text, encoding="utf-8")


def write_licences_page(app: Sphinx) -> None:
    """Write the page Licences and attributions from the manifest, the duties and the builders."""
    try:
        text = licences_page(load_builders(), load_manifest())
    except (BuildError, CardError, ManifestError) as error:
        raise ExtensionError(f"licences page: {error}") from error
    LICENCES_PAGE.parent.mkdir(parents=True, exist_ok=True)
    LICENCES_PAGE.write_text(text, encoding="utf-8")


def setup(app: Sphinx) -> None:
    app.connect("builder-inited", write_catalogue_pages)
    app.connect("builder-inited", write_cli_page)
    app.connect("builder-inited", write_dictionary_page)
    app.connect("builder-inited", write_coverage_page)
    app.connect("builder-inited", write_licences_page)
