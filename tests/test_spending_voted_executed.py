"""Tests of the table `spending_voted_executed` (project 2, dataset `finance`)."""

from decimal import Decimal

import pandas as pd
import pytest

from projects.public_finance.spending_voted_executed import (
    PROGRAMME_KEY,
    PROGRAMME_SCHEMA,
    SCHEMA,
    spending,
    stage_amounts,
)


def line(
    stage: str,
    amount: str,
    *,
    year: int = 2024,
    part: str = "BG",
    programme: str = "176",
    title: str = "other",
    credit: str = "CP",
    basis: str = "budget",
    source: str = "file-a",
) -> dict[str, object]:
    return {
        "year": year,
        "budget_part": part,
        "programme_code": programme,
        "title_group": title,
        "stage": stage,
        "credit_type": credit,
        "basis": basis,
        "amount_eur": Decimal(amount),
        "source_id": source,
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


def build(lines: list[dict[str, object]], *, by_title_group: bool = True) -> pd.DataFrame:
    keys = {(r["year"], r["budget_part"], r["programme_code"]) for r in lines}
    frame = pd.DataFrame(lines).astype({"year": "int16"})
    labels = nomenclature(*sorted(keys)).astype({"year": "int16"})
    return spending(frame, labels, by_title_group=by_title_group)


def one_row(lines: list[dict[str, object]]) -> dict[str, object]:
    [row] = build(lines).to_dict("records")
    return row


def test_gap_is_exact_and_the_percent_divides_by_the_absolute_voted_amount() -> None:
    row = one_row([line("voted", "-0.10"), line("executed", "-0.40")])
    assert row["gap_eur"] == Decimal("-0.30")
    assert row["gap_pct"] == -300.0
    assert pd.isna(row["no_gap_reason"])


def test_a_voted_amount_of_zero_gives_the_gap_in_euros_and_no_percent() -> None:
    row = one_row([line("voted", "0.00"), line("executed", "12.50")])
    assert row["gap_eur"] == Decimal("12.50")
    assert pd.isna(row["gap_pct"])
    assert row["no_gap_reason"] == "voted_zero"


@pytest.mark.parametrize(
    ("stages", "reason"),
    [
        (["voted"], "no_executed_part"),
        (["executed"], "no_voted_part"),
        (["amending_laws"], "no_voted_no_executed"),
    ],
    ids=["voted-only", "executed-only", "neither-stage"],
)
def test_a_missing_stage_is_not_zero_and_leaves_both_gaps_null(
    stages: list[str], reason: str
) -> None:
    row = one_row([line(stage, "100.00") for stage in stages])
    assert pd.isna(row["gap_eur"])
    assert pd.isna(row["gap_pct"])
    assert row["no_gap_reason"] == reason


def test_a_programme_with_no_row_and_a_part_with_no_row_have_two_reasons() -> None:
    result = build(
        [
            line("voted", "1.00", programme="100"),
            line("executed", "1.00", programme="100"),
            line("voted", "1.00", programme="101"),
            line("executed", "1.00", programme="102"),
            line("voted", "1.00", year=2016, part="BA", programme="612"),
            line("executed", "1.00", year=2016, part="BG", programme="100"),
            line("voted", "1.00", year=2015, part="CAS", programme="760"),
        ]
    )
    reasons = {
        (r["year"], r["budget_part"], r["programme_code"]): r["no_gap_reason"]
        for r in result.to_dict("records")
    }
    assert reasons == {
        (2024, "BG", "100"): None,
        (2024, "BG", "101"): "no_executed_row",
        (2024, "BG", "102"): "no_voted_row",
        (2016, "BA", "612"): "no_executed_part",
        (2016, "BG", "100"): "no_voted_part",
        (2015, "CAS", "760"): "no_executed_part",
    }


@pytest.mark.parametrize(
    ("year", "part", "programme", "expected"),
    [
        (2010, "BG", "176", (None, None, "voted_2010")),
        (2010, "CAS", "722", (None, None, "voted_2010")),
        (2010, "CAS", "723", (None, None, "voted_2010")),
        (2010, "CAS", "724", (Decimal("10.00"), 10.0, None)),
        (2010, "CCF", "176", (Decimal("10.00"), 10.0, None)),
        (2011, "BG", "176", (Decimal("10.00"), 10.0, None)),
    ],
    ids=["bg-2010", "cas-722", "cas-723", "other-cas", "ccf-2010", "bg-2011"],
)
def test_gaps_of_2010_are_null_for_the_budget_general_and_programmes_722_723_only(
    year: int, part: str, programme: str, expected: tuple[object, object, str | None]
) -> None:
    row = one_row(
        [
            line("voted", "100.00", year=year, part=part, programme=programme),
            line("executed", "110.00", year=year, part=part, programme=programme),
        ]
    )
    assert (row["voted"], row["executed"]) == (Decimal("100.00"), Decimal("110.00"))
    gap = (row["gap_eur"], row["gap_pct"], row["no_gap_reason"])
    assert tuple(None if pd.isna(x) else x for x in gap) == expected


def test_a_programme_with_an_unsplit_stage_is_compared_on_its_total() -> None:
    result = build(
        [
            line("voted", "100.00", title="unsplit"),
            line("executed", "70.00", title="T2"),
            line("executed", "50.00", title="other"),
        ]
    )
    [row] = result.to_dict("records")
    assert row["title_group"] == "unsplit"
    assert (row["voted"], row["executed"], row["gap_eur"]) == (
        Decimal("100.00"),
        Decimal("120.00"),
        Decimal("20.00"),
    )


def test_a_row_gives_the_basis_and_the_source_of_each_amount() -> None:
    row = one_row(
        [
            line("voted", "10.00", basis="pdf_extraction", source="pdf-file"),
            line("executed", "10.00", source="exec-file"),
        ]
    )
    assert (row["voted_basis"], row["executed_basis"]) == ("pdf_extraction", "budget")
    assert (row["voted_source_id"], row["executed_source_id"]) == ("pdf-file", "exec-file")


def test_the_path_stages_are_kept_in_cp_and_null_where_a_part_has_no_row() -> None:
    result = build(
        [
            line("voted", "10.00", part="BA", programme="612"),
            line("amending_laws", "2.00", part="BA", programme="612"),
            line("opened", "12.00", part="BA", programme="612"),
            line("amending_laws", "9.00", part="BA", programme="612", credit="AE"),
            line("bill", "8.00", part="BA", programme="612"),
        ]
    )
    [row] = result.to_dict("records")
    assert row["amending_laws"] == Decimal("2.00")
    assert row["opened"] == Decimal("12.00")
    assert pd.isna(row["carried_over"])
    assert pd.isna(row["funds_attached"])


def test_the_mart_has_the_columns_and_types_of_its_schema_and_one_row_per_key() -> None:
    result = build(
        [
            line("voted", "10.00", title="T2"),
            line("voted", "5.00", title="other"),
            line("executed", "4.00", title="T2"),
            line("voted", "7.00", programme="177"),
        ]
    )
    SCHEMA.validate(result)
    assert result[["programme_code", "title_group"]].values.tolist() == [
        ["176", "T2"],
        ["176", "other"],
        ["177", "other"],
    ]


def test_a_programme_with_no_nomenclature_row_stops_the_build() -> None:
    lines = pd.DataFrame([line("voted", "1.00")])
    with pytest.raises(ValueError, match="no nomenclature row for the programmes \\['176'\\]"):
        spending(lines, nomenclature((2023, "BG", "176")))


def test_stages_of_one_programme_with_two_bases_stop_the_build() -> None:
    lines = pd.DataFrame(
        [line("voted", "1.00", title="T2"), line("voted", "1.00", basis="pdf_extraction")]
    ).astype({"year": "int16"})
    with pytest.raises(ValueError, match="several bases"):
        stage_amounts(lines, PROGRAMME_KEY)


def test_the_programme_table_sums_the_title_groups_with_the_rules_of_the_programme() -> None:
    result = build(
        [
            line("voted", "0.00", title="T2"),
            line("voted", "100.00", title="other"),
            line("executed", "5.00", title="T2"),
            line("executed", "110.00", title="other"),
            line("funds_attached", "3.00", title="other"),
            line("voted", "50.00", programme="300", title="T2"),
            line("executed", "40.00", programme="300", title="T2"),
            line("executed", "10.00", programme="300", title="other"),
        ],
        by_title_group=False,
    )
    PROGRAMME_SCHEMA.validate(result)
    assert "title_group" not in result.columns
    rows = {r["programme_code"]: r for r in result.to_dict("records")}
    assert (rows["176"]["voted"], rows["176"]["executed"]) == (Decimal("100.00"), Decimal("115.00"))
    assert (rows["176"]["gap_eur"], rows["176"]["gap_pct"]) == (Decimal("15.00"), 15.0)
    assert rows["176"]["funds_attached"] == Decimal("3.00")
    assert (rows["300"]["voted"], rows["300"]["executed"]) == (Decimal("50.00"), Decimal("50.00"))
    assert rows["300"]["gap_eur"] == Decimal("0.00")


def test_the_title_group_table_keeps_the_zero_voted_group_that_the_programme_hides() -> None:
    result = build(
        [
            line("voted", "0.00", title="T2"),
            line("voted", "100.00", title="other"),
            line("executed", "5.00", title="T2"),
            line("executed", "110.00", title="other"),
        ]
    )
    t2 = result[result["title_group"] == "T2"].iloc[0]
    assert t2["gap_eur"] == Decimal("5.00")
    assert pd.isna(t2["gap_pct"])
    assert t2["no_gap_reason"] == "voted_zero"
