"""The page « À propos des données »: its sections, sources, limits and links."""

from pathlib import Path

from core.publish.card import DOCS_URL, source_page
from core.publish.catalogue import render_page
from core.sources.manifest import load_manifest
from core.tables.build import load_builders
from core.tables.coverage import DEFAULT_COVERAGE_DIR
from core.tables.coverage_notes import NOTES_FILE, read_cell_notes
from tests.site_support import read
from tests.test_publish_card import docs_page_exists, heading_ids
from web.model import Fold, Link
from web.pages.a_propos_des_donnees import KINDS, PAGE
from web.pages.data_limits import PROJECT_LIMITS, SOURCE_LIMITS, limit_fold
from web.source_names import PRODUCERS


def test_the_page_has_its_three_sections_in_order() -> None:
    assert [section.heading for section in PAGE.content({}).sections] == [
        "Comment le travail est fait",
        "Les données brutes",
        "Les limites du travail",
    ]


def test_the_page_describes_each_kind_of_access_that_a_published_table_uses() -> None:
    manifest = load_manifest()
    used = {source_id for builder in load_builders() for source_id in builder.source_ids}
    assert set(KINDS) == {manifest[source_id].access["kind"] for source_id in used}


def said(fold: Fold) -> str:
    """Returns the text under the line of a fold, as a reader sees it."""
    parts = [part for paragraph in fold.paragraphs for part in paragraph.parts]
    return "".join(part if isinstance(part, str) else part.text for part in parts)


def test_each_limit_says_its_origin_and_each_limit_of_a_file_its_producer_and_file() -> None:
    manifest = load_manifest()
    for limit in SOURCE_LIMITS:
        assert limit.source_id is not None, limit.line
        source = manifest[limit.source_id]
        fold = limit_fold(limit, manifest)
        text = said(fold)
        urls = [p.url for par in fold.paragraphs for p in par.parts if isinstance(p, Link)]
        assert "Source : " in text
        assert source_page(source) in urls
        assert PRODUCERS[source.producer] in text
        if limit.file is not None:
            assert limit.file in text
            assert limit.file in (*source.access.get("files", ()), source.access.get("member"))
    for limit in PROJECT_LIMITS:
        assert limit.source_id is None, limit.line
        assert "Décision du projet : " in said(limit_fold(limit, manifest))
    assert [limit.line for limit in (*SOURCE_LIMITS, *PROJECT_LIMITS) if not limit.links] == []


def test_each_link_to_the_documentation_names_a_page_and_a_heading_of_docs(site: Path) -> None:
    hrefs = [link.get("href") or "" for link in read(site, PAGE.path).attrs_of("a")]
    docs = [href.removeprefix(DOCS_URL) for href in hrefs if href.startswith(DOCS_URL)]
    manifest = load_manifest()
    notes = read_cell_notes(DEFAULT_COVERAGE_DIR / NOTES_FILE)
    generated = {
        "_generated/coverage.html",
        *(f"_generated/coverage.html#coverage-note-{note.id}" for note in notes),
        *(f"_generated/catalogue/{source_id}.html" for source_id in manifest),
        *(
            f"_generated/catalogue/{source_id}.html#{heading}"
            for source_id, source in manifest.items()
            for heading in heading_ids(render_page(source))
        ),
    }
    assert docs
    assert [
        page for page in docs if page not in generated and not docs_page_exists(DOCS_URL + page)
    ] == []
    assert [href for href in hrefs if ".doc/" in href] == []
