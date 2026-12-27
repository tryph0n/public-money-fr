"""The block « Sources et méthode » that the build gives to each page with a published mart."""

import dataclasses
import datetime
import logging
from html.parser import HTMLParser
from pathlib import Path

import pytest

from core.publish.card import CATALOGUE_URL, CC_BY_4_URL, DOCS_URL
from core.publish.reader import MARTS_DIR_ENV
from core.sources.manifest import Licence, Source, load_manifest
from core.tables.writer import write_table
from tests.publish_support import AMECO, macro_frame
from web import build
from web.build import build_site, main
from web.model import Content, MartRef, MethodPage, Page, Paragraph, Site
from web.pages import home
from web.sources import SourceError

REAL = load_manifest()
PLAIN = "plain-file"
OPEN = "open-file"
MART = MartRef("core", "macro_fr", ("year", "value"))
NOT_THERE = MartRef("finance", "voted_vs_executed", ("year", "voted"))
CHANGE = "Kept one series and wrote one row per year."


def source(source_id: str, licence: Licence, **fields: object) -> Source:
    return dataclasses.replace(REAL[AMECO], id=source_id, licence=licence, **fields)


def fixture_manifest() -> dict[str, Source]:
    day = datetime.date(2026, 1, 2)
    cc_by = dataclasses.replace(REAL[AMECO].licence, notice="© Fixture Union.")
    undeclared = Licence("notspecified", "https://fixture.test/none", day, basis="b", decision="d")
    open_licence = Licence("Licence Ouverte v2.0 (Etalab)", "https://fixture.test/lo", day)
    update = dataclasses.replace(
        REAL[AMECO].last_update, date=datetime.date(2026, 3, 1), url="https://fixture.test/date"
    )
    return {
        AMECO: source(AMECO, cc_by, producer="Fixture Commission", title="Fixture series"),
        PLAIN: source(PLAIN, undeclared, producer="Fixture Office", last_update=update),
        OPEN: source(OPEN, open_licence, producer="Fixture Agency", last_update=update),
    }


def write_mart(folder: Path, ref: MartRef, source_ids: list[str]) -> None:
    changes = {AMECO: CHANGE} if AMECO in source_ids else None
    frame = macro_frame(7.5)
    frame = frame.iloc[:0] if not source_ids else frame.assign(source_id=source_ids[:1] * 2)
    write_table(
        frame, ref.table, folder / ref.dataset / f"{ref.table}.parquet", source_ids,
        changes=changes,
    )  # fmt: skip


@pytest.fixture(autouse=True)
def marts_folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    folder = tmp_path / "marts"
    monkeypatch.setenv(MARTS_DIR_ENV, str(folder))
    return folder


class Sources(HTMLParser):
    """The text of the block, and the links and the languages inside it."""

    def __init__(self, html: str) -> None:
        super().__init__()
        self.inside = False
        self.text = ""
        self.links: list[dict[str, str | None]] = []
        self.english: list[str] = []
        self._lang = False
        self.feed(html)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if tag == "section" and values.get("id") == "sources":
            self.inside = True
        elif self.inside and tag == "a":
            self.links.append(values)
        elif self.inside and values.get("lang") == "en":
            self._lang = True

    def handle_endtag(self, tag: str) -> None:
        if tag == "section":
            self.inside = False
        elif tag == "span":
            self._lang = False

    def handle_data(self, data: str) -> None:
        if self.inside:
            self.text += data
            if self._lang:
                self.english.append(data)


def page_of(*refs: MartRef, method: MethodPage = MethodPage.COMMON_RULES) -> Page:
    return Page(
        "essai.html", "Essai", lambda marts: Content((Paragraph("Corps."),)), refs, method=method
    )


def built(tmp_path: Path, page: Page) -> str:
    build_site(Site(home.PAGE, (page,)), tmp_path / "site", fixture_manifest())
    return (tmp_path / "site" / "essai.html").read_text(encoding="utf-8")


