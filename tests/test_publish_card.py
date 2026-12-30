import dataclasses
import re
import unicodedata
from pathlib import Path
from urllib.parse import urlparse

import pytest
import yaml

from core.publish import publisher
from core.publish.card import (
    CATALOGUE_URL,
    DATA_ERROR_URL,
    DOCS_URL,
    CardError,
    build_card,
    duties_of,
    source_page,
)
from core.publish.dataset_text import (
    DATASET_TEXTS,
    MODEL_URL,
    DatasetText,
    ExampleQuery,
    GlossaryEntry,
    Statement,
)
from core.publish.licence_duties import CC_BY_4_URL
from core.publish.versions import Entry
from core.sources.manifest import Source, load_manifest
from core.tables.build import load_builders
from core.tables.writer import TableMetadata
from tests.publish_support import AMECO, COMMIT, NOTE, write_macro
from tests.test_publish_publisher import (
    CRPA,
    LFI,
    write_commitments,
)

ROOT = Path(__file__).parent.parent
TEXT = DatasetText("A summary.", display_name="Test card", default_table="macro_fr")
HUB = "https://huggingface.co/datasets/sam-bot/public-money-core"


@pytest.fixture
def manifest() -> dict[str, Source]:
    return load_manifest()


def metadata(
    sources: tuple[str, ...], changes: dict[str, str] | None = None
) -> list[TableMetadata]:
    notes = {AMECO: NOTE} if changes is None and AMECO in sources else changes or {}
    return [TableMetadata("macro_fr", sources, "2026-11-26", COMMIT, notes)]


def front_matter(card: str) -> dict[str, object]:
    head, _, _ = card.removeprefix("---\n").partition("---\n")
    data = yaml.safe_load(head)
    assert isinstance(data, dict)
    return data


@pytest.mark.usefixtures("test_tables_text")
def test_card_metadata_has_the_licence_and_one_config_per_table(
    tmp_path: Path, manifest: dict[str, Source]
) -> None:
    paths = [write_macro(tmp_path / "a.parquet"), write_commitments(tmp_path / "b.parquet")]
    card = publisher.prepare("core", paths, manifest).files["README.md"].decode()
    assert front_matter(card) == {
        "license": "etalab-2.0",
        "language": ["fr"],
        "pretty_name": "Public Money FR: French State budget tables (core)",
        "configs": [
            {"config_name": "fiscal_commitments", "data_files": "data/fiscal_commitments.parquet"},
            {
                "config_name": "macro_fr",
                "data_files": "data/macro_fr.parquet",
                "default": True,
            },
        ],
    }
    assert card.count("---\n") == 2
    assert "\n# Public Money FR: French State budget tables (core)\n" in card
    assert "[public-money-core](https://huggingface.co/datasets/sam-bot/public-money-core)" in card


def test_card_lists_inputs_producers_licences_and_build_date(manifest: dict[str, Source]) -> None:
    card = build_card("sam-bot/public-money-core", metadata((AMECO, CRPA, LFI)), manifest, TEXT)
    for source_id in (AMECO, CRPA, LFI):
        source = manifest[source_id]
        assert source.id in card
        assert source.title in card
        assert source.producer in card
        assert source.licence.url in card
    assert "Creative Commons Attribution 4.0 International (CC BY 4.0)" in card
    assert "Licence Ouverte (Etalab)" in card
    assert "2026-11-26" in card
    assert "| macro_fr | data/macro_fr.parquet | 2026-11-26 |" in card


def test_card_gives_the_last_update_that_the_producer_states(
    manifest: dict[str, Source],
) -> None:
    card = build_card("sam-bot/public-money-core", metadata((AMECO, CRPA, LFI)), manifest, TEXT)
    for source_id in (AMECO, CRPA, LFI):
        last_update = manifest[source_id].last_update
        assert last_update is not None
        assert f"| [{last_update.date.isoformat()}]({last_update.url}) |" in card
    assert "| [2019-03-21](https://data.economie.gouv.fr/api/explore/v2.1/" in card
    assert (
        "- stability-programme-france-2016: date of its last update 2016-04-13, stated at "
        "https://commission.europa.eu/document/download/88e1f5dd-24e8-4047-a10a-121f88753ccc_fr"
        "?filename=european-semester-stability-programme_france_2016_fr.pdf "
        '(Cover page of the document: "Version adoptée en Conseil des Ministres du 13 Avril '
        '2016")'
    ) in card.splitlines()
    assert "date of its last update 2026-11-26" not in card


def test_card_refuses_an_input_with_no_date_of_last_update(manifest: dict[str, Source]) -> None:
    undated = {**manifest, AMECO: dataclasses.replace(manifest[AMECO], last_update=None)}
    with pytest.raises(CardError, match=rf"no date of last update.*: {AMECO}$"):
        build_card("sam-bot/public-money-core", metadata((AMECO,)), undated, TEXT)


def test_card_gives_the_attachment_date_of_the_plrg_input(manifest: dict[str, Source]) -> None:
    card = build_card(
        "sam-bot/public-money-core", metadata(("plrg-2024-execution",)), manifest, TEXT
    )
    assert "[2025-04-29](https://data.economie.gouv.fr/api/explore/v2.1/" in card
    assert "2024-04-17" not in card


