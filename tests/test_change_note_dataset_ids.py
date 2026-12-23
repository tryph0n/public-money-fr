import re

import pytest

from core.sources.manifest import load_manifest
from core.tables.bill_2024_2025 import DATASETS
from core.tables.bill_sources import SOURCES
from core.tables.build import registered_builders
from core.tables.nomenclature_builder import MISSION_LISTS

#: The datasets that the notes name and the project does not fetch, so no manifest entry holds
#: them: two of the voted staff of 2013 by ministry and the attachment dataset of the PLF 2012.
NOT_FETCHED = {
    "lfi-2013-dotation-ba-en-etp-par-ministere",
    "lfi-2013-dotation-bg-en-etp-par-ministere",
    "projet-de-loi-de-finances-pour-2012-plf-2012-donnees-des-annexes-projet-annuel-d",
}
_AFTER_DATASET = re.compile(r"\bdatasets?\s+([\w-]+)")
_OBJECT_ID = re.compile(r"[0-9a-f]{24}")


def typed_dataset_ids(note: str) -> list[str]:
    """Give each dataset id that a note types as the word right after `dataset(s)`.

    A word counts as an id when it holds a hyphen or is an object id of 24 hex characters;
    the other words (`of`, `gives`) are text.
    """
    return [
        word for word in _AFTER_DATASET.findall(note) if "-" in word or _OBJECT_ID.fullmatch(word)
    ]


@pytest.mark.parametrize(
    ("note", "ids"),
    [
        ("the dataset lfi-2012-x, then", ["lfi-2012-x"]),
        ("datasets\n5369989fa3a729239d204feb (LFI)", ["5369989fa3a729239d204feb"]),
        ("the dataset of 2013 gives carry-overs", []),
        ("datasets a-b and c-d", ["a-b"]),
        ("no id here", []),
    ],
    ids=["hyphen id", "object id after a line break", "other words", "first of two", "none"],
)
def test_a_note_types_an_id_only_as_the_word_after_dataset(note: str, ids: list[str]) -> None:
    assert typed_dataset_ids(note) == ids


def test_each_dataset_id_that_a_change_note_types_is_one_of_the_manifest() -> None:
    known = {source.access.get("dataset_id") for source in load_manifest().values()}
    typed = {
        dataset_id
        for builder in registered_builders()
        for note in builder.changes.values()
        for dataset_id in typed_dataset_ids(note)
    }
    assert NOT_FETCHED <= typed
    assert not NOT_FETCHED & known
    broken = [
        f"{builder.table}, {source_id}: {dataset_id}"
        for builder in registered_builders()
        for source_id, note in builder.changes.items()
        for dataset_id in typed_dataset_ids(note)
        if dataset_id not in known | NOT_FETCHED
    ]
    assert not broken


@pytest.mark.parametrize(
    "typed",
    [
        MISSION_LISTS,
        DATASETS,
        {s: bill.mission_dataset for s, bill in SOURCES.items() if bill.mission_dataset},
    ],
    ids=["MISSION_LISTS", "DATASETS", "mission_dataset"],
)
def test_each_dataset_id_that_the_code_types_is_the_one_of_its_own_source(
    typed: dict[str, str],
) -> None:
    manifest = load_manifest()
    assert typed
    assert {source_id: manifest[source_id].access["dataset_id"] for source_id in typed} == typed