def test_the_block_gives_the_credit_the_licence_the_change_and_the_date_of_each_source(
    tmp_path: Path, marts_folder: Path
) -> None:
    write_mart(marts_folder, MART, [AMECO, OPEN, PLAIN])

    block = Sources(built(tmp_path, page_of(MART)))
    text = " ".join(block.text.split())

    assert "Fixture Commission, " in text
    assert "Crédit : Fixture Commission" in text
    assert CC_BY_4_URL in [link.get("href") for link in block.links]
    assert block.english == ["© Fixture Union.", CHANGE]
    assert "Licence non déclarée par le producteur Dernière mise à jour : 1er mars 2026" in text
    assert "Licence : Licence Ouverte v2.0 (Etalab)" in text
    assert text.count("Dernière mise à jour") == 1
    hrefs = [link.get("href") for link in block.links]
    assert "https://fixture.test/date" in hrefs
    assert "https://fixture.test/lo" in hrefs
    assert hrefs[:2] == [f"{DOCS_URL}tests_common_rules.html", CATALOGUE_URL]
    assert "a-propos-des-donnees.html" in hrefs


def test_a_page_with_two_marts_has_one_block_with_each_source_once(
    tmp_path: Path, marts_folder: Path
) -> None:
    other = MartRef("finance", "macro_fr", ("year", "value"))
    write_mart(marts_folder, MART, [AMECO, OPEN])
    write_mart(marts_folder, other, [OPEN, PLAIN])

    html = built(tmp_path, page_of(MART, other))

    assert html.count('id="sources"') == 1
    assert [html.count(f"<code>{i}</code>") for i in (AMECO, OPEN, PLAIN)] == [1, 1, 1]


def test_sources_that_share_every_fact_are_listed_in_one_line_with_their_ids(
    tmp_path: Path, marts_folder: Path
) -> None:
    manifest = fixture_manifest()
    manifest["plain-two"] = dataclasses.replace(manifest[PLAIN], id="plain-two", title="Two")
    write_mart(marts_folder, MART, [PLAIN, "plain-two"])

    build_site(Site(home.PAGE, (page_of(MART),)), tmp_path / "site", manifest)

    block = Sources((tmp_path / "site" / "essai.html").read_text(encoding="utf-8"))
    text = " ".join(block.text.split())
    assert text.count("Fixture Office") == 1
    assert "Identifiants : plain-file, plain-two" in text


def test_a_page_with_no_published_mart_has_no_block_and_the_build_goes_on(
    tmp_path: Path, marts_folder: Path
) -> None:
    write_mart(marts_folder, MART, [OPEN])

    assert 'id="sources"' not in built(tmp_path, page_of(NOT_THERE))
    only_published = built(tmp_path, page_of(MART, NOT_THERE))

    assert only_published.count('id="sources"') == 1
    assert "Fixture Agency" in only_published


def test_a_page_with_no_mart_has_no_block(tmp_path: Path) -> None:
    assert 'id="sources"' not in built(tmp_path, page_of())


def test_the_page_of_a_test_links_its_own_method_page(tmp_path: Path, marts_folder: Path) -> None:
    write_mart(marts_folder, MART, [OPEN])

    html = built(tmp_path, page_of(MART, method=MethodPage.VOTED_BUDGET))

    assert f'href="{DOCS_URL}test_2_voted_budget.html"' in html


def test_each_method_page_is_a_file_of_docs() -> None:
    docs = Path(__file__).parent.parent / "docs"
    assert [m.stem for m in MethodPage if not (docs / f"{m.stem}.md").is_file()] == []


