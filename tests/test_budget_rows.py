import re
from decimal import Decimal
from pathlib import Path

import pandas as pd
import pytest

from core.parse.budget_rows import (
    BUDGET_PART_VALUES,
    BudgetRowError,
    budget_part_of_programme,
    budget_part_of_value,
    check_programmes,
    exact_cell_amount,
    exact_euro_cell_amount,
    map_budget_rows,
    map_credit_rows,
    programme_code_of_cell,
    title_group_of,
)
from core.parse.decoding import read_table
from core.parse.numbers import AmountError
from core.parse.records import read_records
from core.tables.schemas import LABEL_FRAME, LABEL_FRAME_KEY
from core.tables.writer import validate_table

FIXTURES = Path(__file__).parent / "fixtures"
EXEC_2017 = FIXTURES / "decoding" / "PLR2017-Exec-Msn_CP-BG.csv"
VOTED_2019 = FIXTURES / "records" / "lfi-2019-voted.json"


def rows(*cells: tuple[str, str, str, str, object]) -> pd.DataFrame:
    return pd.DataFrame(
        cells, columns=["year", "part", "programme", "title", "amount"], dtype=object
    )


def map_simple(frame: pd.DataFrame, **options: object) -> pd.DataFrame:
    return map_budget_rows(
        frame,
        year=2019,
        source_id="s",
        row_name="row",
        year_column="year",
        programme_column="programme",
        amount_columns={"amount": ("voted", "CP")},
        part_column="part",
        title_column="title",
        **options,
    )[0]


@pytest.mark.parametrize(
    ("value", "part"),
    [
        ("Budget général", "BG"),
        ("Comptes d'affectation spéciale", "CAS"),
        ("Comptes d’affectation spéciale", "CAS"),
        ("Comptes de concours financiers", "CCF"),
        ("Budgets annexes", "BA"),
        ("BG", "BG"),
        ("CAS", "CAS"),
        ("CCF", "CCF"),
        ("BA", "BA"),
    ],
)
def test_each_part_label_and_code_maps(value: str, part: str) -> None:
    assert budget_part_of_value(value) == part
    assert BUDGET_PART_VALUES[value] == part


def test_unknown_part_fails_and_names_the_value() -> None:
    with pytest.raises(BudgetRowError, match="Hors Budgets annexes"):
        budget_part_of_value("Hors Budgets annexes")


@pytest.mark.parametrize(
    ("code", "part"), [("105", "BG"), ("501", "BG"), ("612", "BA"), ("731", "CAS"), ("842", "CCF")]
)
def test_programme_code_gives_the_part_of_a_file_with_no_part_column(code: str, part: str) -> None:
    assert budget_part_of_programme(code) == part


@pytest.mark.parametrize(
    ("title", "category", "group"),
    [
        ("2", None, "T2"),
        ("2.0", None, "T2"),
        ("1", None, "other"),
        ("3.0", None, "other"),
        ("7", None, "other"),
        ("#N/A", "10", "other"),
        ("", "21", "T2"),
        ("", "0", "other"),
        (float("nan"), "0.0", "other"),
        (float("nan"), "10", "other"),
        ("", "", "unsplit"),
        (float("nan"), None, "unsplit"),
    ],
)
def test_title_group(title: object, category: object, group: str) -> None:
    assert title_group_of(title, category) == group


def test_unknown_title_fails() -> None:
    with pytest.raises(BudgetRowError, match="'8'"):
        title_group_of("8")


def test_rows_of_execution_2017_fixture_give_other_for_n_a_title() -> None:
    table = read_table(EXEC_2017)
    amount = next(column for column in table.columns if column.startswith("EXEC CP"))
    result, _ = map_budget_rows(
        table,
        year=2017,
        source_id="exec-2017",
        row_name="row",
        year_column="Année RAP",
        programme_column="Code Programme",
        amount_columns={amount: ("executed", "CP")},
        part_column="Type de Budget (Hors Budgets annexes)",
        title_column="Code Titre",
        category_column="Code Catégorie",
    )
    by_programme = result.set_index("programme_code")
    assert by_programme.loc["105", "title_group"] == "T2"
    assert by_programme.loc["105", "amount_eur"] == 44553801 + 18788691 + 1080933
    assert by_programme.loc["501", "title_group"] == "other"
    assert by_programme.loc["501", "amount_eur"] == 100000000


def test_actions_of_one_programme_are_summed_exactly_and_negatives_kept() -> None:
    frame = rows(
        ("2019", "BG", "104", "3", Decimal("0.1")),
        ("2019", "BG", "104", "3", Decimal("0.2")),
        ("2019", "BG", "104", "2", Decimal(-5)),
        ("2019", "BG", "104", "2", "-7"),
        ("2019", "BG", "105", "3", Decimal(0)),
    )
    result = map_simple(frame).set_index(["programme_code", "title_group"])["amount_eur"]
    assert len(result) == 3
    assert result.loc[("104", "other")] == Decimal("0.3")
    assert result.loc[("104", "T2")] == -12
    assert result.loc[("105", "other")] == 0


