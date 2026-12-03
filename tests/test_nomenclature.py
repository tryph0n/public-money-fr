"""Tests of the build of the table `nomenclature` on small frames."""

from typing import Any

import pandas as pd
import pytest

from core.tables.nomenclature import (
    Nomenclature,
    NomenclatureError,
    build_nomenclature,
    normalise_label,
    read_families,
)

EXEC = "execution-2018"
VOTED = "voted-2018"


def frame(columns: str, *rows: tuple[Any, ...]) -> pd.DataFrame:
    """Give a text frame with `year` as int16 when it has a year."""
    result = pd.DataFrame(list(rows), columns=columns.split(), dtype="string")
    return result.astype({"year": "int16"}) if "year" in result else result


def labels(*rows: tuple[Any, ...]) -> pd.DataFrame:
    columns = "year budget_part programme_code programme_label mission_code mission_label source_id"
    return frame(columns, *rows)


def budget(*rows: tuple[Any, ...]) -> pd.DataFrame:
    return frame("year budget_part programme_code stage source_id", *rows)


def bills(*rows: tuple[Any, ...]) -> pd.DataFrame:
    return frame("year programme_code mission_label source_id", *rows)


def missions(*rows: tuple[str, str]) -> pd.DataFrame:
    return frame("mission_label mission_family", *rows)


def programmes(*rows: tuple[Any, ...]) -> pd.DataFrame:
    return frame("year programme_code mission_family source", *rows)


BASE = {
    "labels": labels(
        (2018, "BG", "101", "P", "AA", "Mission A", EXEC),
        (2018, "BG", "102", "Q", None, None, EXEC),
    ),
    "budget_rows": budget(
        (2018, "BG", "101", "executed", EXEC), (2018, "BG", "102", "executed", EXEC)
    ),
    "bills": bills(),
    "mission_families": missions(("Mission A", "Family A")),
    "programme_families": programmes((2018, "102", "Family B", "Finance law 2018")),
}


def build(**changes: pd.DataFrame) -> Nomenclature:
    """Build from two valid programmes of 2018, with the given inputs replaced."""
    return build_nomenclature(**(BASE | changes))


def more(name: str, rows: pd.DataFrame) -> pd.DataFrame:
    """Give an input of the base with rows added."""
    return pd.concat([BASE[name], rows], ignore_index=True)


def test_merges_the_files_of_a_year() -> None:
    result = build(
        labels=labels(
            (2018, "BG", "101", "P", None, "Mission\u00a0A", VOTED),
            (2018, "BG", "101", None, "AA", "mission  a", EXEC),
            (2018, "BG", "102", "Q", None, None, VOTED),
            (2018, "BG", "103", "R", None, None, VOTED),
        )
    )
    assert result.table[["programme_label", "mission_code", "mission_family"]].fillna(
        "-"
    ).values.tolist() == [
        ["P", "AA", "Family A"],
        ["Q", "-", "Family B"],
    ]
    assert result.label_differences.empty
    assert result.frames_without_rows.values.tolist() == [[2018, "103", VOTED]]


def test_execution_label_wins_and_is_listed() -> None:
    result = build(labels=more("labels", labels((2018, "BG", "101", "Old", None, None, VOTED))))
    assert result.table.loc[0, "programme_label"] == "P"
    kept = result.label_differences.set_index("source_id")["kept"]
    assert kept.to_dict() == {EXEC: True, VOTED: False}


def test_programme_label_comes_from_the_nearest_later_year() -> None:
    years = (2010, 2011, 2012)
    result = build(
        labels=labels(
            (2010, "BG", "102", None, None, None, "voted-2010"),
            (2011, "BG", "102", "Label 2011", None, None, "voted-2011"),
            (2012, "BG", "102", "Label 2012", None, None, "voted-2012"),
        ),
        budget_rows=budget(*[(y, "BG", "102", "voted", f"voted-{y}") for y in years]),
        mission_families=missions(),
        programme_families=programmes(*[(y, "102", "Family B", "Law") for y in years]),
    )
    assert result.table["programme_label"].tolist() == ["Label 2011", "Label 2011", "Label 2012"]
    assert result.filled_labels[["year", "from_year"]].values.tolist() == [[2010, 2011]]


def test_bill_gives_a_missing_mission_label() -> None:
    result = build(
        labels=labels(
            (2025, "BA", "612", "Navigation", None, None, "execution-2025"),
            (2025, "BA", "699", "Other", None, None, "execution-2025"),
        ),
        budget_rows=budget(
            (2025, "BA", "612", "executed", "execution-2025"),
            (2025, "BA", "699", "executed", "execution-2025"),
        ),
        bills=bills(
            (2025, "612", "Mission A", "plf-2025-bill"),
            (2024, "699", "Mission A", "plf-2024-bill"),
        ),
        programme_families=programmes((2025, "699", "Family B", "Law")),
    )
    assert result.table["mission_label"].fillna("-").tolist() == ["Mission A", "-"]
    assert result.bill_labels[["programme_code", "source_id"]].values.tolist() == [
        ["612", "plf-2025-bill"]
    ]


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        (
            {"labels": more("labels", labels((2018, "BG", "101", "P", "AB", None, VOTED)))},
            "two mission codes",
        ),
        (
            {"budget_rows": more("budget_rows", budget((2018, "CAS", "101", "voted", VOTED)))},
            "two budget parts",
        ),
        (
            {
                "labels": more("labels", labels((2018, "BG", "101", "Old", None, None, VOTED))),
                "budget_rows": budget(
                    (2018, "BG", "101", "voted", VOTED), (2018, "BG", "102", "voted", VOTED)
                ),
            },
            "no execution file",
        ),
        (
            {
                "labels": labels(
                    (2018, "BG", "101", "P", "AA", "Mission A", EXEC),
                    (2018, "BG", "102", None, None, None, EXEC),
                    (2017, "BG", "102", "Earlier", None, None, "voted-2017"),
                )
            },
            "later year gives the programme label: \\['2018/102'\\]",
        ),
        (
            {"bills": bills((2018, "102", "Mission A", "b"), (2018, "102", "Mission B", "b"))},
            "two mission labels in one bill",
        ),
        ({"mission_families": missions(("Mission B", "Family A"))}, "no row in mission_families"),
        ({"programme_families": programmes()}, "no row in programme_families.csv for"),
        (
            {"mission_families": more("mission_families", missions(("Mission Z", "Z")))},
            "mission_families.csv that match no mission label",
        ),
        (
            {"mission_families": more("mission_families", missions(("mission  A", "Z")))},
            "two rows in mission_families.csv",
        ),
        (
            {"programme_families": more("programme_families", programmes((2018, "101", "A", "L")))},
            "programme_families.csv that match no null mission label",
        ),
        ({"programme_families": programmes((2018, "102", "Family B", None))}, "empty cells"),
    ],
)
def test_build_fails(changes: dict[str, pd.DataFrame], message: str) -> None:
    with pytest.raises(NomenclatureError, match=message):
        build(**changes)


def test_family_files_hold_one_row_for_each_key() -> None:
    mission_rows, programme_rows = read_families()
    assert not mission_rows["mission_label"].map(normalise_label).duplicated().any()
    assert not programme_rows.duplicated(["year", "programme_code"]).any()
    assert programme_rows["source"].str.contains("https://", regex=False).all()