def test_card_for_a_cc_by_input_gives_the_material_and_the_builder_notes(
    manifest: dict[str, Source],
) -> None:
    card = build_card("sam-bot/public-money-core", metadata((AMECO,)), manifest, TEXT)
    source = manifest[AMECO]
    block = card.split("## Inputs under CC BY 4.0\n", 1)[1].split("\n## ", 1)[0]
    assert "- Credit: European Commission, DG Economic and Financial Affairs" in block
    assert (
        "- Notice of the licensor: © European Union, 1995-2026. Disclaimer: see the section "
        '"Disclaimer" of https://commission.europa.eu/legal-notice_en.'
    ) in block.splitlines()
    assert f"- Material: [{source.title}]({source.access['download_url']})" in block
    assert f"- Licence: [CC BY 4.0]({CC_BY_4_URL}), stated at {source.licence.url}" in block
    assert "- Modified by this project: see Changes made by this project, macro_fr" in block
    assert "Disclaimer for" not in card
    assert f"\n- {NOTE}\n" in card.split("## Changes made by this project\n", 1)[1]


def test_cc_by_block_has_no_notice_line_when_the_entry_gives_none(
    manifest: dict[str, Source],
) -> None:
    licence = dataclasses.replace(manifest[AMECO].licence, notice=None)
    bare = {**manifest, AMECO: dataclasses.replace(manifest[AMECO], licence=licence)}
    card = build_card("sam-bot/public-money-core", metadata((AMECO,)), bare, TEXT)
    assert "- Credit: European Commission" in card
    assert "Notice of the licensor" not in card


def test_card_for_an_input_with_no_licence_gives_its_basis_and_no_changes_section(
    manifest: dict[str, Source],
) -> None:
    card = build_card("sam-bot/public-money-core", metadata((CRPA,)), manifest, TEXT)
    assert "Basis of the reuse: Articles L321-1 and L322-1" in card
    assert "No licence declared" in card
    assert "notspecified" not in card
    assert "Changes made by this project" not in card


def undeclared(source: Source, basis: str) -> Source:
    licence = dataclasses.replace(source.licence, name="notspecified", basis=basis)
    return dataclasses.replace(source, licence=licence)


def test_inputs_with_the_same_basis_share_it_and_a_different_basis_stands_apart(
    manifest: dict[str, Source],
) -> None:
    changed = {
        **manifest,
        LFI: undeclared(manifest[LFI], "Article\nL321-1,  only."),
        PLR2015: undeclared(manifest[PLR2015], "Article L321-1, only."),
        "voted-2020": undeclared(manifest["voted-2020"], "Article L322-1."),
    }
    card = build_card(
        "sam-bot/public-money-core", metadata((CRPA, LFI, PLR2015, "voted-2020")), changed, TEXT
    )
    section = card.split("## Inputs with no declared licence\n", 1)[1].split("\n## ", 1)[0]
    lines = section.splitlines()
    assert section.count("Basis of the reuse: Article L321-1, only.") == 1
    assert section.count("Basis of the reuse: Article L322-1.") == 1
    first = lines.index(
        "No licence declared by the producer. Basis of the reuse: Article L321-1, only."
    )
    assert [line.split(":")[0] for line in lines[first + 2 : first + 4]] == [
        "- lfi-2019-voted",
        "- plr-2015-execution",
    ]
    assert "date of its last update" in lines[first + 2]
    assert lines[first + 2].count("lfi-2019-voted") == 1
    for source_id in (LFI, PLR2015, "voted-2020", CRPA):
        assert changed[source_id].producer not in section
        assert changed[source_id].title not in section


def test_card_lists_only_the_inputs_of_its_tables(manifest: dict[str, Source]) -> None:
    card = build_card("sam-bot/public-money-core", metadata((AMECO,)), manifest, TEXT)
    assert CRPA not in card
    assert "L322-1" not in card


def test_card_refuses_a_source_that_the_manifest_lacks(manifest: dict[str, Source]) -> None:
    with pytest.raises(CardError, match="nope"):
        build_card("sam-bot/public-money-core", metadata(("nope",)), manifest, TEXT)


PLR2015 = "plr-2015-execution"


@pytest.mark.parametrize(
    ("source_id", "page"),
    [
        (AMECO, "https://ec.europa.eu/economy_finance/db_indicators/ameco/documents/ameco16.zip"),
        (
            CRPA,
            "https://commission.europa.eu/publications/2016-european-semester-national-plans-france_en",
        ),
        (
            LFI,
            "https://data.economie.gouv.fr/explore/dataset/loi-de-finances-initiale-pour-2019-lfi-2019-1/",
        ),
        (PLR2015, "https://www.data.gouv.fr/datasets/57559e6c88ee382aa2640390/"),
    ],
)
def test_input_row_links_the_page_of_the_source_and_the_licence(
    manifest: dict[str, Source], source_id: str, page: str
) -> None:
    source = manifest[source_id]
    card = build_card("sam-bot/public-money-core", metadata((source_id,)), manifest, TEXT)
    row = next(
        line for line in card.splitlines() if line.startswith("| [") and f"({source_id}) |" in line
    )
    assert row.startswith(f"| [{source.title}]({page}) ({source_id}) | ")
    assert f" | {source.producer} | {source.first_year}" in row
    assert f"]({source.licence.url}) | [" in row


