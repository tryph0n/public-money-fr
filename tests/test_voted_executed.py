"""The figures of the page « Dépenses : voté et exécuté »: totals, programmes named under them,
the path from the vote to the opened credits."""

from decimal import Decimal
from pathlib import Path

import pandas as pd
import pytest

from tests.voted_executed_support import read_marts
from web import voted_executed as ve


@pytest.fixture(scope="module")
def marts(tmp_path_factory: pytest.TempPathFactory) -> tuple[pd.DataFrame, pd.DataFrame]:
    programmes, titles = read_marts(Path(tmp_path_factory.mktemp("marts")))
    return ve.prepare(programmes.rows), ve.prepare(titles.rows)


def total_of(rows: pd.DataFrame, year: int, part: str) -> ve.Total:
    return next(t for t in ve.totals(rows) if (t.year, t.part) == (year, part))


def test_the_last_complete_year_is_the_last_where_the_general_budget_has_both_stages(
    marts: tuple[pd.DataFrame, pd.DataFrame],
) -> None:
    rows, _ = marts
    only_voted = rows[~((rows["year"] == 2025) & (rows["executed"].notna()))]

    assert ve.last_complete_year(rows) == 2025
    assert ve.last_complete_year(only_voted) == 2024


def test_a_total_adds_every_row_and_names_the_programmes_with_one_stage(
    marts: tuple[pd.DataFrame, pd.DataFrame],
) -> None:
    rows, _ = marts

    total = total_of(rows, 2024, "BG")

    assert (total.voted, total.executed, total.gap) == (
        Decimal("208000000.00"),
        Decimal("226000000.00"),
        Decimal("18000000.00"),
    )
    assert [(p.code, p.voted, p.executed) for p in total.voted_only] == [
        ("152", Decimal("10000000.00"), None)
    ]
    assert [(p.code, p.voted, p.executed) for p in total.executed_only] == [
        ("153", None, Decimal("5000000.00"))
    ]
    assert [(p.code, p.voted, p.executed) for p in total.voted_zero] == [
        ("154", Decimal("0.00"), Decimal("7000000.00"))
    ]


@pytest.mark.parametrize(
    ("year", "part", "voted", "executed", "gap", "refunds"),
    [
        (2010, "BG", "100000000.00", "110000000.00", None, False),
        (2024, "CAS", "10000000.00", None, None, False),
        (2023, "BG", "240000000.00", "240000000.00", "0.00", True),
        (2025, "BG", "170000000.00", "168000000.00", "-2000000.00", False),
    ],
    ids=["year-2010", "part-with-no-executed", "refunds-held", "refunds-absent"],
)
def test_a_total_has_no_gap_where_a_stage_is_missing_and_says_whether_it_holds_refunds(
    marts: tuple[pd.DataFrame, pd.DataFrame],
    year: int,
    part: str,
    voted: str,
    executed: str | None,
    gap: str | None,
    refunds: bool,
) -> None:
    rows, _ = marts

    total = total_of(rows, year, part)

    assert total.voted == Decimal(voted)
    assert total.executed == (Decimal(executed) if executed else None)
    assert total.gap == (Decimal(gap) if gap else None)
    assert total.refunds is refunds


def test_a_part_without_a_stage_gets_a_note_that_says_so(
    marts: tuple[pd.DataFrame, pd.DataFrame],
) -> None:
    rows, _ = marts

    assert ve.part_notes(total_of(rows, 2024, "CAS")) == [ve.NO_VALUE_REASONS["no_executed_part"]]
    assert ve.part_notes(total_of(rows, 2025, "BG")) == []
    assert ve.part_notes(total_of(rows, 2010, "BG")) == [ve.VOTED_2010_TOTALS["general"]]


def test_a_programme_whose_gap_compares_two_sets_of_title_groups_is_found(
    marts: tuple[pd.DataFrame, pd.DataFrame],
) -> None:
    rows, by_title = marts

    assert ve.one_sided_groups(by_title, rows) == {
        (2025, "BG", "151"): [("T2", "voted", Decimal("20000000.00"))]
    }


def test_a_path_is_broken_beyond_one_euro_and_a_path_with_no_vote_that_closes_is_not(
    marts: tuple[pd.DataFrame, pd.DataFrame],
) -> None:
    rows, _ = marts

    paths = ve.path_rows(rows)
    broken = ve.broken_paths(paths)

    missing = {r.programme_code: r.missing for r in ve.each(paths)}
    assert missing["200"] == Decimal("0.50")
    assert missing["161"] == Decimal("0.00")
    assert {r.programme_code: r.missing for r in ve.each(broken)} == {
        "160": Decimal("10000000.00"),
        "162": Decimal("-10000000.00"),
    }


