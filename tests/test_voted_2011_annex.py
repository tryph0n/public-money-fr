from decimal import Decimal
from pathlib import Path

import pytest

from core.parse.budget_rows import BudgetRowError, loaded_total
from core.parse.numbers import AmountError
from core.tables.schemas import LABEL_FRAME, LABEL_FRAME_KEY
from core.tables.voted_2011_annex import parse_voted_annex_attachment, read_attachment
from core.tables.writer import validate_table

FIXTURE = Path(__file__).parent / "fixtures" / "voted_2011_annex" / "attachment.csv"
SOURCE = "voted-2011-ba"
ENCODING = "cp1252"
SMALL = (
    "GESTION;2011;;;;;;;;;;;;\r\n;;;;;;;;;;;;;\r\n;;;;;;Donnees;;;;;;;\r\n"
    "Budget annexe ;Libellé;Programme;Libellé programme;Action;Libellé action;"
    "AELF 2010;AEPLF;AEAMT;AELF;CPLF 2010;CPPLF;CPAMT;CPLF\r\n"
    "91;Mission A;611;Programme A;01;Action 1;10;20;-5;15;0;;;4\r\n"
    ";;;;02;Action 2;;1 000;0;1 000;7;8;0;8\r\n"
    ";;Total 611;;;;10;1 020;-5;1 015;7;8;0;12\r\n"
    ";Total Mission A;;;;;10;1 020;-5;1 015;7;8;0;12\r\n"
    "Total;;;;;;10;1 020;-5;1 015;7;8;0;12\r\n"
)


def parse(text: str, tmp_path: Path):
    path = tmp_path / "attachment.csv"
    path.write_bytes(text.encode(ENCODING))
    table = read_attachment(path, SOURCE, 2011)
    return parse_voted_annex_attachment(table, source_id=SOURCE, year=2011)


def test_the_attachment_gives_unsplit_ba_rows_of_2010_and_2011_with_no_row_for_a_total() -> None:
    table = read_attachment(FIXTURE, SOURCE, 2011)
    result = parse_voted_annex_attachment(table, source_id=SOURCE, year=2011)
    assert {key[:2] for key in result} == {
        (2011, "bill"),
        (2011, "amendments"),
        (2011, "voted"),
        (2010, "voted"),
    }
    for (_, _, part, _), (rows, labels) in result.items():
        validate_table(rows, "state_budget_lines")
        validate_table(labels, "label_frame", schema=LABEL_FRAME, key=LABEL_FRAME_KEY)
        assert part == "BA"
        assert set(rows["title_group"]) == {"unsplit"}
        assert sorted(rows["programme_code"]) == ["611", "612", "613", "614", "623", "624"]
    expected = {
        (2010, "voted"): ("2298277159", "2273482741"),
        (2011, "bill"): ("2351609586", "2352026371"),
        (2011, "voted"): ("2351609586", "2352026371"),
    }
    for (year, stage), (ae, cp) in expected.items():
        assert loaded_total(result[(year, stage, "BA", "AE")][0]) == Decimal(ae)
        assert loaded_total(result[(year, stage, "BA", "CP")][0]) == Decimal(cp)
    by_programme = {
        r.programme_code: r.amount_eur for r in result[(2011, "voted", "BA", "AE")][0].itertuples()
    }
    assert by_programme["613"] == 1102288110 + 36297800 + 375817000
    assert by_programme["624"] == 74243433 + 10085353


def test_the_group_cells_fill_down_and_the_labels_are_those_of_the_file() -> None:
    table = read_attachment(FIXTURE, SOURCE, 2011)
    labels = parse_voted_annex_attachment(table, source_id=SOURCE, year=2011)[
        (2011, "voted", "BA", "CP")
    ][1].set_index("programme_code")
    assert labels.loc["612", "programme_label"] == "Navigation aérienne"
    assert labels.loc["612", "mission_label"] == "Contrôle et exploitation aériens"
    assert (
        labels.loc["624", "mission_label"]
        == "Publications officielles et information administrative"
    )


def test_a_negative_amount_is_kept_an_empty_cell_gives_no_row_and_zero_gives_one(
    tmp_path: Path,
) -> None:
    result = parse(SMALL, tmp_path)

    def amount(key: tuple[int, str, str, str]) -> dict[str, float]:
        return {r.programme_code: r.amount_eur for r in result[key][0].itertuples()}

    assert amount((2011, "amendments", "BA", "AE")) == {"611": -5.0}
    assert amount((2011, "amendments", "BA", "CP")) == {"611": 0.0}
    assert amount((2011, "bill", "BA", "CP")) == {"611": 8.0}
    assert amount((2010, "voted", "BA", "CP")) == {"611": 7.0}
    assert amount((2011, "voted", "BA", "CP")) == {"611": 12.0}


@pytest.mark.parametrize(
    ("old", "new", "named"),
    [
        (";;Total 611;;;;10;", ";;Total 611;;;;11;", "Total 611"),
        (";Total Mission A;;;;;10;", ";Total Mission A;;;;;11;", "Total Mission A"),
        ("Total;;;;;;10;", "Total;;;;;;11;", "'Total'"),
        (
            ";;Total 611;;;;10;1 020;-5;1 015;7;8;0;12",
            ";;Total 612;;;;10;1 020;-5;1 015;7;8;0;12",
            "Total 612",
        ),
    ],
)
def test_a_total_line_that_differs_from_its_rows_fails_and_names_the_line(
    tmp_path: Path, old: str, new: str, named: str
) -> None:
    assert old in SMALL
    with pytest.raises(BudgetRowError, match=named):
        parse(SMALL.replace(old, new), tmp_path)


