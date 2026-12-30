"""The folders of a project: the next page at the end of each page, and what a summary shows."""

import re
from dataclasses import replace
from pathlib import Path

import pandas as pd
import pytest

from core.publish.reader import MARTS_DIR_ENV
from tests.download_support import bars, programmes_chart
from tests.publish_support import write_macro
from tests.site_support import CHART_TABLE, DRAWING, complete, ids_of, page_of, read, site_of
from web.build import build_site
from web.model import (
    Block,
    Break,
    Column,
    Content,
    Download,
    Fold,
    MartRef,
    Marts,
    Paragraph,
    Project,
    Row,
    Section,
    Site,
    Summary,
    Table,
)
from web.pages import securite
from web.small_chart import small_bars
from web.theme import FOLDERS
from web.typography import french
from web.writer import write_site

MACRO = MartRef("core", "macro_fr", ("year", "value"))
NUMBERS = Table(
    "Année",
    (Column("Montant (Md€)", 1),),
    (Row("2022", (1.0,)), Row("2023", (2.0,))),
    caption="Le montant de chaque année",
)
SUMMARY = Summary("En 2023, 2,0 Md€.", (DRAWING,), exhibits=(NUMBERS,))
TEXT = (Paragraph("Texte."),)
AMOUNTS = Download(
    "montants", "Montants", pd.DataFrame({"annee": [2022, 2023], "montant": [1.0, 2.0]}), (MACRO,)
)


def write_two_pages(folder: Path, second: Content) -> str:
    """Write a project of two pages and return the folder of the second, at the end of the first."""
    pages = (page_of("overview"), page_of("revenue"))
    contents = {"index.html": Content(), "overview.html": Content(), "revenue.html": second}
    write_site(site_of(*pages), contents, folder)
    return next_folder(folder, "overview.html")


def next_folder(folder: Path, path: str) -> str:
    """Return the HTML of the folder at the end of a page."""
    html = (folder / path).read_text(encoding="utf-8")
    (found,) = re.findall(r'<nav class="next-folder".*?</nav>\n</main>', html, re.DOTALL)
    return str(found)


def folders_in(html: str) -> list[tuple[str, ...]]:
    """Return the colour key, the number, the page and the question of each folder."""
    pattern = r'"folder-tab folder-(\w+)">(\d) \w+</p>.*?<a href="(\w+).html">Question (\w+)'
    return re.findall(pattern, html, re.DOTALL)


def test_nine_pages_have_nine_folders_on_the_home_page_and_each_ends_with_the_next_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(FOLDERS, "ninth", FOLDERS["gaps"])
    pages = [page_of(key) for key in FOLDERS]

    write_site(
        site_of(*pages), {"index.html": Content()} | {p.path: Content() for p in pages}, tmp_path
    )

    shown = [folders_in(next_folder(tmp_path, each.path)) for each in pages]
    folders = [(key, str(number), key, key) for number, key in enumerate(FOLDERS, start=1)]
    assert len(folders) == 9
    assert shown == [[folder] for folder in (*folders[1:], folders[0])]
    assert folders_in((tmp_path / "index.html").read_text(encoding="utf-8")) == folders


def test_a_folder_shows_its_answer_its_drawing_and_a_link_to_the_table_of_its_page(
    tmp_path: Path,
) -> None:
    content = Content(sections=(Section("Montants", (NUMBERS,)),), summary=SUMMARY)

    html = write_two_pages(tmp_path, content)

    home = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert all(f"<p>{french(SUMMARY.answer)}</p>" in text for text in (html, home))
    assert "<svg" in home and "vendor/" not in home
    assert "de 2022 à 2023. Comptabilité budgétaire de l’État. Trait vertical" in html
    ((path, box, text),) = re.findall(r'<a href="([^"#]+)#([^"]+)">(.*?)</a>', html)
    assert (path, text) == ("revenue.html", "Voir le tableau de 2022 à 2023")
    assert box in ids_of(read(tmp_path, "revenue.html"))


def test_a_folder_links_each_table_of_its_drawings_once_with_the_names_of_the_drawings(
    tmp_path: Path,
) -> None:
    sharing, holding = complete(bars(NUMBERS)), complete(programmes_chart(CHART_TABLE))
    spent, voted, programmes = (replace(DRAWING, name=n) for n in ("Dépensé", "Voté", "Eau"))
    summary = Summary("Réponse.", (spent, voted, programmes), exhibits=(sharing, NUMBERS, holding))
    content = Content((sharing, holding, NUMBERS), summary=summary)

    html = write_two_pages(tmp_path, content)

    links = re.findall(r'<a href="revenue.html#([^"]+)">(.*?)</a>', html)
    assert links == [
        ("valeurs-tableau-1", "Dépensé et Voté\u00a0: voir le tableau de 2022 à 2023"),
        ("valeurs-graphique-2", "Eau\u00a0: voir le tableau de 2023 à 2024"),
    ]
    assert {box for box, _ in links} <= ids_of(read(tmp_path, "revenue.html"))


