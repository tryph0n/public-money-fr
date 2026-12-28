from decimal import Decimal

import pandas as pd
import pytest

from core.parse.budget_rows import BudgetRowError
from core.sources.manifest import load_manifest
from core.tables import rap_synthese
from core.tables.manual import DEFAULT_ROWS_DIR, read_rows, render_rows, rows_path
from core.tables.rap_synthese import (
    SOURCES,
    STAFF_YEARS,
    parse_employment_sheet,
    parse_sheet,
    parser,
)
from core.tables.staff_rows import StaffFileError
from core.tables.state_employment import assemble
from tests.raw import manual_files

NAN = float("nan")
SOURCE = "rap-synthese-2021"
HEADER = [
    [NAN] * 22,
    ["Nature de la", "Budget", "Code", "Libellé", "Consommation"]
    + [NAN] * 5
    + [" Prévision (Loi de finances initiale)"]
    + [NAN] * 5
    + [" Consommation"]
    + [NAN] * 5,
    ["ligne", NAN, NAN, "Libellé"]
    + [f"{c} {t} 2020" for c, t in (("AE", "Titre 2"), ("AE", "Hors ttre 2"), ("AE", ""))]
    + [f"{c} {t} 2020" for c, t in (("CP", "Titre 2"), ("CP", "Hors titre 2"), ("CP", ""))]
    + [f"{c} {t} 2021" for c, t in (("AE", "Titre 2"), ("AE", "Hors titre 2"), ("AE", ""))]
    + [f"{c} {t} 2021" for c, t in (("CP", "Titre 2"), ("CP", "Hors titre 2"), ("CP", ""))]
    + [f"{c} {t} 2021" for c, t in (("AE", "Titre 2"), ("AE", "Hors titre 2"), ("AE", ""))]
    + [f"{c} {t} 2021" for c, t in (("CP", "Titre 2"), ("CP", "Hors titre 2"), ("CP", ""))],
]
OTHER = [NAN] * 6
VOTED = [111, 222, 333, 444, 555, 666]


def sheet(*items: tuple) -> pd.DataFrame:
    """Header rows, then one row per `(kind, part, code, executed amounts)`."""
    rows = [list(h) for h in HEADER]
    mission_parts: set[str] = set()
    for kind, part, code, amounts in items:
        if kind == "Mission":
            mission_parts.add(part)
        elif kind == "Programme" and part not in mission_parts:
            mission_parts.add(part)
            rows.append([" Mission", part, "ZZ", "Label of Mission ZZ", *OTHER, *VOTED, *[NAN] * 6])
        rows.append([f" {kind}", part, code, f"Label of {kind} {code}", *OTHER, *VOTED, *amounts])
    return pd.DataFrame(rows, dtype=object)


# Programme 613 of the file of 2021: other titles 100 times too high.
P613 = (
    "Programme",
    "BA",
    613,
    [1184729678.21, 30312402100, 1584873699.21, 1184729678.21, 29561816900, 1577367847.21],
)


def rows_of(*items: tuple) -> pd.DataFrame:
    return parse_sheet(sheet(*items), 2021, SOURCE)[0]


def test_programme_row_gives_the_executed_block_not_the_voted_or_previous_year():
    rows = rows_of(("Programme", "BG", 105, [10, 20, 30, 40, 50, 90]))

    assert rows[["title_group", "credit_type", "amount_eur"]].values.tolist() == [
        ["T2", "AE", Decimal("10")],
        ["other", "AE", Decimal("20")],
        ["T2", "CP", Decimal("40")],
        ["other", "CP", Decimal("50")],
    ]
    assert rows[["year", "budget_part", "programme_code", "stage", "basis", "source_id"]].iloc[
        0
    ].tolist() == [2021, "BG", "105", "executed", "budget", SOURCE]