def test_a_programme_of_two_families_lists_both_and_a_family_without_label_takes_the_fallback(
    marts: tuple[pd.DataFrame, pd.DataFrame],
) -> None:
    rows, _ = marts
    two = pd.concat(
        [rows, rows[rows["programme_code"] == "150"].assign(mission_family="Family Z")],
        ignore_index=True,
    )
    two.loc[two["mission_family"] == "Family Z", "mission_label"] = None

    listed = ve.programmes(two).set_index("programme_code")["families"]
    names = ve.families(two, {"Family Z": "Plan de relance"})

    assert listed["150"] == ("Family A", "Family Z")
    assert names["Family Z"] == "Plan de relance"
    assert names["Family A"] == "Éducation"


def holes(
    year: int, part: str, *rows: tuple[str, str | None, str | None, str | None]
) -> pd.DataFrame:
    """Programme rows `(code, voted, executed, no_gap_reason)` of one year and part, in euros."""
    return ve.prepare(
        pd.DataFrame(
            {
                "year": year,
                "budget_part": part,
                "programme_code": [r[0] for r in rows],
                "programme_label": "Programme",
                "voted": [None if r[1] is None else Decimal(r[1]) for r in rows],
                "executed": [None if r[2] is None else Decimal(r[2]) for r in rows],
                "no_gap_reason": [r[3] for r in rows],
            }
        )
    )


@pytest.mark.parametrize(
    ("group", "part", "notes"),
    [
        pytest.param(
            holes(2010, "BG", ("150", "5", "6", "voted_2010")),
            "BG",
            [ve.VOTED_2010_TOTALS["general"]],
            id="general-budget-2010-says-what-the-file-leaves-out",
        ),
        pytest.param(
            holes(2010, "CAS", ("760", "5", "6", "voted_2010")),
            "CAS",
            [ve.NO_VALUE_REASONS["voted_2010"]],
            id="another-part-2010",
        ),
        pytest.param(
            holes(2010, "BG", ("315", None, "6", "voted_2010")),
            "Economic recovery plan 2009",
            [ve.VOTED_2010_TOTALS["recovery"]],
            id="mission-2010-that-the-file-leaves-out",
        ),
        pytest.param(
            holes(2016, "BA", ("612", "5", None, "no_executed_part")),
            "BA",
            [ve.NO_VALUE_REASONS["no_executed_part"]],
            id="line-with-no-spending-in-the-files",
        ),
        pytest.param(
            holes(2015, "CAS", ("760", None, "5", "no_voted_part")),
            "CAS",
            [ve.NO_VALUE_REASONS["no_voted_part"]],
            id="line-with-no-vote-in-the-files",
        ),
        pytest.param(
            holes(2018, "BG", ("337", "5", None, "no_executed_row")),
            "Mission",
            [],
            id="mission-with-a-zero-is-not-a-hole",
        ),
    ],
)
def test_a_total_says_what_the_files_lack_only_where_its_rows_carry_that_reason(
    group: pd.DataFrame, part: str, notes: list[str]
) -> None:
    assert ve.part_notes(ve.summarise(group, int(group["year"][0]), part)) == notes


def test_a_programme_with_a_zero_amount_is_not_named_under_a_total() -> None:
    group = holes(
        2016,
        "BG",
        ("100", "0", None, "no_executed_row"),
        ("101", "7", None, "no_executed_row"),
        ("102", None, "0", "no_voted_row"),
    )

    total = ve.summarise(group, 2016, "BG")

    assert [i.code for i in total.voted_only] == ["101"]
    assert total.executed_only == ()


def test_a_total_gives_the_amount_by_which_the_voted_file_is_above_the_law() -> None:
    annex = holes(
        2010,
        "BA",
        ("611", "5", None, "no_executed_part"),
        ("613", "5", None, "no_executed_part"),
        ("614", "5", None, "no_executed_part"),
    )
    elsewhere = holes(2015, "BA", ("613", "5", None, "no_executed_part"))

    assert ve.summarise(annex, 2010, "BA").above_the_law == Decimal(143_155_948)
    assert ve.summarise(elsewhere, 2015, "BA").above_the_law is None