def test_empty_amount_gives_no_row() -> None:
    frame = rows(
        ("2019", "BG", "104", "3", None),
        ("2019", "BG", "105", "3", float("nan")),
        ("2019", "BG", "106", "3", ""),
    )
    assert map_simple(frame).empty


@pytest.mark.parametrize(
    ("bad", "error", "message"),
    [
        pytest.param(
            ("2019", "BG", "12", "3", 1),
            BudgetRowError,
            "s: row 1: programme '12' is not a three-digit code",
            id="code-of-two-digits",
        ),
        pytest.param(
            ("2019", "BG", "1050", "3", 1),
            BudgetRowError,
            "s: row 1: programme '1050' is not a three-digit code",
            id="code-of-four-digits",
        ),
        pytest.param(
            ("2019", "BG", "104", "8", 1),
            BudgetRowError,
            "s: row 1: Unknown title code: '8'",
            id="unknown-title",
        ),
        pytest.param(
            ("2019", "BG", "104", "3", 0.5),
            BudgetRowError,
            "s: row 1, column 'amount': amount that is not exact (float)",
            id="float-amount",
        ),
        pytest.param(
            ("2019", "BG", "104", "3", "1,27E+11"),
            AmountError,
            "s: row 1, column 'amount': Amount in scientific notation",
            id="scientific-text",
        ),
        pytest.param(
            ("2019", "BG", "104", "3", "n.d."),
            AmountError,
            "s: row 1, column 'amount': Not an amount",
            id="text-that-is-not-a-number",
        ),
    ],
)
def test_a_bad_cell_fails_and_the_message_names_its_row(
    bad: tuple[str, str, str, str, object], error: type[Exception], message: str
) -> None:
    frame = rows(("2019", "BG", "104", "3", 1), bad)
    with pytest.raises(error, match=re.escape(message)):
        map_simple(frame)


def test_a_missing_named_column_fails_and_the_message_names_it() -> None:
    frame = rows(("2019", "BG", "104", "3", 1)).drop(columns="title")
    with pytest.raises(BudgetRowError, match=re.escape("s: no column ['title']")):
        map_simple(frame)


def test_row_of_another_year_fails_with_the_year_found() -> None:
    frame = rows(("2019", "BG", "104", "3", 1), ("2020", "BG", "104", "3", 1))
    with pytest.raises(BudgetRowError, match="year '2020', expected 2019"):
        map_simple(frame)


def test_part_of_the_file_and_the_code_rule_and_allowed_parts() -> None:
    frame = pd.DataFrame(
        {
            "year": ["2019", "2019"],
            "programme": ["105", "731"],
            "amount": [1, 2],
            "title": ["2", "2"],
        },
        dtype=object,
    )

    def run(**options: object) -> pd.DataFrame:
        return map_budget_rows(
            frame,
            year=2019,
            source_id="s",
            row_name="row",
            year_column="year",
            programme_column="programme",
            amount_columns={"amount": ("voted", "AE")},
            title_column="title",
            **options,
        )[0]

    assert run()["budget_part"].tolist() == ["BG", "CAS"]
    assert run(part="BA")["budget_part"].tolist() == ["BA", "BA"]
    with pytest.raises(BudgetRowError, match="programme 731 is part CAS"):
        run(allowed_parts=("BG",))


def test_voted_2019_records_validate_against_both_schemas() -> None:
    table = read_records(
        VOTED_2019,
        "lfi-2019-voted",
        amount_fields=("ae_lfi_2019", "cp_lfi_2019"),
        code_fields=("code_programme", "code_titre", "code_categorie", "code_mission"),
    )
    lines, labels = map_budget_rows(
        table,
        year=2019,
        source_id="lfi-2019-voted",
        row_name="row",
        year_column="annee_lfi",
        programme_column="code_programme",
        amount_columns={"ae_lfi_2019": ("voted", "AE"), "cp_lfi_2019": ("voted", "CP")},
        part_column="type_de_budget_hors_budgets_annexes",
        title_column="code_titre",
        category_column="code_categorie",
        programme_label_column="programme",
        mission_code_column="code_mission",
        mission_label_column="mission",
    )
    validate_table(lines, "state_budget_lines")
    validate_table(labels, "label_frame", schema=LABEL_FRAME, key=LABEL_FRAME_KEY)
    assert len(lines) == 9
    assert not ((lines["programme_code"] == "423") & (lines["credit_type"] == "AE")).any()
    assert lines.loc[lines["programme_code"] == "731", "amount_eur"].tolist() == [0, 0]
    assert len(labels) == 5
    assert labels.set_index("programme_code").loc["842", "mission_code"] == "ZD"