def test_programme_under_a_mission_gives_its_label_and_the_code_and_label_of_the_mission():
    items = (
        ("Mission", "BG", "XC", [30, 0, 0, 0, 0, 0]),
        ("Programme", "BG", 105, [10, 20, 30, 40, 50, 90]),
        ("Mission", "CAS", "PC", [0, 0, 0, 0, 0, 0]),
        ("Programme", "CAS", 551, [NAN] * 6),
        ("Mission", "BG", "XJ", [5, 0, 0, 0, 0, 0]),
        ("Programme", "BG", 200, [5, NAN, 5, 8, NAN, 8]),
    )
    rows, labels, _ = parse_sheet(sheet(*items), 2021, SOURCE)

    assert labels.values.tolist() == [
        [2021, "BG", "105", "Label of Programme 105", "XC", "Label of Mission XC", SOURCE],
        [2021, "BG", "200", "Label of Programme 200", "XJ", "Label of Mission XJ", SOURCE],
    ]
    assert set(zip(labels["budget_part"], labels["programme_code"], strict=True)) == set(
        zip(rows["budget_part"], rows["programme_code"], strict=True)
    )


def test_programme_with_a_row_and_no_mission_above_it_is_refused():
    with pytest.raises(BudgetRowError, match="programme 105 has no mission"):
        without_mission = sheet(("Programme", "BG", 105, [10, 20, 30, 40, 50, 90])).drop(index=3)
        parse_sheet(without_mission.reset_index(drop=True), 2021, SOURCE)


def test_other_titles_are_rebuilt_as_total_less_title_2_on_programme_613():
    rows, _, rebuilt = parse_sheet(sheet(P613), 2021, SOURCE)

    other = rows[rows["title_group"] == "other"].set_index("credit_type")["amount_eur"]
    assert other.to_dict() == {"AE": Decimal("400144021.00"), "CP": Decimal("392638169.00")}
    assert rebuilt == ["Programme 613 (AE, CP)"]


def test_empty_cell_gives_no_row_negative_is_kept_and_float_noise_is_rounded_to_the_cent():
    rows = rows_of(
        ("Programme", "BG", 200, [NAN, -5.5, -5.5, NAN, 608373092930.0499, 608373092930.0499])
    )

    assert rows[["title_group", "credit_type", "amount_eur"]].values.tolist() == [
        ["other", "AE", Decimal("-5.50")],
        ["other", "CP", Decimal("608373092930.05")],
    ]


def test_cell_that_is_not_in_euros_and_cents_is_refused():
    with pytest.raises(BudgetRowError, match="euros and cents"):
        rows_of(("Programme", "BG", 200, [1.234, NAN, 1.234, NAN, NAN, NAN]))


def test_row_with_no_total_to_rebuild_from_is_refused():
    with pytest.raises(BudgetRowError, match="total is empty"):
        rows_of(("Programme", "BG", 200, [10, 20, NAN, NAN, NAN, NAN]))


def test_row_with_an_unknown_budget_part_is_refused_naming_the_source_and_the_row_of_the_sheet():
    # Row 4 is the Mission row that `sheet` adds after the three header rows, because the part
    # has no Mission row; the programme row of the test is row 5.
    with pytest.raises(BudgetRowError, match=f"^{SOURCE}: row 4: Unknown budget part: 'Foo'"):
        rows_of(("Programme", "Foo", 105, [10, 20, 30, 40, 50, 90]))


def test_header_of_another_year_is_refused():
    with pytest.raises(BudgetRowError, match="executed block of 2022"):
        parse_sheet(sheet(P613), 2022, "rap-synthese-2022")


ACTIONS = [
    ("Programme", "BG", 105, [10, 20, 30, 40, 50, 90]),
    ("Action", "BG", "105-01", [4, 8, 12, 16, 20, 36]),
    ("Action", "BG", "105-02", [6, 12, 18, 24, 30, 54]),
]


def test_sums_that_hold_within_one_euro_pass():
    parse_sheet(sheet(*ACTIONS, ("Budget", "BG", NAN, [10.9, 20, 30.9, 40, 50, 90])), 2021, SOURCE)