@pytest.mark.parametrize(
    ("exhibits", "message"),
    [
        pytest.param((), "hold their values", id="none"),
        pytest.param((NUMBERS, NUMBERS), "or one for each", id="two for one drawing"),
    ],
)
def test_a_summary_whose_drawings_do_not_each_have_a_table_is_refused(
    exhibits: tuple[Table, ...], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        Summary("Réponse.", (DRAWING,), exhibits=exhibits)


def test_a_small_drawing_has_no_style_and_no_colour_of_its_own(tmp_path: Path) -> None:
    html = write_two_pages(tmp_path, Content((NUMBERS,), summary=SUMMARY))

    (drawing,) = re.findall(r"<svg.*?</svg>", html, re.DOTALL)
    assert set(re.findall(r"([\w-]+)=", drawing)) == {
        "viewBox",
        "preserveAspectRatio",
        "aria-hidden",
        "class",
        "d",
    }


def test_drawings_say_once_what_holds_for_all_and_each_what_is_its_own(tmp_path: Path) -> None:
    other = small_bars(
        [(2022, 1.0), (2023, 0.0)],
        "spending",
        "Voté",
        unit="Md€",
        system="comptabilité budgétaire de l’État",
        broken=Break(2023),
    )

    summary = Summary("Réponse.", (DRAWING, other), exhibits=(NUMBERS,))
    html = write_two_pages(tmp_path, Content((NUMBERS,), summary=summary))

    assert re.findall(r'<p class="small-chart-note">(.*?)</p>', html) == [
        french("Valeur de zéro, sans barre : 2023."),
        french(" ".join(DRAWING.notes)),
    ]


@pytest.mark.parametrize("published", [True, False])
def test_a_page_that_lacks_a_mart_shows_its_question_alone_on_its_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, published: bool
) -> None:
    write_macro(tmp_path / "marts" / "core" / "macro_fr.parquet", value=7.5)
    monkeypatch.setenv(MARTS_DIR_ENV, str(tmp_path / "marts"))
    marts = [MACRO]
    if not published:
        marts.append(MartRef("finance", "voted_vs_executed", ("year", "voted")))

    def content(marts: Marts) -> Content:
        summary = Summary("Réponse.", (DRAWING,), exhibits=(NUMBERS,))
        return Content((NUMBERS,), downloads=(AMOUNTS,), summary=summary)

    first, second = page_of("overview"), page_of("revenue", content, *marts)
    build_site(site_of(first, second), tmp_path / "site")

    html = next_folder(tmp_path / "site", first.path)
    assert "Question revenue" in html
    assert [part in html for part in ("Réponse.", "<svg", 'class="sheet"')] == [published] * 3


def test_a_summary_that_names_a_table_that_its_page_lacks_stops_the_build(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="'revenue.html': the table 'Le montant de chaque année'"):
        write_two_pages(tmp_path / "site", Content(summary=SUMMARY))
    assert not (tmp_path / "site").exists()


@pytest.mark.parametrize(
    ("blocks", "sections", "holder"),
    [
        pytest.param((), (), "nav", id="neither"),
        pytest.param((), (Section("Pour aller plus loin", TEXT),), "section", id="a section"),
        pytest.param((Fold("Ligne.", TEXT, id="pour-aller-plus-loin"),), (), "span", id="a fold"),
    ],
)
def test_the_link_to_further_reading_leads_to_the_next_folder_or_to_the_part_that_has_its_id(
    tmp_path: Path, blocks: tuple[Block, ...], sections: tuple[Section, ...], holder: str
) -> None:
    write_two_pages(tmp_path, Content(blocks=blocks, sections=sections))

    tags = read(tmp_path, "revenue.html").tags
    assert [tag for tag, attrs in tags if attrs.get("id") == "pour-aller-plus-loin"] == [holder]


def test_a_page_with_no_other_page_in_its_project_has_no_next_folder(tmp_path: Path) -> None:
    alone = page_of("overview")

    write_site(
        Site(securite.PAGE, (Project("Essai", (alone,)),)),
        {securite.PAGE.path: Content(), alone.path: Content()},
        tmp_path,
    )

    for path in (alone.path, securite.PAGE.path):
        assert "next-folder" not in (tmp_path / path).read_text(encoding="utf-8")
