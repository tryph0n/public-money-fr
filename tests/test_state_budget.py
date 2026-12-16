import dataclasses
from pathlib import Path

import pytest

from core.sources.manifest import load_manifest
from core.tables.build import BuildError
from core.tables.state_budget import CHANGES, EXECUTION_G1, NOTE_613, assemble, builders

EXECUTION = Path(__file__).parent / "fixtures" / "execution_2010_2012"
VOTED = Path(__file__).parent / "fixtures" / "voted_2010_2014"


def copy_of(source_id: str, new_id: str):
    return dataclasses.replace(load_manifest()[source_id], id=new_id)


def test_an_execution_2010_2012_source_with_no_credit_type_fails_and_is_named() -> None:
    source_id = "execution-2011-bg-xx"
    manifest = {source_id: copy_of("execution-2011-bg-ae", source_id)}
    with pytest.raises(BuildError, match=source_id):
        assemble({source_id: [EXECUTION / "bg_ae_2011_long.json"]}, manifest)


def test_the_build_function_reads_the_entries_that_it_is_given() -> None:
    source_id = "execution-2012-cp"
    entry = dataclasses.replace(load_manifest()[source_id], first_year=2011, last_year=2011)
    build = builders()[0].build
    table = build({source_id: [EXECUTION / "cp_2012.json"]}, {source_id: entry})
    assert set(table["year"]) == {2011}
    assert set(table["source_id"]) == {source_id}


def test_a_voted_annex_of_2010_2014_takes_its_year_from_the_manifest_entry() -> None:
    manifest = load_manifest()
    table = assemble({"voted-2013-ba": [VOTED / "ba_2012.json"]}, manifest)
    assert set(table["year"]) == {2013}
    assert set(table["source_id"]) == {"voted-2013-ba"}


def test_two_sources_with_ae_of_the_same_year_and_part_fail_naming_both(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    manifest = load_manifest()
    other = "execution-2012-ae-other"
    manifest[other] = copy_of("execution-2012-ae", other)
    monkeypatch.setitem(EXECUTION_G1, other, EXECUTION_G1["execution-2012-ae"])
    files = {"execution-2012-ae": [EXECUTION / "cp_2012.json"], other: [EXECUTION / "cp_2012.json"]}
    with pytest.raises(BuildError) as error:
        assemble(files, manifest)
    assert (
        "year 2012, stage executed, budget part BG, credit type AE, "
        "sources execution-2012-ae and execution-2012-ae-other"
    ) in str(error.value)


def test_ae_from_one_source_and_cp_from_another_are_not_an_overlap() -> None:
    manifest = load_manifest()
    files = {
        "execution-2011-bg-ae": [EXECUTION / "bg_ae_2011_long.json"],
        "execution-2011-bg-cp": [EXECUTION / "bg_cp_2010.json"],
    }
    table = assemble(files, manifest)
    pairs = set(zip(table["source_id"], table["credit_type"], strict=True))
    assert pairs == {("execution-2011-bg-ae", "AE"), ("execution-2011-bg-cp", "CP")}
    assert set(table["year"]) == {2011}
    assert set(table["budget_part"]) == {"BG"}
    assert set(table["stage"]) == {"executed"}


@pytest.mark.parametrize("source_id", sorted(NOTE_613))
def test_the_note_on_programme_613_names_the_producer_and_the_file_of_its_source(
    source_id: str,
) -> None:
    source = load_manifest()[source_id]
    note = CHANGES[source_id]
    names = [source.access["dataset_id"], *source.access.get("files", [])]
    assert NOTE_613[source_id] in note
    assert "Direction du budget" in note
    assert any(name in note for name in names)
    assert "programme 613" in note
