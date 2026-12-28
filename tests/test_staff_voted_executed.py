"""Tests of the table `staff_voted_executed` (project 2, dataset `finance`)."""

import pandas as pd
import pytest

from projects.public_finance.staff_voted_executed import staff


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


def test_a_year_with_one_stage_keeps_its_value_and_gives_the_reason() -> None:
    mart = build(
        [
            employment_row("voted", 10.0, programme="176"),
            employment_row("executed", 9.0, programme="176"),
            employment_row("voted", 291.0, programme="147"),
        ]
    )
    row = mart.set_index("programme_code").loc["147"]
    assert row["voted"] == 291.0 and pd.isna(row["executed"])
    assert pd.isna(row["gap_fte"]) and pd.isna(row["gap_pct"])
    assert row["no_gap_reason"] == "no_executed_row"
