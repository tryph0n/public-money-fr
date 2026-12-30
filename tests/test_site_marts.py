"""The build of the site gives each page the marts that it names."""

import logging
import re
from collections.abc import Callable
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq
import pytest
from huggingface_hub.errors import LocalEntryNotFoundError

from core.publish.mart import Mart
from core.publish.reader import MARTS_DIR_ENV
from tests.growth_forecasts_marts_support import publish as publish_growth_forecasts
from tests.highlights_marts_support import publish as publish_highlights
from tests.publish_support import use_hub, write_macro
from web import build
from web.build import build_site, main, read_marts
from web.marts import mart_blocks
from web.model import (
    Block,
    Content,
    MartRef,
    Marts,
    MethodPage,
    Page,
    PageFunction,
    Paragraph,
    Section,
    Site,
)
from web.pages import home, securite
from web.pages.ecarts_marquants import HIGHLIGHTS
from web.pages.rules.forecast_realism import FORECASTS

PUBLISHED = MartRef("core", "macro_fr", ("year", "value"))
NOT_THERE = MartRef("finance", "voted_vs_executed", ("year", "voted"))
MESSAGE = "Les données de cette partie ne sont pas encore publiées."


@pytest.fixture(autouse=True)
def own_marts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Give these tests a folder of their own, so that the marts of the real pages can change."""
    folder = tmp_path / "marts"
    write_macro(folder / "core" / "macro_fr.parquet", value=7.5)
    monkeypatch.setenv(MARTS_DIR_ENV, str(folder))
    return folder


def fixture_page(content: PageFunction, *marts: MartRef) -> Page:
    return Page(
        path="essai.html",
        title="Une page d’essai",
        content=content,
        marts=marts,
        method=MethodPage.COMMON_RULES,
    )


def year_rows(mart: Mart, *others: Mart) -> tuple[Block, ...]:
    return tuple(
        Paragraph(f"{year} = {value}")
        for year, value in zip(mart.rows["year"], mart.rows["value"], strict=True)
    )


@pytest.mark.parametrize(
    ("unpublished", "file", "named"),
    [
        pytest.param(
            NOT_THERE, "finance/voted_vs_executed.parquet", "'finance'", id="file-not-there"
        ),
        pytest.param(
            MartRef("core", "macro_fr", ("year", "growth", "debt")),
            "core/macro_fr.parquet",
            "growth, debt",
            id="columns-not-there",
        ),
    ],
)
def test_a_section_shows_the_rows_of_its_mart_or_a_message_while_it_is_not_published(
    tmp_path: Path,
    own_marts: Path,
    caplog: pytest.LogCaptureFixture,
    unpublished: MartRef,
    file: str,
    named: str,
) -> None:
    def content(marts: Marts) -> Content:
        return Content(
            sections=(
                Section("Solde", mart_blocks(marts, year_rows, PUBLISHED)),
                Section("Emplois", mart_blocks(marts, year_rows, unpublished)),
                Section("Ensemble", mart_blocks(marts, year_rows, PUBLISHED, unpublished)),
            )
        )

    build_site(Site(home.PAGE, (fixture_page(content, PUBLISHED, unpublished),)), tmp_path)

    html = (tmp_path / "essai.html").read_text(encoding="utf-8")
    sections = re.findall(r'<section id="[^"]*">\n<h2>(.*?)</h2>\n(.*?)</section>', html, re.DOTALL)
    assert [(name, re.findall(r"<p>(.*?)</p>", body)) for name, body in sections] == [
        ("Solde", ["2020 = 7.5", "2021 = 2.0"]),
        ("Emplois", [MESSAGE]),
        ("Ensemble", [MESSAGE]),
    ]
    (warning,) = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
    assert f"'{unpublished.dataset}'" in warning
    assert str(own_marts / file) in warning
    assert named in warning


@pytest.mark.parametrize(
    ("publish", "ref", "former", "name"),
    [
        pytest.param(
            publish_growth_forecasts, FORECASTS, "growth_error", "growth_gap", id="forecasts"
        ),
        pytest.param(
            publish_highlights,
            HIGHLIGHTS,
            "growth_error_points",
            "growth_gap_points",
            id="highlights",
        ),
    ],
)
def test_a_file_with_the_former_name_of_a_column_gives_the_same_rows_as_with_its_new_name(
    own_marts: Path, publish: Callable[[Path], None], ref: MartRef, former: str, name: str
) -> None:
    page = fixture_page(lambda marts: Content(), ref)
    publish(own_marts)
    renamed = read_marts(page)[ref]
    path = own_marts / ref.dataset / f"{ref.table}.parquet"
    table = pq.read_table(path)
    older = table.rename_columns({name: former}).replace_schema_metadata(table.schema.metadata)
    pq.write_table(older, path)

    found = read_marts(page)[ref]

    assert former in pq.read_schema(path).names
    assert renamed is not None and found is not None
    pd.testing.assert_frame_equal(found.rows, renamed.rows)


def test_the_menu_and_the_home_page_name_a_page_whose_mart_is_not_published(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    page = fixture_page(lambda marts: Content(mart_blocks(marts, year_rows, NOT_THERE)), NOT_THERE)
    monkeypatch.setattr(securite, "PAGE", page)

    build_site(Site(home.PAGE, (page,)), tmp_path)

    html = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert '<li><a href="essai.html">Une page d’essai</a></li>' in html
    assert '<p id="une-page-d-essai"><a href="essai.html">Une page d’essai</a>' in html
    assert MESSAGE in (tmp_path / "essai.html").read_text(encoding="utf-8")


@pytest.mark.parametrize(
    "answer",
    [
        pytest.param(LocalEntryNotFoundError("no answer"), id="hub-does-not-answer"),
        pytest.param(Path(__file__), id="file-that-is-not-parquet"),
    ],
)
def test_a_mart_that_cannot_be_read_stops_the_build_before_it_writes_a_file(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    answer: Path | Exception,
) -> None:
    monkeypatch.delenv(MARTS_DIR_ENV)
    use_hub(monkeypatch, answer)
    page = fixture_page(lambda marts: Content(), NOT_THERE)
    monkeypatch.setattr(build, "SITE", Site(home.PAGE, (page,)))
    folder = tmp_path / "site"

    assert main([str(folder)]) == 1

    (error,) = [r.getMessage() for r in caplog.records if r.levelno == logging.ERROR]
    assert "'finance'" in error
    assert "data/voted_vs_executed.parquet" in error
    assert not folder.exists()


def test_a_page_that_reads_a_column_that_it_does_not_name_fails(tmp_path: Path) -> None:
    only_year = MartRef("core", "macro_fr", ("year",))
    page = fixture_page(lambda marts: Content(mart_blocks(marts, year_rows, only_year)), only_year)

    with pytest.raises(KeyError, match="value"):
        build_site(Site(home.PAGE, (page,)), tmp_path)


def test_a_part_that_changes_a_column_leaves_the_rows_of_the_next_part() -> None:
    def in_thousands(mart: Mart) -> tuple[Block, ...]:
        mart.rows["value"] = mart.rows["value"] / 1000
        return year_rows(mart)

    marts = read_marts(fixture_page(lambda marts: Content(), PUBLISHED))

    assert mart_blocks(marts, in_thousands, PUBLISHED) == (
        Paragraph("2020 = 0.0075"),
        Paragraph("2021 = 0.002"),
    )
    assert mart_blocks(marts, year_rows, PUBLISHED) == (
        Paragraph("2020 = 7.5"),
        Paragraph("2021 = 2.0"),
    )
