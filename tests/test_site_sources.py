"""The block « Sources et méthode » that the build gives to each page with a published mart."""

import dataclasses
import datetime
import logging
from html.parser import HTMLParser
from pathlib import Path

import pytest

from core.publish.card import CATALOGUE_URL, DOCS_URL, source_page
from core.publish.licence_duties import CC_BY_4_URL, LICENCE_URL
from core.publish.reader import MARTS_DIR_ENV
from core.sources.manifest import Licence
from core.tables.build import registered_builders, table_sources
from projects.public_finance import highlights
from tests.publish_support import AMECO
from tests.sources_support import (
    CHANGE,
    MART,
    NOT_THERE,
    OPEN,
    PLAIN,
    REAL,
    fixture_manifest,
    write_mart,
)
from web import build
from web.build import build_site, main
from web.model import Content, MartRef, MethodPage, Page, Paragraph, Site, SourceLink
from web.pages import home
from web.source_names import ENGLISH_TITLES, LICENCES, PRODUCERS, file_name
from web.sources import SourceError


@pytest.fixture(autouse=True)
def marts_folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    folder = tmp_path / "marts"
    monkeypatch.setenv(MARTS_DIR_ENV, str(folder))
    return folder


class Sources(HTMLParser):
    """The text of the block, its text outside and in its fold, its links and its languages."""

    def __init__(self, html: str) -> None:
        super().__init__()
        self.inside = False
        self.text = ""
        self.in_fold = False
        self.fold = ""
        self.visible = ""
        self.links: list[dict[str, str | None]] = []
        self.english: list[str] = []
        self._lang_tag: str | None = None
        self.feed(html)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if tag == "section" and values.get("id") == "sources":
            self.inside = True
        elif self.inside:
            if tag == "details":
                self.in_fold = True
            if tag == "a":
                self.links.append(values)
            if values.get("lang") == "en":
                self._lang_tag = tag

    def handle_endtag(self, tag: str) -> None:
        if tag == "section":
            self.inside = False
        elif tag == "details":
            self.in_fold = False
        elif tag == self._lang_tag:
            self._lang_tag = None

    def handle_data(self, data: str) -> None:
        if self.inside:
            self.text += data
            if self.in_fold:
                self.fold += data
            else:
                self.visible += data
            if self._lang_tag:
                self.english.append(data)


def page_of(*refs: MartRef, method: MethodPage | None = MethodPage.COMMON_RULES) -> Page:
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
    manifest = fixture_manifest()

    block = Sources(built(tmp_path, page_of(MART)))
    text = " ".join(block.text.split())
    links = [link.get("href") for link in block.links]

    assert "Commission européenne, direction générale" in text
    assert "Crédit : Commission européenne" in text
    assert block.english == [
        "Fixture series",
        "Fixture series",
        "Creative Commons Attribution 4.0 International (CC BY 4.0)",
        "© Fixture Union.",
        CHANGE,
    ]
    assert "Cour des comptes, sur data.gouv.fr, " in text
    assert (
        "Licence non déclarée par le producteur "
        "Identifiant et dernière mise à jour du producteur : plain-file (1er mars 2026)"
    ) in text
    assert "Licence : Licence Ouverte v2.0 (Etalab)" in text
    assert links[:2] == [f"{DOCS_URL}tests_common_rules.html", CATALOGUE_URL]
    for link in (
        "a-propos-des-donnees.html#comment-le-travail-est-fait",
        CC_BY_4_URL,
        LICENCE_URL,
        source_page(manifest[AMECO]),
        "https://fixture.test/date",
    ):
        assert link in links
    assert "https://fixture.test/lo" not in links


def test_the_list_that_stays_visible_names_few_sources_with_their_date_and_counts_many(
    tmp_path: Path, marts_folder: Path
) -> None:
    manifest = fixture_manifest()
    for number, day in enumerate([(2011, 12, 29), (2024, 5, 2), (2016, 12, 30)]):
        update = dataclasses.replace(manifest[PLAIN].last_update, date=datetime.date(*day))
        manifest[f"plain-{number}"] = dataclasses.replace(
            manifest[PLAIN], id=f"plain-{number}", last_update=update
        )
        manifest[f"open-{number}"] = dataclasses.replace(
            manifest[OPEN], id=f"open-{number}", licence=manifest[PLAIN].licence
        )
    manifest["law"] = dataclasses.replace(
        manifest[PLAIN], id="law", title="Une loi", producer="French Parliament (Sénat)"
    )
    write_mart(marts_folder, MART, list(manifest))

    build_site(Site(home.PAGE, (page_of(MART),)), tmp_path / "site", manifest)

    block = Sources((tmp_path / "site" / "essai.html").read_text(encoding="utf-8"))
    shown = " ".join(block.visible.split())
    assert "base AMECO Fixture series Cour des comptes" in shown, "it states no date"
    assert "Sénat Une loi (mise à jour du 1er mars 2026)" in shown
    assert (
        "Cour des comptes, sur data.gouv.fr 4 fichiers, "
        "mises à jour du 29 décembre 2011 au 1er mars 2026"
    ) in shown
    assert "sur data.economie.gouv.fr 4 fichiers Sénat" in shown, "one of them has no date"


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
    text = " ".join(block.fold.split())
    assert text.count("Cour des comptes") == 1
    assert "Identifiants et dernière mise à jour du producteur : plain-file (1er mars 2026)" in text


