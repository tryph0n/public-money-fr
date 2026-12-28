import re

import pytest

from core.sources.manifest import load_manifest
from core.tables.build import registered_builders

_LABEL = re.compile(r"Source (\w+) \(")
_WORDS = {"gap", "limit", "error"}
_TEXT = r"(?:[^()]|\([^()]*\))*"
_PLACE = r"file|files|dataset|datasets|attachment|sheet|budget\.gouv\.fr|this source"
_NOTES = {
    (builder.table, source_id): note
    for builder in registered_builders()
    for source_id, note in builder.changes.items()
}


def _producers() -> set[str]:
    """Give the name of each producer in the manifest, without its parentheses or channel."""
    return {re.split(r" \(|, | on ", source.producer)[0] for source in load_manifest().values()}


def test_each_limit_of_a_source_names_its_producer_and_its_file_in_parentheses():
    producers = "|".join(re.escape(name) for name in sorted(_producers()))
    form = re.compile(rf"\((?:{producers}), {_TEXT}(?:{_PLACE}){_TEXT}\): ")
    broken = [
        f"{key}: {note[label.start() : label.end() + 80]!r}"
        for key, note in _NOTES.items()
        for label in _LABEL.finditer(note)
        if label.group(1) not in _WORDS or not form.match(note, label.end() - 1)
    ]
    assert not broken


def test_the_change_notes_hold_labels():
    assert sum(len(_LABEL.findall(note)) for note in _NOTES.values()) > 30


@pytest.mark.parametrize(
    ("source_id", "fault"),
    [("execution-2017", "#N/A"), ("voted-2023-credits", "4.0")],
)
def test_a_wrong_value_in_a_file_is_a_source_error(source_id, fault):
    note = _NOTES[("state_budget_lines", source_id)]
    assert re.search(rf"Source error \([^)]*\): [^.]*{re.escape(fault)}", note)


def test_no_change_note_gives_a_field_of_the_manifest():
    """The cards and the pages show the notes to readers who do not know the manifest."""
    assert [key for key, note in _NOTES.items() if "last_update" in note] == []