@pytest.mark.parametrize(
    ("items", "named"),
    [
        pytest.param(
            [ACTIONS[0], ACTIONS[1], ("Action", "BG", "105-02", [6, 12, 18, 24, 30, 52])],
            "Programme 105",
            id="programme-differs-from-its-actions",
        ),
        pytest.param(
            [
                *ACTIONS,
                ("Sous action", "BG", "105-01-10", [1, 1, 2, 2, 2, 4]),
            ],
            "Action 105-01",
            id="action-differs-from-its-sub-actions",
        ),
        pytest.param(
            [*ACTIONS, ("Budget", "BG", NAN, [10, 20, 30, 40, 50, 92])],
            "Budget BG",
            id="budget-part-differs-from-its-programmes",
        ),
    ],
)
def test_sum_that_differs_by_more_than_one_euro_is_refused(items, named):
    with pytest.raises(BudgetRowError, match=named):
        parse_sheet(sheet(*items), 2021, SOURCE)


REBUILT_2021 = [
    "Budget BA",
    "Mission XC",
    "Programme 613",
    "Action 613-01",
    "Action 613-02",
    "Action 613-03",
    "Programme 612",
    "Action 612-01",
    "Action 612-02",
    "Programme 614",
    "Action 614-01",
    "Action 614-02",
    "Action 614-04",
    "Mission XJ",
    "Programme 623",
    "Action 623-01",
    "Action 623-02",
    "Programme 624",
    "Action 624-01",
    "Action 624-04",
]


@pytest.mark.parametrize("source_id", [SOURCE, "rap-synthese-2022"])
def test_full_file_rebuilds_the_20_rows_of_2021_and_none_of_2022(source_id, caplog):
    """Runs on the machine that has the raw file; the equality test of the committed rows
    (`test_manual_rows.py`) compares these rows with the committed ones."""
    files = manual_files(source_id)
    with caplog.at_level("WARNING"):
        parser(source_id)(files)

    ours = [r for r in caplog.records if r.name == rap_synthese.__name__]
    rebuilt = [r.message.split(": ")[-1].removesuffix(" (AE, CP)") for r in ours]
    assert rebuilt == (REBUILT_2021 if source_id == SOURCE else [])


EMPLOYMENT_HEADER = [
    ["Nature de la", "Budget", "Code", "Libellé", "Emplois rémunérés par le programme"] + [NAN] * 2,
    ["Nature de la", "Budget", "Code", "Libellé", "Réalisation (2)", "LFI + LFR\n(3)"]
    + ["Réalisation (5)"],
    ["ligne", NAN, NAN, "Libellé", 2020, 2021, 2021],
]


def employment_sheet(*items: tuple) -> pd.DataFrame:
    """Header rows, then one row per `(kind, part, code, realisation (2), realisation (5))`."""
    rows = [list(h) for h in EMPLOYMENT_HEADER]
    rows += [
        [kind, part, code, "Label", previous, 999, executed]
        for kind, part, code, previous, executed in items
    ]
    return pd.DataFrame(rows, dtype=object)


def employment_of(*items: tuple) -> pd.DataFrame:
    return parse_employment_sheet(employment_sheet(*items), 2021, SOURCE)


def test_programme_row_gives_realisation_5_and_total_and_category_rows_give_no_row():
    rows = employment_of(
        ("Budget", "BG", NAN, 70, 80),
        ("Mission", "BG", "XC", 7, 8),
        ("Programme", "BG", 105, 10, 20.5),
        ("Catégorie d'emploi", "BG", "105-1200", 3, 4),
        ("Programme", "BA", 613, 30, 40),
    )

    assert rows.values.tolist() == [
        [2021, "BG", "105", "executed", 20.5, SOURCE],
        [2021, "BA", "613", "executed", 40.0, SOURCE],
    ]


def test_empty_executed_cell_gives_no_row():
    rows = employment_of(("Programme", "BG", 352, 1, NAN), ("Programme", "BG", 105, 1, 5))

    assert rows["programme_code"].tolist() == ["105"]