def core_tables() -> list[TableMetadata]:
    return [
        TableMetadata(b.table, b.source_ids, "2026-11-26", COMMIT, dict(b.changes))
        for b in load_builders()
        if b.dataset == "core"
    ]


def test_each_distinct_note_of_core_is_on_a_line_of_its_own_once_under_its_table(
    manifest: dict[str, Source],
) -> None:
    tables = core_tables()
    card = build_card("sam-bot/public-money-core", tables, manifest, DATASET_TEXTS["core"])
    assert "## Notices on the inputs" not in card
    changes = card.split("## Changes made by this project\n", 1)[1]
    lines = changes.splitlines()
    for table in tables:
        start = lines.index(f"### {table.table}")
        end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("### ")), None)
        under = [re.sub(r"\\(.)", r"\1", line) for line in lines[start:end]]
        for note in {" ".join(note.split()) for note in table.changes.values()}:
            assert under.count(f"- {note}") == 1
    for table in tables:
        assert all(f"- {table.table}:" not in line for line in lines)


def test_a_note_of_several_inputs_is_printed_once_with_the_sorted_ids(
    manifest: dict[str, Source],
) -> None:
    note = "One   note\nfor both."
    tables = [
        TableMetadata("macro_fr", (CRPA, AMECO), "2026-11-26", COMMIT, {CRPA: note, AMECO: note})
    ]
    card = build_card("sam-bot/public-money-core", tables, manifest, TEXT)
    changes = card.split("## Changes made by this project\n", 1)[1].split("## Contact\n", 1)[0]
    assert changes == f"\n### macro_fr\n\nInputs: {AMECO}, {CRPA}\n\n- One note for both.\n\n"


def test_a_note_is_escaped_so_that_the_hub_shows_the_text_as_given(
    manifest: dict[str, Source],
) -> None:
    note = "Keeps <programme> and **bold** with_underscore, #1 & `code` | cell [x]"
    card = build_card(
        "sam-bot/public-money-core", metadata((AMECO,), {AMECO: note}), manifest, TEXT
    )
    assert (
        r"- Keeps \<programme\> and \*\*bold\*\* with\_underscore, \#1 \& \`code\` \| cell \[x\]"
        in card.splitlines()
    )


def test_card_text_does_not_depend_on_the_order_of_tables_or_notes(
    manifest: dict[str, Source],
) -> None:
    text = dataclasses.replace(TEXT, default_table="b_table")
    one = TableMetadata(
        "a_table", (AMECO, CRPA), "d", COMMIT, {AMECO: "Z note.", CRPA: "A note."}, ("k",)
    )
    two = TableMetadata("b_table", (AMECO,), "d", COMMIT, {AMECO: "B note."}, ("k",))
    reversed_one = dataclasses.replace(one, changes={CRPA: "A note.", AMECO: "Z note."})
    first = build_card("sam-bot/public-money-core", [one, two], manifest, text)
    second = build_card("sam-bot/public-money-core", [two, reversed_one], manifest, text)
    assert first == second


def test_tables_section_gives_the_key_of_a_table_in_keys_and_no_input_ids(
    manifest: dict[str, Source],
) -> None:
    tables = [TableMetadata("state_budget_lines", (LFI,), "2026-11-26", COMMIT)]
    text = dataclasses.replace(TEXT, default_table="state_budget_lines")
    card = build_card("sam-bot/public-money-core", tables, manifest, text)
    section = card.split("## Tables\n", 1)[1].split("\n## ", 1)[0]
    rows = {line.split(" | ")[0]: line for line in section.splitlines() if line.startswith("| ")}
    assert rows["| state_budget_lines"].endswith(
        "| One row for each combination of `year`, `budget_part`, `programme_code`, "
        "`title_group`, `stage`, `credit_type` |"
    )
    assert LFI not in section
    assert (
        "(https://public-money-fr.readthedocs.io/en/latest/_generated/data_dictionary.html)"
        in section
    )


def test_a_project_table_says_what_one_row_is_from_the_key_in_its_metadata(
    manifest: dict[str, Source],
) -> None:
    tables = [
        TableMetadata("macro_fr", (AMECO,), "2026-11-26", COMMIT, {AMECO: NOTE}),
        TableMetadata(
            "mart_example", (AMECO,), "2026-11-26", COMMIT, {AMECO: NOTE}, ("year", "code")
        ),
    ]
    card = build_card("sam-bot/public-money-core", tables, manifest, TEXT)
    section = card.split("## Tables\n", 1)[1].split("\n## ", 1)[0]
    assert (
        "| mart_example | data/mart_example.parquet | 2026-11-26 | "
        "One row for each combination of `year`, `code` |"
    ) in section


def test_a_project_table_with_no_key_makes_the_card_refuse_and_name_it(
    manifest: dict[str, Source],
) -> None:
    tables = [
        TableMetadata("macro_fr", (AMECO,), "2026-11-26", COMMIT, {AMECO: NOTE}),
        TableMetadata("mart_example", (AMECO,), "2026-11-26", COMMIT, {AMECO: NOTE}),
    ]
    with pytest.raises(
        CardError, match="mart_example is not a shared table and its file gives no key"
    ):
        build_card("sam-bot/public-money-core", tables, manifest, TEXT)


