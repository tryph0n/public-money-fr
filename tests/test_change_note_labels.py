import re

import pytest

from core.tables import revenue, state_budget

REVENUE = revenue.builders()[0].changes


@pytest.mark.parametrize(
    ("changes", "source_id", "label", "limit"),
    [
        (state_budget.CHANGES, "voted-2013-bg", "Source limit", "category in place of the title"),
        (state_budget.CHANGES, "voted-2014-bg", "Source gap", "no programme label"),
        (state_budget.CHANGES, "voted-2011-ba", "Source limit", "no title column"),
        (state_budget.CHANGES, "voted-2016", "Source gap", "no row for programme 762"),
        (state_budget.CHANGES, "voted-2016", "Source gap", "mission as a label, with no code"),
        (state_budget.CHANGES, "execution-2014", "Source gap", "mission as a label, with no code"),
        (state_budget.CHANGES, "execution-2017", "Source error", "spreadsheet error #N/A"),
        (state_budget.CHANGES, "execution-2020", "Source limit", "ends with footer rows"),
        (state_budget.CHANGES, "execution-2020", "Source gap", "no title and no category"),
        (state_budget.CHANGES, "voted-2020", "Source gap", "no title and no category"),
        (state_budget.CHANGES, "voted-2023-credits", "Source error", "hold 4.0 in every record"),
        (REVENUE, "execution-2023", "Source gap", "no level column"),
        (REVENUE, "execution-2025", "Source gap", "no voted or amending column"),
        (REVENUE, "execution-2025", "Source gap", "no level column"),
    ],
)
def test_each_limit_of_a_source_starts_with_its_label_and_names_the_producer_and_the_file(
    changes, source_id, label, limit
):
    passage = rf"{label} \((?P<where>[^)]+)\): [^.]*{re.escape(limit)}"
    found = re.search(passage, changes[source_id])
    assert found, f"{source_id}: no passage {label!r} about {limit!r}"
    assert re.search(r"Direction du budget|DGFiP|Ministères", found["where"])
    assert re.search(r"\.csv|\.xls|datasets? |this source", found["where"])


def test_the_voted_2023_note_of_the_dataset_card_labels_the_fault_and_the_choice_apart():
    note = state_budget.NOTE_VOTED_2023
    assert note.startswith("Source error (Direction du budget, dataset ")
    assert "Project choice: this project computes voted 2023" in note