@pytest.mark.parametrize(
    ("ids", "named"),
    [
        pytest.param([], ["macro_fr"], id="no-source-id"),
        pytest.param([OPEN, "no-such-source"], ["macro_fr", "'no-such-source'"], id="unknown-id"),
    ],
)
def test_a_mart_with_no_usable_source_stops_the_build_before_a_file_is_written(
    tmp_path: Path,
    marts_folder: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    ids: list[str],
    named: list[str],
) -> None:
    write_mart(marts_folder, MART, ids)
    monkeypatch.setattr(build, "SITE", Site(home.PAGE, (page_of(MART),)))
    monkeypatch.setattr(build, "load_manifest", fixture_manifest)
    folder = tmp_path / "site"

    assert main([str(folder)]) == 1

    (error,) = [r.getMessage() for r in caplog.records if r.levelno == logging.ERROR]
    assert all(name in error for name in named)
    assert not folder.exists()
    with pytest.raises(SourceError, match="macro_fr"):
        build_site(Site(home.PAGE, (page_of(MART),)), tmp_path / "other", fixture_manifest())


def test_a_source_with_no_licence_and_no_date_stops_the_build(
    tmp_path: Path, marts_folder: Path
) -> None:
    manifest = fixture_manifest()
    manifest[PLAIN] = dataclasses.replace(manifest[PLAIN], last_update=None)
    write_mart(marts_folder, MART, [PLAIN])

    with pytest.raises(SourceError, match=f"'{PLAIN}' declares no licence and no date"):
        build_site(Site(home.PAGE, (page_of(MART),)), tmp_path / "site", manifest)


def test_the_text_of_the_block_uses_the_french_typography(
    tmp_path: Path, marts_folder: Path
) -> None:
    write_mart(marts_folder, MART, [AMECO])

    block = Sources(built(tmp_path, page_of(MART)))

    assert "Crédit\u00a0: Fixture Commission" in block.text


def test_a_source_whose_licence_asks_for_the_changes_and_a_disclaimer_gets_both(
    tmp_path: Path, marts_folder: Path
) -> None:
    eurostat = REAL["eurostat-long-term-rate"]
    manifest = fixture_manifest() | {eurostat.id: eurostat}
    write_mart(marts_folder, MART, [eurostat.id])
    page = page_of(MART)

    build_site(Site(home.PAGE, (page,)), tmp_path / "site", manifest)

    block = Sources((tmp_path / "site" / "essai.html").read_text(encoding="utf-8"))
    assert any("bears no responsibility" in text for text in block.english)


def test_a_line_of_several_sources_links_the_licence_only_when_they_share_its_page(
    tmp_path: Path, marts_folder: Path
) -> None:
    manifest = fixture_manifest()
    other = dataclasses.replace(
        manifest[OPEN],
        id="open-two",
        licence=dataclasses.replace(manifest[OPEN].licence, url="https://fixture.test/lo-two"),
    )
    manifest[other.id] = other
    write_mart(marts_folder, MART, [OPEN, other.id])

    build_site(Site(home.PAGE, (page_of(MART),)), tmp_path / "site", manifest)

    block = Sources((tmp_path / "site" / "essai.html").read_text(encoding="utf-8"))
    hrefs = [link.get("href") for link in block.links]
    assert "Licence : Licence Ouverte v2.0 (Etalab) Identifiants" in " ".join(block.text.split())
    assert "https://fixture.test/lo" not in hrefs
    assert "https://fixture.test/lo-two" not in hrefs


def test_a_licence_that_the_card_does_not_record_stops_the_build(
    tmp_path: Path, marts_folder: Path
) -> None:
    manifest = fixture_manifest()
    unknown = Licence("Some New Licence", "https://fixture.test/new", datetime.date(2026, 1, 2))
    manifest[OPEN] = dataclasses.replace(manifest[OPEN], licence=unknown)
    write_mart(marts_folder, MART, [OPEN])

    with pytest.raises(SourceError, match=f"mart 'macro_fr'.*{OPEN}.*Some New Licence"):
        build_site(Site(home.PAGE, (page_of(MART),)), tmp_path / "site", manifest)
