"""Tests of the build of the table `nomenclature` on small frames."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from core.tables.nomenclature import (
    Nomenclature,
    NomenclatureError,
    build_nomenclature,
    drop_bill_labels,
    normalise_label,
    read_bill,
    read_mission_list,
    read_reviewed_files,
)

EXEC = "execution-2018"
VOTED = "voted-2018"
THIRD = "voted-2018-b"
#: The two labels of programme 379 of 2023: cut at 254 characters by the execution file, and
#: in full (267 characters) in the voted file.
START_379 = (
    "Compensation à la Sécurité sociale du coût des dons de vaccins à des pays tiers et "
    "reversement des recettes de la Facilité pour la "
)
CUT_379 = (
    START_379
    + "relance et la résilience (FRR) européenne au titre du volet «Ségur investissement» "
    "du plan national de relance et de résili"
)
FULL_379 = (
    START_379
    + "Relance et la Résilience (FRR) européenne au titre du volet « Ségur investissement » "
    "du plan national de relance et de résilience (PNRR)"
)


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


def codes(*rows: tuple[Any, ...]) -> pd.DataFrame:
    return frame("year programme_code mission_label mission_code source_id", *rows)


def missions(*rows: tuple[str, str]) -> pd.DataFrame:
    return frame("mission_label mission_family", *rows)


def programmes(*rows: tuple[Any, ...]) -> pd.DataFrame:
    return frame("year programme_code mission_family source", *rows)


def file_labels(*rows: tuple[Any, ...]) -> pd.DataFrame:
    return frame("year programme_code programme_label source", *rows)


BASE = {
    "labels": labels(
        (2018, "BG", "101", "P", "AA", "Mission A", EXEC),
        (2018, "BG", "102", "Q", None, None, EXEC),
    ),
    "budget_rows": budget(
        (2018, "BG", "101", "executed", EXEC), (2018, "BG", "102", "executed", EXEC)
    ),
    "bills": bills(),
    "mission_codes": codes(),
    "mission_families": missions(("Mission A", "Family A")),
    "programme_families": programmes((2018, "102", "Family B", "Finance law 2018")),
    "programme_labels": file_labels(),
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


def test_a_bill_labels_only_the_programmes_that_no_other_file_of_the_year_labels() -> None:
    bill = "plf-2018-bill"
    frame = labels(
        (2018, "BG", "101", None, None, "Mission of the bill", bill),
        (2018, "BG", "101", "P", "AA", "Mission A", EXEC),
        (2018, "BG", "102", None, None, "Mission B", bill),
        (2019, "BG", "101", None, None, "Mission of the bill", bill),
    )
    kept = drop_bill_labels(frame, {bill})
    assert kept[["year", "programme_code", "source_id"]].values.tolist() == [
        [2018, "101", EXEC],
        [2018, "102", bill],
        [2019, "101", bill],
    ]


def test_execution_label_wins_and_is_listed() -> None:
    result = build(labels=more("labels", labels((2018, "BG", "101", "Old", None, None, VOTED))))
    assert result.table.loc[0, "programme_label"] == "P"
    kept = result.label_differences.set_index("source_id")["kept"]
    assert kept.to_dict() == {EXEC: True, VOTED: False}


def programme_102(given: dict[int, str | None], budget_years: tuple[int, ...]) -> dict[str, Any]:
    """Give inputs for programme 102 with its label in the given years (None: a null label)."""
    return {
        "labels": labels(
            *[(y, "BG", "102", label, None, None, f"voted-{y}") for y, label in given.items()]
        ),
        "budget_rows": budget(*[(y, "BG", "102", "voted", f"voted-{y}") for y in budget_years]),
        "mission_families": missions(),
        "programme_families": programmes(*[(y, "102", "Family B", "Law") for y in budget_years]),
    }


@pytest.mark.parametrize("year", [2010, 2015])
def test_next_year_gives_the_programme_label_of_2010_and_2015(year: int) -> None:
    years = (year, year + 1, year + 2)
    given = {y: None if y == year else f"Label {y}" for y in years}
    result = build(**programme_102(given, years))
    assert result.table["programme_label"].tolist() == [
        f"Label {year + 1}",
        f"Label {year + 1}",
        f"Label {year + 2}",
    ]
    assert result.filled_labels[["year", "from_year"]].values.tolist() == [[year, year + 1]]
    assert result.file_labels.empty


@pytest.mark.parametrize(("year", "later"), [(2018, 2019), (2010, 2012), (2015, 2017)])
def test_file_gives_the_label_that_no_file_of_the_year_gives(year: int, later: int) -> None:
    given = {year - 1: "Earlier", year: None, later: "Later"}
    result = build(
        **programme_102(given, (year,)),
        programme_labels=file_labels((year, "102", "From the law", "Finance law")),
    )
    assert result.table["programme_label"].tolist() == ["From the law"]
    assert result.file_labels.values.tolist() == [[year, "102", "From the law", "Finance law"]]
    assert result.filled_labels.empty


@pytest.mark.parametrize(
    ("column", "given", "kept", "longer_from", "stage"),
    [
        ("programme_label", (CUT_379, FULL_379), FULL_379, VOTED, "executed"),
        ("programme_label", (FULL_379, CUT_379), FULL_379, EXEC, "executed"),
        (
            "programme_label",
            ("Aide à l'emploi", "aide à l’emploi des jeunes"),
            "aide à l’emploi des jeunes",
            VOTED,
            "executed",
        ),
        (
            "programme_label",
            ("Plan\u00a0«Ségur»", "Plan « Ségur » et suite"),
            "Plan « Ségur » et suite",
            VOTED,
            "executed",
        ),
        ("programme_label", ("P", "P long"), "P long", VOTED, "voted"),
        ("programme_label", ("Plan «Ségur»", "Plan « Ségur »"), "Plan «Ségur»", None, "executed"),
        ("programme_label", ("P long", "P other"), "P long", None, "executed"),
        (
            "mission_label",
            ("Mission A", "Mission A and more"),
            "Mission A and more",
            VOTED,
            "executed",
        ),
        ("programme_label", ("P", "P lo", "P long"), "P long", THIRD, "executed"),
        ("programme_label", ("P", "P long", "P other"), "P", None, "executed"),
    ],
    ids=[
        "379",
        "379 swapped",
        "apostrophes",
        "no-break space",
        "no execution",
        "equal",
        "no start",
        "mission label",
        "three starts",
        "three labels, one not a start",
    ],
)
def test_longer_label_wins_where_each_label_is_the_start_of_it(
    column: str, given: tuple[str, ...], kept: str, longer_from: str | None, stage: str
) -> None:
    rows = []
    for label, source in zip(given, (EXEC, VOTED, THIRD), strict=False):
        values = {"programme_label": "P", "mission_label": "Mission A"} | {column: label}
        code = "AA" if source == EXEC else None
        rows.append(
            (2018, "BG", "101", values["programme_label"], code, values["mission_label"], source)
        )
    kept_mission = kept if column == "mission_label" else "Mission A"
    result = build(
        labels=labels(*rows, (2018, "BG", "102", "Q", None, None, EXEC)),
        budget_rows=budget((2018, "BG", "101", stage, EXEC), (2018, "BG", "102", stage, EXEC)),
        mission_families=missions((kept_mission, "Family A")),
    )
    assert result.table.loc[0, column] == kept
    listed = result.longer_labels[["programme_code", "source_id", "label"]].values.tolist()
    assert listed == ([] if longer_from is None else [["101", longer_from, kept]])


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


def test_the_programmes_that_only_a_bill_gives_are_listed_when_they_have_a_budget_row() -> None:
    bill = "plf-2018-bill"
    result = build(
        labels=more(
            "labels",
            labels(
                (2018, "CAS", "791", "Aides", "YL", "Mission YL", bill),
                (2018, "CAS", "863", None, None, "Mission without amount", bill),
            ),
        ),
        budget_rows=more("budget_rows", budget((2018, "CAS", "791", "bill", bill))),
        mission_families=more("mission_families", missions(("Mission YL", "Family B"))),
        bill_sources={bill},
    )
    assert result.bill_only.values.tolist() == [[2018, "791", bill]]
    assert "791" in set(result.table["programme_code"])


def table_2024(*rows: tuple[Any, ...]) -> dict[str, pd.DataFrame]:
    """Give inputs for programmes of 2024 whose files give a mission label and no code."""
    execution = "plrg-2024-execution"
    return {
        "labels": labels(*[(2024, "BG", c, "P", None, label, execution) for c, label in rows]),
        "budget_rows": budget(*[(2024, "BG", c, "executed", execution) for c, _ in rows]),
        "mission_families": missions(
            ("Mission A", "Family A"), ("Mission B", "Family B"), ("Mission C", "Family C")
        ),
        "programme_families": programmes(),
    }


def test_dataset_gives_the_mission_code_where_the_mission_labels_agree() -> None:
    result = build(
        **table_2024(
            ("101", "Mission A"),
            ("102", "Mission B"),
            ("103", "Mission C"),
            ("104", "Mission A"),
            ("105", "Mission A"),
        ),
        mission_codes=codes(
            (2024, "101", "mission\u00a0 a", "AA", "plf-2024-bill"),
            (2024, "102", "Mission A", "AB", "plf-2024-bill"),
            (2024, "104", "Mission A", None, "plf-2024-bill"),
            (2023, "103", "Mission C", "AC", "plf-2024-bill"),
            (2025, "105", "Mission A", "AA", "plf-2025-bill"),
        ),
    )
    assert result.table["mission_code"].fillna("-").tolist() == ["AA", "-", "-", "-", "-"]
    assert result.dataset_codes.values.tolist() == [[2024, "101", "AA", "plf-2024-bill"]]
    left = result.codes_left_null.set_index("programme_code")
    assert left[["reason", "dataset_label"]].fillna("-").values.tolist() == [
        ["mission labels differ", "Mission A"],
        ["not in the dataset", "-"],
        ["not in the dataset", "-"],
        ["not in the dataset", "-"],
    ]
    assert left.index.tolist() == ["102", "103", "104", "105"]
    assert left.loc["102", "mission_label"] == "Mission B"


def test_dataset_code_is_left_null_for_a_programme_with_no_mission_label() -> None:
    inputs = table_2024(("101", None)) | {
        "mission_families": missions(),
        "programme_families": programmes((2024, "101", "A", "L")),
    }
    result = build(**inputs, mission_codes=codes((2024, "101", "Mission A", "AA", "plf-2024-bill")))
    assert result.table["mission_code"].isna().all()
    assert result.codes_left_null["reason"].tolist() == ["no mission label"]


def test_a_year_that_no_dataset_covers_keeps_its_codes_and_lists_nothing() -> None:
    result = build(mission_codes=codes((2024, "101", "Mission A", "AB", "plf-2024-bill")))
    assert result.table["mission_code"].fillna("-").tolist() == ["AA", "-"]
    assert result.dataset_codes.empty
    assert result.codes_left_null.empty


@pytest.mark.parametrize(
    ("reader", "records", "expected"),
    [
        (
            read_bill,
            [
                {
                    "programme": 344.0,
                    "mission": "Mission A",
                    "code_mission": "AA",
                    "cp_plf": 90000.0,
                    "libelle_programme": "P",
                }
            ],
            ["344", "Mission A", "AA"],
        ),
        (
            read_mission_list,
            [
                {
                    "annee": "2024",
                    "code_de_programme": "344",
                    "mission": "Mission A",
                    "code_de_mission": "AA",
                    "programme": "P",
                    "type_de_budget": "Budget général",
                }
            ],
            ["344", "Mission A", "AA"],
        ),
    ],
    ids=["bill", "list"],
)
def test_readers_give_the_programme_mission_label_and_code(
    tmp_path: Path,
    reader: Callable[[Path, str, int], pd.DataFrame],
    records: list[dict[str, Any]],
    expected: list[str],
) -> None:
    path = tmp_path / "records.json"
    path.write_text(json.dumps(records), encoding="utf-8")
    result = reader(path, "dataset", 2024)
    assert result.columns.tolist() == [
        "programme_code",
        "mission_label",
        "mission_code",
        "year",
        "source_id",
    ]
    assert result.iloc[0].tolist() == [*expected, 2024, "dataset"]


def test_list_of_another_year_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "records.json"
    record = {"annee": "2012", "code_de_programme": "1", "mission": "M", "code_de_mission": "A"}
    path.write_text(json.dumps([record]), encoding="utf-8")
    with pytest.raises(NomenclatureError, match="gives a year other than 2011"):
        read_mission_list(path, "nomenclature-2011", 2011)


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
            "programme_labels.csv gives the programme label: \\['2018/102'\\]",
        ),
        (
            programme_102({2011: None, 2012: "Later"}, (2011,)),
            "programme_labels.csv gives the programme label: \\['2011/102'\\]",
        ),
        (
            programme_102({2018: None, 2019: "Later"}, (2018,)),
            "programme_labels.csv gives the programme label: \\['2018/102'\\]",
        ),
        (
            programme_102({2010: None, 2012: "Later"}, (2010,)),
            "programme_labels.csv gives the programme label: \\['2010/102'\\]",
        ),
        (
            {"programme_labels": file_labels((2018, "103", "R", "Law"))},
            "programme_labels.csv with no budget row: \\['2018/103'\\]",
        ),
        (
            {"programme_labels": file_labels((2018, "102", "R", "Law"))},
            "programme_labels.csv for a label that a file gives: \\['2018/102'\\]",
        ),
        *[
            (
                programme_102({year: None, year + 1: "Next"}, (year,))
                | {"programme_labels": file_labels((year, "102", "R", "Law"))},
                f"programme_labels.csv for a label that a file gives: \\['{year}/102'\\]",
            )
            for year in (2010, 2015)
        ],
        (
            {"programme_labels": file_labels((2018, "103", "R", "L"), (2018, "103", "S", "L"))},
            "two rows in programme_labels.csv for: \\['2018/103'\\]",
        ),
        (
            {"programme_labels": file_labels((2018, "102", "R", None))},
            "empty cells in: \\['programme_labels.csv'\\]",
        ),
        (
            {"bills": bills((2018, "102", "Mission A", "b"), (2018, "102", "Mission B", "b"))},
            "two mission labels in one bill",
        ),
        (
            {
                **table_2024(("101", "Mission A")),
                "mission_codes": codes(
                    (2024, "101", "Mission A", "AA", "b"), (2024, "101", "Mission A", "AB", "b")
                ),
            },
            "two mission codes in one dataset: \\['2024/101'\\]",
        ),
        (
            {
                **table_2024(("101", "Mission A")),
                "mission_codes": codes(
                    (2024, "101", "Mission A", "AA", "b"), (2024, "101", "Mission B", "AA", "b")
                ),
            },
            "two mission labels in one dataset: \\['2024/101'\\]",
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


def test_reviewed_files_hold_one_row_for_each_key() -> None:
    files = read_reviewed_files()
    assert not files["mission_families"]["mission_label"].map(normalise_label).duplicated().any()
    for name in ("programme_families", "programme_labels"):
        assert not files[name].duplicated(["year", "programme_code"]).any()
        assert files[name]["source"].str.contains("https://", regex=False).all()


LEGIFRANCE_LAWS = {
    2012: ("29 décembre 2011", "2011/12/28/BCRX1125684L"),
    2013: ("30 décembre 2012", "2012/12/29/EFIX1234869L"),
    2014: ("30 décembre 2013", "2013/12/29/EFIX1323580L"),
    2015: ("30 décembre 2014", "2014/12/29/FCPX1422605L"),
    2016: ("30 décembre 2015", "2015/12/29/FCPX1519907L"),
    2017: ("30 décembre 2016", "2016/12/29/ECFX1623958L"),
}


def test_programme_labels_cite_the_journal_officiel_law_of_their_year() -> None:
    labels = read_reviewed_files()["programme_labels"]
    assert set(labels["year"]) == set(LEGIFRANCE_LAWS)
    for year, source in zip(labels["year"], labels["source"], strict=True):
        date, eli = LEGIFRANCE_LAWS[year]
        suffix = (
            f"; Journal officiel du {date} (Légifrance): "
            f"https://www.legifrance.gouv.fr/eli/loi/{eli}/jo/texte"
        )
        assert source.endswith(suffix), (year, source)
        citation = source.removesuffix(suffix)
        assert citation.split(": ")[-1].startswith("https://www.assemblee-nationale.fr/"), (
            year,
            source,
        )