def test_card_shows_the_summary_after_the_title_and_each_statement_under_its_heading(
    manifest: dict[str, Source],
) -> None:
    plain = build_card("sam-bot/public-money-core", metadata((CRPA,)), manifest, TEXT)
    assert plain.split("\n# Test card\n\n", 1)[1].startswith("A summary.\n")
    assert "Personal data" not in plain
    text = dataclasses.replace(
        TEXT, statements=(Statement("Personal data", "Names of candidates."),)
    )
    card = build_card("sam-bot/public-money-core", metadata((CRPA,)), manifest, text)
    assert "\n## Personal data\n\nNames of candidates.\n" in card


@pytest.mark.parametrize(
    ("text", "missing"),
    [
        (None, "no summary"),
        (dataclasses.replace(TEXT, summary="  \n"), "no summary"),
        (dataclasses.replace(TEXT, display_name="  "), "no display name"),
    ],
    ids=["no text", "blank summary", "blank display name"],
)
def test_card_refuses_a_dataset_with_no_summary_or_display_name(
    manifest: dict[str, Source], text: DatasetText | None, missing: str
) -> None:
    with pytest.raises(CardError, match=rf"public-money-finance has {missing}"):
        build_card("sam-bot/public-money-finance", metadata((CRPA,)), manifest, text)


@pytest.mark.parametrize("default", ["", "other_table"], ids=["none", "not a table of the card"])
def test_card_refuses_a_default_table_that_is_not_one_of_its_tables(
    manifest: dict[str, Source], default: str
) -> None:
    text = dataclasses.replace(TEXT, default_table=default)
    with pytest.raises(CardError, match=rf"public-money-finance.*{default!r}.*macro_fr"):
        build_card("sam-bot/public-money-finance", metadata((CRPA,)), manifest, text)


def test_every_dataset_of_a_builder_has_a_display_name_and_a_default_table_it_writes() -> None:
    builders = load_builders()
    assert builders
    missing = {b.dataset for b in builders if b.dataset not in DATASET_TEXTS}
    assert not missing
    for name, text in DATASET_TEXTS.items():
        tables = {b.table for b in builders if b.dataset == name}
        assert text.summary.strip(), name
        assert text.display_name.strip(), name
        assert text.display_name != f"public-money-{name}", name
        assert text.default_table in tables, name


@pytest.mark.parametrize("dataset", sorted(DATASET_TEXTS))
def test_summary_gives_no_year_range_and_no_count(dataset: str) -> None:
    summary = DATASET_TEXTS[dataset].summary
    assert not re.search(r"\d", summary)
    count_word = r"\b(one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)\b"
    assert not re.search(count_word, summary, flags=re.IGNORECASE)


def query_rule_breaks(query: ExampleQuery) -> list[str]:
    breaks = []
    if not query.sql.startswith("SELECT"):
        breaks.append("sql does not start at SELECT")
    if "hf://" in query.sql or ".parquet" in query.sql:
        breaks.append("sql holds a path")
    if re.search(r"\d", query.sql):
        breaks.append("sql holds a digit")
    if re.search(r"\d", re.sub(r"\]\([^)]*\)", "]", query.note)):
        breaks.append("note holds a digit outside its links")
    return breaks


@pytest.mark.parametrize(
    ("sql", "note", "breaks"),
    [
        ("SELECT a FROM lines;", "Groups by stage. See [model](https://x/y2.html#a1).", []),
        (
            "WITH t AS (SELECT 1) SELECT * FROM t;",
            "",
            ["sql does not start at SELECT", "sql holds a digit"],
        ),
        ("SELECT * FROM 'hf://datasets/x/y';", "", ["sql holds a path"]),
        ("SELECT * FROM 'a.parquet';", "", ["sql holds a path"]),
        ("SELECT a FROM lines WHERE year = 2024;", "", ["sql holds a digit"]),
        ("SELECT a FROM lines;", "Gives 3 stages.", ["note holds a digit outside its links"]),
    ],
    ids=["clean", "not a select", "hf path", "parquet path", "year", "figure in the note"],
)
def test_example_query_rules_catch_a_path_a_figure_and_a_query_that_is_not_a_select(
    sql: str, note: str, breaks: list[str]
) -> None:
    assert query_rule_breaks(ExampleQuery(sql=sql, note=note)) == breaks


def test_the_example_query_of_each_dataset_text_follows_the_rules_of_example_query() -> None:
    queries = {n: t.example_query for n, t in DATASET_TEXTS.items() if t.example_query}
    assert "core" in queries
    assert {n: query_rule_breaks(q) for n, q in queries.items()} == {n: [] for n in queries}


def test_core_summary_names_the_staff_table_and_gives_its_unit_apart_from_the_euros() -> None:
    summary = DATASET_TEXTS["core"].summary
    assert "state_employment" in summary
    assert "(ETPT), not euros" in summary
    sentences = [s for s in re.split(r"(?<=\.) ", summary) if "euros" in s]
    assert sentences
    assert all("staff" in s or "ETPT" in s or "budget lines" in s for s in sentences)
    assert not re.search(r"\bAll (the )?(values|amounts)\b", summary)


