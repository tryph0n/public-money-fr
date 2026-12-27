"""Tests of the table `staff_voted_executed` (project 2, dataset `finance`)."""

import math

import pandas as pd
import pytest

from projects.public_finance.staff_voted_executed import builders, staff


def employment_row(
    stage: str, fte: float, *, year: int = 2023, part: str = "BG", programme: str = "176"
) -> dict[str, object]:
    return {
        "year": year,
        "budget_part": part,
        "programme_code": programme,
        "stage": stage,
        "fte": fte,
        "source_id": f"{stage}-{year}",
    }


def nomenclature(*keys: tuple[int, str, str]) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "year": year,
                "budget_part": part,
                "programme_code": programme,
                "programme_label": f"Programme {programme}",
                "mission_code": "AB",
                "mission_label": f"Mission {programme}",
                "mission_family": f"Family {programme}",
            }
            for year, part, programme in keys
        ]
    )


def build(rows: list[dict[str, object]]) -> pd.DataFrame:
    keys = {(r["year"], r["budget_part"], r["programme_code"]) for r in rows}
    return staff(pd.DataFrame(rows), nomenclature(*sorted(keys)))  # type: ignore[arg-type]


def test_a_programme_with_both_stages_has_a_gap_in_etpt_and_percent() -> None:
    # Programme 176 in 2023 (docs/test_1_vote_and_execution.md, "Staff").
    mart = build([employment_row("voted", 151019.79), employment_row("executed", 149687.47)])
    row = mart.iloc[0]
    assert row["voted"] == 151019.79 and row["executed"] == 149687.47
    assert row["gap_fte"] == pytest.approx(-1332.32)
    assert row["gap_pct"] == pytest.approx(-0.882, abs=1e-3)
    assert pd.isna(row["no_gap_reason"])
    assert (row["voted_source_id"], row["executed_source_id"]) == ("voted-2023", "executed-2023")


def test_other_stages_are_left_out() -> None:
    mart = build(
        [
            employment_row("bill", 999.0),
            employment_row("amendments", 5.0),
            employment_row("voted", 100.0),
            employment_row("executed", 90.0),
        ]
    )
    assert len(mart) == 1 and mart.iloc[0]["voted"] == 100.0


@pytest.mark.parametrize(
    ("rows", "voted", "executed", "reason"),
    [
        # Other programmes of the part have the stage: the programme itself lacks it.
        (
            [("voted", "176", 10.0), ("executed", "176", 9.0), ("voted", "147", 291.0)],
            291.0,
            None,
            "no_executed_row",
        ),
        (
            [("voted", "176", 10.0), ("executed", "176", 9.0), ("executed", "352", 0.67)],
            None,
            0.67,
            "no_voted_row",
        ),
        # No programme of the part has the stage in the year: the files do not cover it.
        ([("voted", "176", 10.0)], 10.0, None, "no_executed_part"),
        ([("executed", "176", 9.0)], None, 9.0, "no_voted_part"),
    ],
)
def test_a_year_with_one_stage_keeps_its_value_and_gives_the_reason(
    rows: list[tuple[str, str, float]], voted: float | None, executed: float | None, reason: str
) -> None:
    mart = build([employment_row(stage, fte, programme=code) for stage, code, fte in rows])
    row = mart.set_index("programme_code").loc[rows[-1][1]]
    if voted is None:
        assert pd.isna(row["voted"])
    else:
        assert row["voted"] == voted
    if executed is None:
        assert pd.isna(row["executed"])
    else:
        assert row["executed"] == executed
    assert pd.isna(row["gap_fte"]) and pd.isna(row["gap_pct"])
    assert row["no_gap_reason"] == reason


def test_a_voted_zero_gives_the_gap_in_etpt_but_not_in_percent() -> None:
    mart = build([employment_row("voted", 0.0), employment_row("executed", 0.0)])
    row = mart.iloc[0]
    assert row["gap_fte"] == 0.0 and math.isnan(row["gap_pct"])
    assert row["no_gap_reason"] == "voted_zero"


def test_a_programme_without_nomenclature_row_fails_the_build() -> None:
    employment = pd.DataFrame([employment_row("voted", 1.0, programme="999")])
    with pytest.raises(ValueError, match="999"):
        staff(employment, nomenclature((2023, "BG", "176")))


def test_the_builder_reads_the_two_shared_tables_and_no_file() -> None:
    (builder,) = builders()
    assert builder.table == "staff_voted_executed" and builder.dataset == "finance"
    assert {ref.table for ref in builder.reads} == {"state_employment", "nomenclature"}
    assert builder.source_ids == ()