def test_a_page_with_no_published_mart_has_no_block_and_the_build_goes_on(
    tmp_path: Path, marts_folder: Path
) -> None:
    write_mart(marts_folder, MART, [OPEN])

    assert 'id="sources"' not in built(tmp_path, page_of(NOT_THERE))
    only_published = built(tmp_path, page_of(MART, NOT_THERE))

    assert only_published.count('id="sources"') == 1
    assert "Direction générale des Finances publiques" in only_published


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

    assert "Crédit\u00a0: Commission européenne" in block.text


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


def test_a_licence_that_the_card_does_not_record_stops_the_build(
    tmp_path: Path, marts_folder: Path
) -> None:
    manifest = fixture_manifest()
    unknown = Licence("Some New Licence", "https://fixture.test/new", datetime.date(2026, 1, 2))
    manifest[OPEN] = dataclasses.replace(manifest[OPEN], licence=unknown)
    write_mart(marts_folder, MART, [OPEN])

    with pytest.raises(SourceError, match=f"mart 'macro_fr'.*{OPEN}.*Some New Licence"):
        build_site(Site(home.PAGE, (page_of(MART),)), tmp_path / "site", manifest)


def test_sources_of_one_line_each_keep_their_date_and_its_link(
    tmp_path: Path, marts_folder: Path
) -> None:
    manifest = fixture_manifest()
    days = {"plain-two": datetime.date(2005, 9, 28), "plain-three": datetime.date(2026, 4, 5)}
    for source_id, day in days.items():
        update = dataclasses.replace(
            manifest[PLAIN].last_update, date=day, url=f"https://fixture.test/{source_id}"
        )
        manifest[source_id] = dataclasses.replace(manifest[PLAIN], id=source_id, last_update=update)
    write_mart(marts_folder, MART, [PLAIN, *days])

    build_site(Site(home.PAGE, (page_of(MART),)), tmp_path / "site", manifest)

    block = Sources((tmp_path / "site" / "essai.html").read_text(encoding="utf-8"))
    text = " ".join(block.fold.split())
    assert text.count(manifest[PLAIN].producer) == 0
    assert text.count("Cour des comptes") == 1
    assert (
        "Identifiants et dernière mise à jour du producteur : plain-file (1er mars 2026), "
        "plain-three (5 avril 2026), plain-two (28 septembre 2005)"
    ) in text
    links = [link.get("href") for link in block.links]
    assert [url for url in links if "fixture.test/" in url] == [
        "https://fixture.test/date",
        "https://fixture.test/plain-three",
        "https://fixture.test/plain-two",
    ]


def test_each_line_links_its_licence_whatever_the_page_that_the_producer_gives(
    tmp_path: Path, marts_folder: Path
) -> None:
    manifest = fixture_manifest()
    for source_id in ("open-two", "open-three"):
        licence = dataclasses.replace(
            manifest[OPEN].licence, url=f"https://fixture.test/{source_id}"
        )
        manifest[source_id] = dataclasses.replace(manifest[OPEN], id=source_id, licence=licence)
    write_mart(marts_folder, MART, [OPEN, "open-two", "open-three"])

    build_site(Site(home.PAGE, (page_of(MART),)), tmp_path / "site", manifest)

    block = Sources((tmp_path / "site" / "essai.html").read_text(encoding="utf-8"))
    assert [link.get("href") for link in block.links].count(LICENCE_URL) == 1
    assert block.text.count("Licence\u00a0:") == 1


def test_a_page_with_marts_and_no_method_page_stops_the_build(
    tmp_path: Path, marts_folder: Path
) -> None:
    write_mart(marts_folder, MART, [OPEN])

    with pytest.raises(SourceError, match="'essai.html' names marts and no method page"):
        build_site(Site(home.PAGE, (page_of(MART, method=None),)), tmp_path / "site")