def test_core_glossary_defines_etpt_and_the_ceiling_of_authorised_jobs() -> None:
    meanings = {e.term: e.meaning for e in DATASET_TEXTS["core"].glossary}
    assert "full-time equivalent worked" in meanings["ETPT"]
    assert "plafond des autorisations d'emplois" in meanings["ceiling of authorised jobs"]


def test_core_summary_names_each_producer_and_site_of_the_inputs_of_core(
    manifest: dict[str, Source],
) -> None:
    summary = DATASET_TEXTS["core"].summary
    organisations = {
        "DGFiP": "Direction générale des finances publiques",
        "Direction du budget": "Direction du budget",
        "Ministères économiques et financiers": "Ministères économiques et financiers",
        "European Commission": "European Commission",
        "Insee": "Insee",
        "Eurostat": "Eurostat",
        "French government": "French government",
        "French Parliament": "French Parliament",
    }
    sources = {s for b in load_builders() if b.dataset == "core" for s in b.source_ids}
    assert {b.table for b in load_builders() if b.dataset == "core"} >= {"state_employment"}
    for source_id in sources:
        source = manifest[source_id]
        host = urlparse(source_page(source)).netloc.removeprefix("www.")
        assert host in summary, source_id
        organisation = next(
            (name for start, name in organisations.items() if source.producer.startswith(start)),
            None,
        )
        assert organisation, (source_id, source.producer)
        assert organisation in summary, source_id


def test_licence_section_names_the_dataset_licence_and_what_a_reuser_names(
    manifest: dict[str, Source],
) -> None:
    card = build_card("sam-bot/public-money-core", metadata((CRPA,)), manifest, TEXT)
    section = card.split("## Licence\n", 1)[1].split("\n## ", 1)[0]
    assert (
        "[Licence Ouverte 2.0 (Etalab)](https://github.com/etalab/licence-ouverte/blob/master/LO.md)"
        in section
    )
    assert "(https://huggingface.co/datasets/sam-bot/public-money-core)" in section
    assert 'build date of the table (column "Built on" of Tables)' in section
    assert 'The column "Licence of the input" of Inputs gives the licence of each input' in section
    assert "not an official publication of the producers" in section


def test_card_sections_come_in_the_documented_order(manifest: dict[str, Source]) -> None:
    text = dataclasses.replace(
        TEXT,
        statements=(Statement("Personal data", "Names."),),
        glossary=(GlossaryEntry("AE", "a term"),),
        versions=(Entry("0.9.0", ("First version.",), {}),),
    )
    card = build_card("sam-bot/public-money-core", metadata((AMECO, CRPA)), manifest, text)
    headings = [line for line in card.splitlines() if line.startswith("## ")]
    assert headings == [
        "## Links",
        "## Tables",
        "## Licence",
        "## Use the data",
        "## Versions",
        "## Personal data",
        "## Inputs",
        "## Inputs under CC BY 4.0",
        "## Inputs with no declared licence",
        "## Changes made by this project",
        "## Glossary",
        "## Contact",
    ]


def test_card_links_the_repository_the_docs_the_catalogue_and_the_coverage_page_after_the_summary(
    manifest: dict[str, Source],
) -> None:
    card = build_card("sam-bot/public-money-core", metadata((CRPA,)), manifest, TEXT)
    assert "Source code and documentation" not in card
    assert "Source code:" not in card
    after_summary = card.split("\nA summary.\n\n", 1)[1]
    assert after_summary.startswith(
        "## Links\n\n"
        "- Repository: https://github.com/tryph0n/public-money-fr\n"
        "- Documentation: https://public-money-fr.readthedocs.io/en/latest/\n"
        "- Data catalogue: https://public-money-fr.readthedocs.io/en/latest/catalogue.html\n"
        "- Coverage and quality: "
        "https://public-money-fr.readthedocs.io/en/latest/_generated/coverage.html\n\n"
        "## Tables\n"
    )


def test_card_ends_with_the_contact_section_for_the_data_error_form_and_the_issues(
    manifest: dict[str, Source],
) -> None:
    card = build_card("sam-bot/public-money-core", metadata((AMECO,)), manifest, TEXT)
    contact = card.rsplit("\n## ", 1)[1]
    assert contact.startswith("Contact\n")
    assert (
        "https://github.com/tryph0n/public-money-fr/issues/new?template=data-error.yml\n" in contact
    )
    assert contact.endswith("https://github.com/tryph0n/public-money-fr/issues\n")


def test_the_form_that_the_contact_links_is_in_the_issue_templates() -> None:
    link = re.search(r"issues/new\?template=([\w.-]+)", DATA_ERROR_URL)
    assert link
    assert (ROOT / ".github" / "ISSUE_TEMPLATE" / link.group(1)).is_file()


def heading_ids(source: str) -> set[str]:
    """The ids that Sphinx gives the headings of a Markdown page (docutils rule, no docutils)."""
    ids = set()
    for heading in re.findall(r"^#{1,6} (.+)$", source, flags=re.MULTILINE):
        folded = unicodedata.normalize("NFKD", heading.lower()).encode("ascii", "ignore").decode()
        ids.add(re.sub(r"[^a-z0-9]+", "-", folded).lstrip("-0123456789").strip("-"))
    return ids