MISSING_TOTALS = [
    (";;Total 611;;;;10;1 020;-5;1 015;7;8;0;12\r\n", "", "programme 611 has no Total"),
    (
        ";Total Mission A;;;;;10;1 020;-5;1 015;7;8;0;12\r\n",
        "",
        "annex budget 'Mission A' has no Total",
    ),
    ("Total;;;;;;10;1 020;-5;1 015;7;8;0;12\r\n", "", "no Total line at its end"),
    (
        "Total;;;;;;10;1 020;-5;1 015;7;8;0;12\r\n",
        "Total;;;;;;10;1 020;-5;1 015;7;8;0;12\r\n91;;612;P;01;A;1;1;1;1;1;1;1;1\r\n",
        "comes after the Total",
    ),
    (
        ";;Total 611;;;;10;1 020;-5;1 015;7;8;0;12\r\n",
        ";;Total 611;;;;10;1 020;-5;1 015;7;8;0;12\r\n" * 2,
        "has no rows above it",
    ),
]


@pytest.mark.parametrize(("old", "new", "named"), MISSING_TOTALS)
def test_a_missing_total_line_or_a_line_after_the_grand_total_fails(
    tmp_path: Path, old: str, new: str, named: str
) -> None:
    assert old in SMALL
    with pytest.raises(BudgetRowError, match=named):
        parse(SMALL.replace(old, new), tmp_path)


def test_a_programme_that_does_not_start_with_6_fails_and_names_it(tmp_path: Path) -> None:
    with pytest.raises(BudgetRowError, match="523"):
        parse(SMALL.replace("611", "523"), tmp_path)


def test_a_line_that_is_neither_an_action_nor_a_total_fails(tmp_path: Path) -> None:
    with pytest.raises(BudgetRowError, match="neither an action nor a Total line"):
        parse(SMALL.replace("Total;;;;;;", "Sum;;;;;;"), tmp_path)


def test_a_file_of_another_year_fails(tmp_path: Path) -> None:
    path = tmp_path / "attachment.csv"
    path.write_bytes(SMALL.replace("GESTION;2011", "GESTION;2012").encode(ENCODING))
    with pytest.raises(BudgetRowError, match="GESTION;2011"):
        read_attachment(path, SOURCE, 2011)
    with pytest.raises(BudgetRowError, match="not the year before 2011"):
        parse(SMALL.replace("AELF 2010", "AELF 2009"), tmp_path)


BLANK_LINE_BEFORE = "\r\n;;;;02;Action 2;"


@pytest.mark.parametrize(
    ("old", "new", "error", "named"),
    [
        pytest.param(
            "1 000;0;1 000;7",
            "1 000;0;1 0x0;7",
            AmountError,
            "line 8, column 'aelf'",
            id="amount-of-an-action-row",
        ),
        pytest.param(
            "1 000;0;1 000;7",
            "1 000;0;1 000,123;7",
            AmountError,
            "line 8, column 'aelf': amount 1000.123 has more than 2 decimals",
            id="amount-of-an-action-row-with-3-decimals",
        ),
        pytest.param(
            ";;Total 611;;;;10;1 020;",
            ";;Total 611;;;;10;1 0x0;",
            AmountError,
            "line 9, column 'aeplf'",
            id="amount-of-a-total-line",
        ),
        pytest.param(
            ";;Total 611;;;;10;",
            ";;Total 611;;;;11;",
            BudgetRowError,
            "line 9: 'Total 611'",
            id="total-that-differs",
        ),
        pytest.param(
            "Total;;;;;;10;1 020;-5;1 015;7;8;0;12\r\n",
            "Total;;;;;;10;1 020;-5;1 015;7;8;0;12\r\n91;;612;P;01;A;1;1;1;1;1;1;1;1\r\n",
            BudgetRowError,
            "line 12 comes after the Total",
            id="line-after-the-grand-total",
        ),
        pytest.param(
            "611",
            "523",
            BudgetRowError,
            r"\['523'\] are not of the part BA \(line 5, 8\)",
            id="programme-of-another-part",
        ),
        pytest.param(
            ";;Total 611;;;;10;1 020;-5;1 015;7;8;0;12\r\n",
            "",
            BudgetRowError,
            "line 9: programme 611 has no Total line",
            id="group-without-total-line",
        ),
    ],
)
def test_an_error_of_a_row_names_the_line_in_the_file_after_a_blank_line_and_a_quoted_break(
    tmp_path: Path, old: str, new: str, error: type[Exception], named: str
) -> None:
    text = SMALL.replace(";Action 1;", ';"Action\r\n1";', 1)
    text = text.replace(";;;;02;Action 2;", BLANK_LINE_BEFORE, 1)
    assert old in text
    with pytest.raises(error, match=named):
        parse(text.replace(old, new), tmp_path)
