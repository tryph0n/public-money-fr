from collections.abc import Mapping
from dataclasses import replace

import pandas as pd
import pytest

from core.publish.card import CardError
from core.publish.licence_duties import (
    CC_BY_4_NAME,
    ETALAB_V1_URL,
    EUROSTAT_DISCLAIMER,
    EUROSTAT_NAME,
    LICENCE_URL,
    REUSER_ASKS,
    ReuserAsk,
)
from core.publish.licences_page import NOT_PUBLISHED, licences_page
from core.sources.manifest import MANIFEST_DIR, NOT_DECLARED, Source, load_manifest, load_source
from core.tables.build import Builder, BuildError, load_builders

MODEL = load_source(MANIFEST_DIR / "voted-2018.yaml")


def never_run(files: Mapping[str, list[object]], sources: Mapping[str, Source]) -> pd.DataFrame:
    raise AssertionError("the page builds no table")


def builder(table: str, *source_ids: str, dataset: str = "core") -> Builder:
    return Builder(table, dataset, source_ids, never_run)  # type: ignore[arg-type]


def source(source_id: str, licence: str = "Licence Ouverte v2.0 (Etalab)", **fields: str) -> Source:
    return replace(MODEL, id=source_id, licence=replace(MODEL.licence, name=licence, **fields))


def sections(page: str) -> dict[str, str]:
    """Split the page by its licence sections, keyed by the heading."""
    parts = page.split("\n### ")[1:]
    return {part.split("\n", 1)[0]: part for part in parts}


def test_each_source_of_the_manifest_is_under_its_licence_name_with_its_catalogue_link() -> None:
    manifest = load_manifest()

    found = sections(licences_page(load_builders(), manifest))

    for item in manifest.values():
        name = "No licence declared" if item.licence.name == NOT_DECLARED else item.licence.name
        [section] = [text for heading, text in found.items() if name in heading]
        assert f"[{item.id}](catalogue/{item.id}.md)" in section
        assert "**What you do.**" in section


def test_the_two_names_of_the_licence_ouverte_1_share_a_section_apart_from_the_version_2() -> None:
    manifest = {
        "first": source("first", "Licence Ouverte (Etalab)"),
        "newer": source("newer", "Licence Ouverte v2.0 (Etalab)"),
        "other-name": source("other-name", "Licence Ouverte / Open Licence"),
    }

    found = sections(licences_page([], manifest))

    version_1 = found["Licence Ouverte (Etalab) and Licence Ouverte / Open Licence"]
    assert "[first](catalogue/first.md)" in version_1
    assert "[other-name](catalogue/other-name.md)" in version_1
    assert ETALAB_V1_URL in version_1
    assert LICENCE_URL not in version_1
    assert LICENCE_URL in found["Licence Ouverte v2.0 (Etalab)"]


def test_a_cc_by_input_names_each_table_that_reads_it_and_links_its_change_note() -> None:
    manifest = {"cc": source("cc", CC_BY_4_NAME), "other": source("other")}
    builders = [
        builder("lines", "cc", "other"),
        builder("totals", "cc", dataset="finance"),
        builder("plain", "other"),
    ]

    section = sections(licences_page(builders, manifest))[CC_BY_4_NAME]

    assert (
        "| [cc](catalogue/cc.md) | [`core/lines`](coverage-source-core-lines-cc), "
        "[`finance/totals`](coverage-source-finance-totals-cc) |"
    ) in section
    assert "plain" not in section
    assert (
        'sections "Inputs", "Inputs under CC BY 4.0" and "Changes made by this project"' in section
    )
    assert (
        "[public-money-core](https://huggingface.co/datasets/sam-bot/public-money-core)" in section
    )
    assert "public-money-finance" in section


def test_a_cc_by_input_that_no_table_reads_is_listed_after_the_change_table() -> None:
    manifest = {"cc": source("cc", CC_BY_4_NAME), "unread": source("unread", CC_BY_4_NAME)}

    section = sections(licences_page([builder("lines", "cc")], manifest))[CC_BY_4_NAME]

    assert "| [cc](catalogue/cc.md) |" in section
    assert f"Other sources: [unread](catalogue/unread.md) ({NOT_PUBLISHED})" in section