def docs_page_exists(url: str) -> bool:
    page, _, anchor = url.removeprefix(DOCS_URL).partition("#")
    stem = page.removesuffix(".html")
    if page == "":
        return True
    if anchor:
        source = ROOT / "docs" / f"{stem}.md"
        return source.is_file() and anchor in heading_ids(source.read_text())
    return any((ROOT / "docs" / f"{stem}{ext}").is_file() for ext in (".md", ".rst"))


@pytest.mark.parametrize(
    ("url", "exists"),
    [
        (CATALOGUE_URL, True),
        (DOCS_URL, True),
        (f"{DOCS_URL}state_budget_model.html#grain-and-columns", True),
        (f"{DOCS_URL}state_budget_model.html#grain", False),
        (f"{DOCS_URL}renamed_page.html", False),
    ],
    ids=["catalogue", "root", "page with anchor", "page without the anchor", "page with no source"],
)
def test_docs_page_check_finds_a_source_file_and_an_anchor_for_a_page_and_none_for_a_renamed_one(
    url: str, exists: bool
) -> None:
    assert docs_page_exists(url) is exists


def test_the_docs_links_of_the_card_the_texts_and_the_notes_name_pages_of_docs() -> None:
    texts = [CATALOGUE_URL, *(n for b in load_builders() for n in b.changes.values())]
    for text in DATASET_TEXTS.values():
        if text.example_query:
            texts.extend([text.example_query.sql, text.example_query.note])
        texts.extend([text.summary, text.glossary_footer])
        texts.extend(statement.text for statement in text.statements)
        texts.extend(entry.meaning for entry in text.glossary)
    urls = [u for text in texts for u in re.findall(rf"{re.escape(DOCS_URL)}[^\s<>)]*", text)]
    assert CATALOGUE_URL in urls
    assert MODEL_URL in urls
    assert f"{MODEL_URL}#grain-and-columns" in urls
    assert [u for u in urls if not docs_page_exists(u)] == []


def test_glossary_of_core_follows_the_changes_and_gives_the_terms_the_card_uses(
    manifest: dict[str, Source],
) -> None:
    card = build_card("sam-bot/public-money-core", core_tables(), manifest, DATASET_TEXTS["core"])
    section = card.split("\n## Glossary\n", 1)[1].split("\n## Contact\n", 1)[0]
    terms = [line.split("**")[1] for line in section.splitlines() if line.startswith("- **")]
    assert terms == [
        *("mission", "programme", "AE", "CP", "LFI", "LFR", "LFG", "PLF", "RAP", "ETPT"),
        *("T2", "title group", "BG", "BA", "CAS", "CCF", "general government"),
        *("PLR", "ETP", "ceiling of authorised jobs"),
    ]
    assert card.index("## Changes made by this project") < card.index("## Glossary")
    assert (
        "- **LFI**: loi de finances initiale (initial finance law): the finance law of the year, "
        "as Parliament voted it"
    ) in section.splitlines()
    assert (
        "- **AE**: autorisations d'engagement: the ceiling of the legal commitments of the year"
        in section
    )
    assert section.rstrip().endswith(
        "The page [State budget model]"
        "(https://public-money-fr.readthedocs.io/en/latest/state_budget_model.html) "
        "defines the columns and their values in full."
    )


def test_card_has_no_glossary_heading_when_the_text_has_no_entry(
    manifest: dict[str, Source],
) -> None:
    card = build_card("sam-bot/public-money-core", metadata((CRPA,)), manifest, TEXT)
    assert "Glossary" not in card


def test_the_note_of_nomenclature_gives_the_url_of_the_model_page_and_the_card_keeps_it_bare(
    manifest: dict[str, Source],
) -> None:
    card = build_card("sam-bot/public-money-core", core_tables(), manifest, DATASET_TEXTS["core"])
    url = "https://public-money-fr.readthedocs.io/en/latest/state_budget_model.html"
    changes = card.split("## Changes made by this project\n", 1)[1]
    assert any(
        line.startswith("- ") and line.endswith(f"page: {url}") for line in changes.splitlines()
    )


def use_section(card: str) -> str:
    return card.split("## Use the data\n", 1)[1].split("\n## ", 1)[0]


def code_blocks(section: str, language: str) -> list[str]:
    return re.findall(rf"```{language}\n(.*?)\n```", section, flags=re.DOTALL)


def test_use_section_reads_the_default_table_at_the_path_of_the_upload(
    manifest: dict[str, Source],
) -> None:
    path = "hf://datasets/other/another-card/data/macro_fr.parquet"
    card = build_card("other/another-card", metadata((AMECO,)), manifest, TEXT)
    section = use_section(card)
    assert code_blocks(section, "sql") == [f"SELECT * FROM '{path}' LIMIT 10;"]
    assert code_blocks(section, "python") == [
        f'import pandas as pd\n\ndf = pd.read_parquet("{path}", dtype_backend="pyarrow")'
    ]
    assert all("*" not in found for found in re.findall(r"hf://\S+", section))


@pytest.mark.usefixtures("test_tables_text")
def test_the_card_that_prepare_uploads_reads_the_table_it_uploads(
    tmp_path: Path, manifest: dict[str, Source]
) -> None:
    paths = [write_macro(tmp_path / "a.parquet")]
    upload = publisher.prepare("core", paths, manifest)
    card = upload.files["README.md"].decode()
    path = "hf://datasets/sam-bot/public-money-core/data/macro_fr.parquet"
    assert path in code_blocks(use_section(card), "python")[0]
    assert "data/macro_fr.parquet" in upload.files