def test_a_licence_that_asks_for_the_changes_needs_a_change_note_in_the_mart(
    tmp_path: Path, marts_folder: Path
) -> None:
    write_mart(marts_folder, MART, [AMECO], with_changes=False)

    with pytest.raises(SourceError, match=f"mart 'macro_fr'.*'{AMECO}'.*changes"):
        build_site(Site(home.PAGE, (page_of(MART),)), tmp_path / "site", fixture_manifest())


def test_a_producer_with_no_french_name_stops_the_build(tmp_path: Path, marts_folder: Path) -> None:
    manifest = fixture_manifest()
    manifest[OPEN] = dataclasses.replace(manifest[OPEN], producer="Some New Office")
    write_mart(marts_folder, MART, [OPEN])

    with pytest.raises(SourceError, match=f"mart 'macro_fr'.*'Some New Office'.*{OPEN}"):
        build_site(Site(home.PAGE, (page_of(MART),)), tmp_path / "site", manifest)


def test_an_english_title_is_marked_and_the_block_says_what_is_in_english(
    tmp_path: Path, marts_folder: Path
) -> None:
    real = REAL["ameco-gdp"]
    write_mart(marts_folder, MART, [real.id])

    build_site(Site(home.PAGE, (page_of(MART),)), tmp_path / "site", {real.id: real})

    html = (tmp_path / "site" / "essai.html").read_text(encoding="utf-8")
    block = Sources(html)
    assert real.title in block.english
    assert "titres, noms de licences, avis demandés par la licence, notes de modification." in html


def linking(source_id: str) -> Page:
    """Return a page of the fixture mart whose text links one source."""
    text = Paragraph("Voir le ", SourceLink(source_id), ".")
    return dataclasses.replace(page_of(MART), content=lambda marts: Content((text,)))


def test_a_link_to_a_source_in_the_text_names_its_files_and_leads_to_their_page(
    tmp_path: Path, marts_folder: Path
) -> None:
    write_mart(marts_folder, MART, [AMECO])

    html = built(tmp_path, linking(AMECO))

    assert (
        f'Voir le <a href="{source_page(fixture_manifest()[AMECO])}">'
        "fichier du solde public de la Commission européenne (AMECO)</a>."
    ) in html


@pytest.mark.parametrize(
    ("source_id", "message"),
    [
        pytest.param(OPEN, "none of its marts credits", id="not credited by the page"),
        pytest.param(PLAIN, "which has no name", id="credited, with no name"),
    ],
)
def test_a_link_to_a_source_with_no_address_or_no_name_stops_the_build_before_it_writes(
    source_id: str, message: str, tmp_path: Path, marts_folder: Path
) -> None:
    write_mart(marts_folder, MART, [PLAIN])

    with pytest.raises(SourceError, match=message):
        built(tmp_path, linking(source_id))

    assert not (tmp_path / "site").exists()


@pytest.mark.parametrize(
    ("source_id", "name"),
    [
        ("execution-2023", "fichier du budget exécuté de 2023"),
        ("execution-2025", "fichier du budget voté et exécuté de 2025"),
        ("voted-2012-ccf", "fichier du budget voté de 2012 (comptes de concours financiers)"),
        ("programming-law-2009-2012", "loi de programmation des finances publiques 2009-2012"),
        ("insee-debt-sector", "série de la dette publique de l’Insee"),
        ("execution-des-lois", None),
    ],
    ids=[
        "one year",
        "the vote and the execution",
        "one part of the budget",
        "two years",
        "no year",
        "an unknown form",
    ],
)
def test_the_name_of_a_file_gives_its_kind_its_years_and_its_part(
    source_id: str, name: str | None
) -> None:
    assert file_name(source_id) == name


def test_each_source_that_the_highlights_credit_has_a_name() -> None:
    credited = table_sources(highlights.builders()[0], registered_builders()).source_ids

    assert [source_id for source_id in credited if file_name(source_id) is None] == []


def test_the_manifest_has_a_french_name_for_each_producer_and_licence_and_no_stale_one() -> None:
    producers = {source.producer for source in REAL.values()}
    licences = {source.licence.name for source in REAL.values()} - {"notspecified"}

    assert producers - PRODUCERS.keys() == set()
    assert PRODUCERS.keys() - producers == set()
    assert licences - LICENCES.keys() == set()
    assert LICENCES.keys() - licences == set()
    assert ENGLISH_TITLES - REAL.keys() == set()