def test_a_change_note_licence_whose_sources_no_table_reads_has_no_empty_table() -> None:
    manifest = {"unread": source("unread", CC_BY_4_NAME)}

    section = sections(licences_page([], manifest))[CC_BY_4_NAME]

    assert "| Source |" not in section
    assert f"\nSources: [unread](catalogue/unread.md) ({NOT_PUBLISHED})" in section


def test_an_input_with_no_change_note_duty_lists_no_table() -> None:
    manifest = {"lo": source("lo")}

    section = sections(licences_page([builder("lines", "lo")], manifest))[
        "Licence Ouverte v2.0 (Etalab)"
    ]

    assert "Sources: [lo](catalogue/lo.md)\n" in section
    assert "coverage-source" not in section
    assert "ready credit text" not in section


def test_a_table_that_reads_a_table_names_the_inputs_of_the_table_it_reads_too() -> None:
    manifest = {"cc": source("cc", CC_BY_4_NAME)}
    base = builder("base", "cc")
    mart = Builder("mart", "finance", (), never_run, reads=(base.ref,))  # type: ignore[arg-type]

    section = sections(licences_page([base, mart], manifest))[CC_BY_4_NAME]

    assert "[`core/base`](coverage-source-core-base-cc)" in section
    assert "[`finance/mart`](coverage-source-finance-mart-cc)" in section


MADE_UP = "Made-up licence 9"
ASKS = {**REUSER_ASKS, MADE_UP: ReuserAsk("Do the made-up thing.", "Made-up, section 1", None)}


def test_a_source_that_a_table_reads_under_an_unrecorded_licence_stops_the_build() -> None:
    manifest = {"odbl": source("odbl", MADE_UP)}

    with pytest.raises(CardError, match=MADE_UP):
        licences_page([builder("lines", "odbl")], manifest, asks=ASKS)


def test_a_source_that_no_table_reads_is_listed_even_under_an_unrecorded_licence() -> None:
    manifest = {"odbl": source("odbl", MADE_UP)}

    section = sections(licences_page([], manifest, asks=ASKS))[MADE_UP]

    assert f"[odbl](catalogue/odbl.md) ({NOT_PUBLISHED})" in section
    assert "Do the made-up thing." in section


def test_a_licence_with_no_text_of_what_a_reuser_does_stops_the_build() -> None:
    manifest = {"odbl": source("odbl", MADE_UP)}

    with pytest.raises(CardError, match=f"{MADE_UP}.*REUSER_ASKS"):
        licences_page([], manifest)


def test_the_rbde_check_file_is_listed_as_published_by_no_table() -> None:
    manifest = load_manifest()

    page = licences_page(load_builders(), manifest)

    assert f"[rbde-2015-check](catalogue/rbde-2015-check.md) ({NOT_PUBLISHED})" in page


def test_a_source_that_a_table_reads_and_the_manifest_lacks_stops_the_build() -> None:
    with pytest.raises(BuildError, match="ghost"):
        licences_page([builder("lines", "ghost")], {})


def test_the_eurostat_disclaimer_is_printed_once_under_its_licence() -> None:
    manifest = {"eu1": source("eu1", EUROSTAT_NAME), "eu2": source("eu2", EUROSTAT_NAME)}

    page = licences_page([builder("lines", "eu1", "eu2")], manifest)

    assert page.count(EUROSTAT_DISCLAIMER) == 1
    assert (
        'sections "Inputs" and "Changes made by this project" of the card of'
        in sections(page)[EUROSTAT_NAME]
    )


def test_undeclared_inputs_with_one_basis_share_it_and_another_basis_stands_apart() -> None:
    manifest = {
        "a": source("a", NOT_DECLARED, basis="Basis one.", decision="Owner, day 1"),
        "b": source("b", NOT_DECLARED, basis="Basis  one.", decision="Owner, day 1"),
        "c": source("c", NOT_DECLARED, basis="Basis two.", decision="Owner, day 2"),
    }

    section = sections(licences_page([builder("lines", "a", "b", "c")], manifest))[
        "No licence declared"
    ]

    assert section.count("Basis of the reuse: Basis one.") == 1
    first, second = section.split("Basis of the reuse: Basis two.")
    assert "[a](catalogue/a.md)" in first
    assert "[b](catalogue/b.md)" in first
    assert "[c](catalogue/c.md)" in second
    assert "Decision: Owner, day 2" in second
    assert "<https://www.assemblee-nationale.fr/dyn/info-site> for" in section
    assert "<https://www.senat.fr/mentions-legales.html> for" in section