def test_use_section_of_core_gives_the_example_query_as_written_with_no_figure(
    manifest: dict[str, Source],
) -> None:
    card = build_card("sam-bot/public-money-core", core_tables(), manifest, DATASET_TEXTS["core"])
    section = use_section(card)
    path = "hf://datasets/sam-bot/public-money-core/data/state_budget_lines.parquet"
    assert code_blocks(section, "sql") == [
        f"WITH lines AS (\n    SELECT * FROM '{path}'\n)\n"
        "SELECT stage, sum(amount_eur) AS total_eur\n"
        "FROM lines\n"
        "WHERE credit_type = 'CP' AND budget_part = 'BG' AND year = (SELECT max(year) FROM lines)\n"
        "GROUP BY stage\n"
        "ORDER BY stage;"
    ]
    assert "\\" not in section
    assert not re.search(r"\d{4}", section.replace("0.10.3", "").replace("1.2.0", ""))
    assert f"({MODEL_URL}#grain-and-columns)" in section


def test_use_section_names_the_default_table_and_reads_a_version_at_its_tag_or_a_commit(
    manifest: dict[str, Source],
) -> None:
    text = dataclasses.replace(TEXT, versions=(Entry("2.1.0", ("A change.",), {}),))
    section = use_section(
        build_card("sam-bot/public-money-core", metadata((AMECO,)), manifest, text)
    )
    assert "loads `macro_fr` when no subset is given" in section
    assert "hf://datasets/sam-bot/public-money-core@v2.1.0/data/macro_fr.parquet" in section
    assert "(#versions)" in section
    assert f"]({HUB}/commits/main)" in section


def test_use_section_of_a_text_with_no_version_has_no_tag(manifest: dict[str, Source]) -> None:
    section = use_section(
        build_card("sam-bot/public-money-core", metadata((AMECO,)), manifest, TEXT)
    )
    assert "@v" not in section
    assert f"]({HUB}/commits/main)" in section


def test_input_of_kind_url_file_links_the_page_of_its_entry(manifest: dict[str, Source]) -> None:
    page = "https://www.insee.fr/fr/statistiques/serie/001711531"
    access = {
        "kind": "url_file",
        "download_url": "https://bdm.insee.fr/series/sdmx/data/DEMO?lastNObservations=1",
        "file_name": "demo.xml",
        "page_url": page,
    }
    patched = {**manifest, AMECO: dataclasses.replace(manifest[AMECO], access=access)}
    card = build_card("sam-bot/public-money-core", metadata((AMECO,)), patched, TEXT)
    assert f"[{patched[AMECO].title}]({page})" in card
    assert "sdmx/data/DEMO" not in card


EUROSTAT = "eurostat-long-term-rate"
EUROSTAT_LICENCE = (
    "Reuse of Eurostat statistical data authorised with acknowledgement of the source "
    "(Commission Decision 2011/833/EU)"
)
DISCLAIMER_LINE = (
    "Disclaimer for eurostat-long-term-rate: The changes that this project made to these data "
    "are the sole responsibility of this project; Eurostat bears no responsibility for them."
)


def under_licence(manifest: dict[str, Source], source_id: str, name: str) -> dict[str, Source]:
    source = manifest[source_id]
    licence = dataclasses.replace(source.licence, name=name)
    return {**manifest, source_id: dataclasses.replace(source, licence=licence)}


@pytest.mark.parametrize(
    ("source_id", "licence"),
    [
        (AMECO, "Creative Commons Attribution 4.0 International (CC BY 4.0)"),
        (EUROSTAT, EUROSTAT_LICENCE),
    ],
    ids=["cc-by", "eurostat"],
)
def test_card_refuses_an_input_whose_licence_asks_for_changes_when_a_table_gives_no_note(
    manifest: dict[str, Source], source_id: str, licence: str
) -> None:
    with pytest.raises(CardError) as error:
        build_card("sam-bot/public-money-core", metadata((source_id,), changes={}), manifest, TEXT)
    assert str(error.value) == (
        f"{source_id} is under {licence}, which asks that changes be indicated, but these "
        "tables give no change note for it: macro_fr"
    )


def test_card_prints_the_eurostat_disclaimer_once_with_the_input_id(
    manifest: dict[str, Source],
) -> None:
    card = build_card(
        "sam-bot/public-money-core",
        metadata((EUROSTAT,), changes={EUROSTAT: NOTE}),
        manifest,
        TEXT,
    )
    section = card.split("## Changes made by this project\n", 1)[1].split("\n## ", 1)[0]
    assert card.count(DISCLAIMER_LINE) == 1
    assert DISCLAIMER_LINE in section.splitlines()
    assert section.index(DISCLAIMER_LINE) < section.index("### macro_fr")
    assert "## Inputs under CC BY 4.0" not in card