def test_float_cell_reads_as_the_value_it_shows_and_survives_the_committed_file(tmp_path):
    rows = employment_of(("Programme", "BG", 105, 1, 483.46000000000004))

    path = tmp_path / "state_employment.jsonl"
    path.write_text(render_rows(rows, SOURCE, "state_employment", "x"), encoding="utf-8")
    assert read_rows(path, "state_employment")["fte"].tolist() == [483.46]


@pytest.mark.parametrize(
    ("row", "column", "value", "message"),
    [
        (1, 6, "Réalisation (4)", "is not found once, found 0"),
        (1, 5, "Réalisation (5)", "is not found once, found 2"),
        (2, 6, 2020, "expected 2021"),
    ],
    ids=["no-column-5", "column-5-twice", "year-row-of-another-year"],
)
def test_employment_header_that_does_not_name_the_executed_column_of_the_year_is_refused(
    row, column, value, message
):
    sheet = employment_sheet(("Programme", "BG", 105, 1, 2))
    sheet.iat[row, column] = value
    with pytest.raises(StaffFileError, match=message):
        parse_employment_sheet(sheet, 2021, SOURCE)


def test_employment_row_of_an_unknown_kind_is_refused():
    with pytest.raises(BudgetRowError, match="unknown kind 'Action'"):
        employment_of(("Action", "BG", 105, 1, 2))


def test_programme_row_with_no_code_is_refused():
    with pytest.raises(StaffFileError, match="a Programme row has no code"):
        employment_of(("Programme", "BG", NAN, 1, 2))


def test_text_cells_with_a_nul_after_each_character_read_as_text():
    sheet = employment_sheet(
        ("Programme", "BG", 105, 10, 20.5),
        ("Programme", "BA", 613, 30, 40),
    )
    sheet.iloc[2, 4:] = "2025"
    spoiled = sheet.map(lambda v: "".join(f"{c}\x00" for c in v) if isinstance(v, str) else v)

    rows = parse_employment_sheet(spoiled, 2025, "rap-synthese-2025")

    assert rows.values.tolist() == [
        [2025, "BG", "105", "executed", 20.5, "rap-synthese-2025"],
        [2025, "BA", "613", "executed", 40.0, "rap-synthese-2025"],
    ]


def test_committed_staff_rows_load_through_the_builder_with_the_sums_of_the_workbooks():
    files = {
        source_id: [rows_path(DEFAULT_ROWS_DIR, source_id, "state_employment")]
        for source_id in STAFF_YEARS
    }

    table = assemble(files, load_manifest())

    sums = table.groupby(["year", "budget_part"])["fte"].agg(["size", "sum"]).round(2)
    assert sums.to_dict("index") == {
        (2021, "BA"): {"size": 2, "sum": 10889.46},
        (2021, "BG"): {"size": 48, "sum": 1914025.5},
        (2022, "BA"): {"size": 2, "sum": 10770.09},
        (2022, "BG"): {"size": 49, "sum": 1903925.55},
        (2023, "BA"): {"size": 2, "sum": 10693.72},
        (2023, "BG"): {"size": 47, "sum": 1913776.25},
        (2024, "BA"): {"size": 2, "sum": 10707.33},
        (2024, "BG"): {"size": 49, "sum": 1954922.36},
        (2025, "BA"): {"size": 2, "sum": 10761.5},
        (2025, "BG"): {"size": 44, "sum": 1974567.6},
    }
    assert set(table["stage"]) == {"executed"}
    assert table.groupby("year")["source_id"].unique().map(list).to_dict() == {
        year: [f"rap-synthese-{year}"] for year in range(2021, 2026)
    }
    kept = {(year, code) for year, code in zip(table["year"], table["programme_code"], strict=True)}
    assert (2023, "147") not in kept
    assert not kept & {(2025, code) for code in ("147", "149", "151", "181", "185", "209")}


@pytest.mark.parametrize("source_id", SOURCES)
def test_year_of_each_source_is_the_first_and_last_year_of_its_manifest_entry(source_id):
    entry = load_manifest()[source_id]

    assert (entry.first_year, entry.last_year) == (SOURCES[source_id].year,) * 2, source_id