def test_label_frame_nulls_and_conflicting_labels() -> None:
    frame = pd.DataFrame(
        {
            "year": ["2019"] * 3,
            "programme": ["104", "104", "105"],
            "amount": [1, 1, 1],
            "label": ["Intégration", " Intégration et accès ", None],
        },
        dtype=object,
    )

    def run(frame: pd.DataFrame) -> pd.DataFrame:
        return map_budget_rows(
            frame,
            year=2019,
            source_id="s",
            row_name="row",
            year_column="year",
            programme_column="programme",
            amount_columns={"amount": ("voted", "AE")},
            programme_label_column="label",
        )[1]

    labels = run(frame).set_index("programme_code")
    assert labels.loc["104", "programme_label"] == "Intégration et accès"
    assert pd.isna(labels.loc["105", "programme_label"])
    assert pd.isna(labels.loc["105", "mission_code"])
    frame.loc[1, "label"] = "Autre libellé"
    with pytest.raises(BudgetRowError, match="Two programme_label"):
        run(frame)


@pytest.mark.parametrize(
    ("cell", "code"),
    [
        ("Action de la France en Europe et dans le monde - 105", "105"),
        ("ARTE France - 842 ", "842"),
        ("Plan 2030 - 129", "129"),
        ("Programme sans tiret 369", "369"),
    ],
)
def test_programme_code_of_a_cell_is_the_three_digits_at_the_end(cell: str, code: str) -> None:
    assert programme_code_of_cell(cell) == code


@pytest.mark.parametrize("cell", ["Programme - 12", "Programme 1050", "Programme", ""])
def test_a_cell_with_no_code_of_three_digits_at_the_end_fails(cell: str) -> None:
    with pytest.raises(BudgetRowError):
        programme_code_of_cell(cell)


@pytest.mark.parametrize(
    "amount",
    [
        pytest.param("12,345", id="text-with-3-decimals"),
        pytest.param(Decimal("12.345"), id="decimal-with-3-decimals"),
    ],
)
def test_an_amount_that_is_not_in_euros_and_cents_names_the_source_the_row_and_the_column(
    amount: object,
) -> None:
    frame = rows(("2019", "BG", "105", "2", "1"), ("2019", "BG", "105", "2", amount))
    frame.index = pd.Index([4, 9])
    with pytest.raises(AmountError, match=r"^s: row 9, column 'amount': amount .* decimals"):
        map_simple(frame)


def test_an_unknown_part_names_the_row_when_the_caller_gives_the_noun_of_its_index() -> None:
    frame = rows(("2019", "BG", "105", "2", "1"), ("2019", "XX", "105", "2", "1"))
    frame.index = pd.Index([4, 9])
    with pytest.raises(BudgetRowError, match=r"^s: line 9: Unknown budget part: 'XX'"):
        map_credit_rows(
            frame,
            parts=("BG",),
            part_column="part",
            amount_columns={"amount": ("voted", "CP")},
            year=2019,
            source_id="s",
            year_column="year",
            programme_column="programme",
            row_name="line",
        )


@pytest.mark.parametrize("cell", [12.345, "12,345"], ids=["float", "text"])
def test_a_cell_with_3_decimals_is_read_exactly_by_the_reader_of_numbers_that_are_not_euros(
    cell: object,
) -> None:
    assert exact_cell_amount(cell, "x") == Decimal("12.345")


@pytest.mark.parametrize("cell", [12.345, "12,345"], ids=["float", "text"])
def test_the_workbook_reader_of_euros_refuses_a_cell_with_3_decimals_and_names_it(
    cell: object,
) -> None:
    with pytest.raises(AmountError, match=r"^s: row 5, column 'AE': amount 12.345 has more"):
        exact_euro_cell_amount(cell, "s: row 5, column 'AE'")


@pytest.mark.parametrize(
    ("codes", "message"),
    [
        pytest.param([None], r"^s: record 1: programme None \(null or missing\)", id="null"),
        pytest.param([""], r"^s: record 1: programme '' is not a three-digit code", id="empty"),
        pytest.param(
            ["105", "6"], r"^s: record 2: programme '6' is not a three-digit code", id="short"
        ),
        pytest.param(["105", "601"], r"^s: programmes \['601'\] are not of the part BG", id="part"),
    ],
)
def test_check_programmes_names_the_source_and_the_record_of_a_bad_code(
    codes: list[str | None], message: str
) -> None:
    table = pd.DataFrame({"programme": codes}, index=range(1, len(codes) + 1))
    with pytest.raises(BudgetRowError, match=message):
        check_programmes(table, "BG", "s", row_name="record")


def test_check_programmes_accepts_codes_of_the_part() -> None:
    table = pd.DataFrame({"programme": ["105", "203"]}, index=[1, 2])
    check_programmes(table, "BG", "s", row_name="record")