def test_a_second_input_under_the_eurostat_licence_needs_a_note_and_shares_the_disclaimer(
    manifest: dict[str, Source],
) -> None:
    both = under_licence(manifest, CRPA, EUROSTAT_LICENCE)
    sources = (CRPA, EUROSTAT)
    with pytest.raises(CardError, match=rf"^{CRPA} is under {re.escape(EUROSTAT_LICENCE)}"):
        build_card(
            "sam-bot/public-money-core",
            metadata(sources, changes={EUROSTAT: NOTE}),
            both,
            TEXT,
        )
    card = build_card(
        "sam-bot/public-money-core",
        metadata(sources, changes={EUROSTAT: NOTE, CRPA: NOTE}),
        both,
        TEXT,
    )
    assert card.count("sole responsibility of this project") == 1
    assert f"Disclaimer for {EUROSTAT}, {CRPA}: The changes" in card


def test_card_refuses_an_input_whose_licence_has_no_record(manifest: dict[str, Source]) -> None:
    odbl = "Open Data Commons Open Database License (ODbL)"
    patched = under_licence(manifest, AMECO, odbl)
    with pytest.raises(CardError) as error:
        build_card("sam-bot/public-money-core", metadata((AMECO,)), patched, TEXT)
    message = str(error.value)
    assert AMECO in message
    assert odbl in message
    assert "core/publish/licence_duties.py" in message


def test_only_the_odbl_licence_of_the_manifest_has_no_record_of_duties(
    manifest: dict[str, Source],
) -> None:
    unrecorded = set()
    for source in manifest.values():
        try:
            duties_of(source)
        except CardError:
            unrecorded.add(source.licence.name)
    assert unrecorded == {"Open Data Commons Open Database License (ODbL)"}


@pytest.mark.parametrize(
    ("record", "message"),
    [
        ({"change_note": True, "share_alike": True}, "not known: share_alike"),
        ({"disclaimer": ""}, "disclaimer with no text"),
        ({"disclaimer": "  \n"}, "disclaimer with no text"),
        ({"disclaimer": True}, "disclaimer with no text"),
        ({"change_note": ""}, "not True or False"),
    ],
    ids=[
        "unknown-duty",
        "empty-disclaimer",
        "blank-disclaimer",
        "disclaimer-not-text",
        "change-note-not-bool",
    ],
)
def test_a_record_with_an_unknown_duty_or_no_disclaimer_text_is_refused(
    manifest: dict[str, Source], record: dict[str, str | bool], message: str
) -> None:
    patched = under_licence(manifest, AMECO, "Made-up licence")
    with pytest.raises(CardError, match=rf"'Made-up licence'.*{message}"):
        build_card(
            "sam-bot/public-money-core",
            metadata((AMECO,)),
            patched,
            TEXT,
            {"Made-up licence": record},
        )


def test_a_made_up_licence_gets_its_duties_through_the_record_only(
    manifest: dict[str, Source],
) -> None:
    patched = under_licence(manifest, AMECO, "Made-up licence")
    change = {"Made-up licence": {"change_note": True}}
    with pytest.raises(CardError, match="Made-up licence, which asks that changes"):
        build_card("sam-bot/public-money-core", metadata((AMECO,), {}), patched, TEXT, change)
    disclaimer = {"Made-up licence": {"disclaimer": "Nobody answers for this."}}
    card = build_card(
        "sam-bot/public-money-core", metadata((AMECO,), {}), patched, TEXT, disclaimer
    )
    assert f"Disclaimer for {AMECO}: Nobody answers for this.\n" in card


def test_the_check_and_the_disclaimer_follow_the_record_not_the_licence_name(
    manifest: dict[str, Source],
) -> None:
    no_duty: dict[str, dict[str, str | bool]] = {
        "Creative Commons Attribution 4.0 International (CC BY 4.0)": {},
        EUROSTAT_LICENCE: {},
    }
    card = build_card(
        "sam-bot/public-money-core",
        metadata((AMECO, EUROSTAT), changes={}),
        manifest,
        TEXT,
        no_duty,
    )
    assert "## Changes made by this project" not in card


@pytest.mark.parametrize("dataset", ["core", "finance"])
def test_text_of_a_dataset_with_tables_says_that_its_tables_hold_no_personal_data(
    dataset: str,
) -> None:
    statements = {s.heading: s.text for s in DATASET_TEXTS[dataset].statements}
    assert statements["Personal and sensitive information"].startswith(
        "The tables hold no personal data"
    )


def test_card_gives_its_version_and_lists_the_versions_newest_first(
    manifest: dict[str, Source],
) -> None:
    versions = (
        Entry("0.9.0", ("First version.",), {}),
        Entry("2.0.0", ("Table t, column a: removed.", "Column b is now c."), {}),
    )
    text = dataclasses.replace(TEXT, versions=versions)

    card = build_card("sam-bot/public-money-core", metadata((AMECO,)), manifest, text)

    assert "\nVersion: 2.0.0 (" in card
    section = card.partition("\n## Versions\n")[2].partition("\n## ")[0]
    assert "Semantic Versioning 2.0.0" in section
    assert section.index("### 2.0.0") < section.index("### 0.9.0")
    assert "- Table t, column a: removed.\n- Column b is now c.\n" in section
    assert "- First version.\n" in section


def test_card_of_a_dataset_with_no_version_has_no_section_versions(
    manifest: dict[str, Source],
) -> None:
    card = build_card("sam-bot/public-money-core", metadata((AMECO,)), manifest, TEXT)

    assert "## Versions" not in card
    assert "Version:" not in card
