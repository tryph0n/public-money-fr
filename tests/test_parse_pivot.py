from pathlib import Path

import pytest

from core.parse.budget_rows import BudgetRowError, loaded_total
from core.parse.numbers import AmountError
from core.parse.pivot import (
    PivotError,
    expected_year,
    pivot_rows,
    pivot_title_group,
    read_pivot,
    year_before_column,
)
from core.sources.manifest import load_manifest
from core.tables.schemas import LABEL_FRAME, LABEL_FRAME_KEY
from core.tables.writer import validate_table

FIXTURES = Path(__file__).parent / "fixtures" / "g2_pivot"
EXEC_CCF = FIXTURES / "PLR2015-Exec-Msn_AE-CCF.csv"
EXEC_ALL = FIXTURES / "PLR2014-Exec-Msn_CP.csv"
VOTED_2017 = FIXTURES / "LFI2017-BG-Action_Titre.csv"
VOTED_2016 = FIXTURES / "LFI2016-BG-Action_Titre.csv"
ANNEX_2016 = FIXTURES / "LFI2016-T2_HT2-BA-Programme.csv"
WRONG_YEAR = FIXTURES / "LFI2017-T2_HT2-CCF-Programme.csv"


def edited(tmp_path: Path, source: Path, old: bytes, new: bytes) -> Path:
    path = tmp_path / source.name
    path.write_bytes(source.read_bytes().replace(old, new, 1))
    return path


@pytest.mark.parametrize(
    ("path", "year", "part", "credit", "header_line", "first_columns"),
    [
        (EXEC_CCF, 2015, "CCF", "AE", 5, ["mission", "programme", "libellé programme"]),
        (EXEC_ALL, 2014, None, "CP", 5, ["mission", "programme", "libellé programme"]),
        (VOTED_2017, 2017, "BG", None, 4, ["mission", "programme", "action"]),
        (ANNEX_2016, 2016, "BA", None, 4, ["mission", "ministère", "programme"]),
    ],
)
def test_preamble_and_header(path, year, part, credit, header_line, first_columns):
    pivot = read_pivot(path, year)
    assert (pivot.year, pivot.budget_part, pivot.credit_type) == (year, part, credit)
    assert pivot.header_line == header_line
    assert list(pivot.rows.columns[:3]) == first_columns
    assert not any(column.startswith("unnamed") for column in pivot.rows.columns)


def test_execution_columns_end_at_the_total():
    assert read_pivot(EXEC_CCF, 2015).rows.columns[-1] == "total général"


def test_entry_that_covers_two_years_needs_the_year():
    entry = load_manifest()["voted-2016"]
    assert (entry.first_year, entry.last_year) == (2015, 2016)
    assert read_pivot(VOTED_2016, expected_year(entry, 2016)).year == 2016
    with pytest.raises(PivotError, match="must pass the year"):
        expected_year(entry)
    with pytest.raises(PivotError, match="outside"):
        expected_year(entry, 2017)
    assert expected_year(load_manifest()["voted-2017"]) == 2017


def test_year_of_the_file_is_checked(tmp_path):
    with pytest.raises(PivotError, match="2016.*2017"):
        read_pivot(WRONG_YEAR, 2017)


def test_unknown_budget_part_fails(tmp_path):
    path = edited(tmp_path, EXEC_CCF, b"Comptes de concours financiers", b"Autre")
    with pytest.raises(PivotError, match="Autre"):
        read_pivot(path, 2015)


@pytest.mark.parametrize("code", ["0", "8", "", "x"])
def test_unknown_title_code_fails(code):
    with pytest.raises(BudgetRowError):
        pivot_title_group(code)


@pytest.mark.parametrize(
    ("code", "group"), [("2", "T2"), ("1", "other"), ("3", "other"), ("7", "other")]
)
def test_title_group(code, group):
    assert pivot_title_group(code) == group


def test_header_cell_with_a_space_is_matched(tmp_path):
    path = edited(tmp_path, VOTED_2016, b";CPLF\r", b"; CPLF\r")
    assert read_pivot(path, 2016).rows.columns[-1] == "cplf"


def test_a_programme_code_with_spaces_is_stripped_in_the_rows(tmp_path):
    path = edited(tmp_path, VOTED_2016, b";105;1;Coordination", b"; 105 ;1;Coordination")
    assert read_pivot(path, 2016).rows["programme"].iloc[0] == "105"


def test_total_row_fails(tmp_path):
    path = edited(tmp_path, ANNEX_2016, b"Contr", b"Total 12;;;785;763;0;763;;\r\nContr")
    with pytest.raises(PivotError, match="line 5.*programme"):
        read_pivot(path, 2016)


def test_scientific_cell_names_file_line_and_column(tmp_path):
    path = edited(tmp_path, ANNEX_2016, b"528 930 269;0", b"1,27055E+11;0")
    with pytest.raises(PivotError, match=r"LFI2016.*line 5.*Total AE"):
        read_pivot(path, 2016)


def test_empty_cell_gives_no_row_and_zero_gives_a_row():
    pivot = read_pivot(EXEC_ALL, 2014)
    empty = pivot_rows(pivot, source_id="s", amount_columns={"t2": ("executed", "CP")}, part="BG")
    zero = pivot_rows(pivot, source_id="s", amount_columns={"t4": ("executed", "CP")}, part="BG")
    assert empty[0]["amount_eur"].tolist() == [59077746.0]
    assert zero[0]["amount_eur"].tolist() == [0.0, 0.0, 0.0]


def test_label_frame_of_execution_file():
    pivot = read_pivot(EXEC_CCF, 2015)
    rows, labels = pivot_rows(
        pivot,
        source_id="s",
        amount_columns={"total général": ("executed", "AE")},
        programme_label_column="libellé programme",
    )
    validate_table(labels, "label_frame", schema=LABEL_FRAME, key=LABEL_FRAME_KEY)
    assert set(rows["budget_part"]) == {"CCF"}
    first = labels.iloc[0]
    assert first["programme_label"] == "Relations avec l'Union monétaire ouest-africaine"
    assert first["mission_label"] == "Accords monétaires internationaux"
    assert first["budget_part"] == "CCF"
    assert labels["mission_code"].isna().all()


def test_all_part_needs_the_parser_to_pass_it():
    with pytest.raises(BudgetRowError, match="pass the part"):
        pivot_rows(
            read_pivot(EXEC_ALL, 2014), source_id="s", amount_columns={"t2": ("executed", "CP")}
        )


def test_actions_of_a_programme_are_summed_and_voted_label_is_null():
    pivot = read_pivot(VOTED_2017, 2017)
    rows, labels = pivot_rows(
        pivot, source_id="s", amount_columns={"cplf": ("voted", "CP")}, title_column="titre"
    )
    validate_table(labels, "label_frame", schema=LABEL_FRAME, key=LABEL_FRAME_KEY)
    assert labels["programme_label"].isna().all()
    got = {(r.programme_code, r.title_group): r.amount_eur for r in rows.itertuples()}
    assert got[("105", "other")] == 20543836 + 2441478 + 15000
    assert len(rows) == len(got)
    assert loaded_total(rows) == sum(
        pivot.rows["cplf"].map(lambda text: int(text.replace(" ", "")))
    )


@pytest.mark.parametrize(
    ("empty_rows", "line"),
    [(b"", 5), (b";;;;;;;;\r\n", 6)],
    ids=["no-empty-row", "empty-row-before"],
)
def test_a_bad_amount_names_the_line_of_the_file_and_the_column(tmp_path, empty_rows, line):
    first_row = b"Contr\xf4le et exploitation a\xe9riens;23;612"
    path = edited(tmp_path, ANNEX_2016, first_row, empty_rows + first_row)
    path = edited(tmp_path, path, b"528 930 269;0", b"-;0")
    pivot = read_pivot(path, 2016)
    with pytest.raises(
        AmountError, match=f"^s: line {line}, column 'total ae': Not an amount: '-'"
    ):
        pivot_rows(pivot, source_id="s", amount_columns={"total ae": ("voted", "AE")})


def test_a_header_with_no_programme_column_stops_the_reader_and_names_the_file(tmp_path):
    path = edited(tmp_path, VOTED_2016, b";Programme;", b";Prog;")
    with pytest.raises(
        PivotError, match=r"^LFI2016-BG-Action_Titre\.csv: no column \['programme'\]"
    ):
        read_pivot(path, 2016)


def test_a_last_line_of_empty_cells_gives_no_row(tmp_path):
    rows = read_pivot(VOTED_2016, 2016).rows
    path = tmp_path / VOTED_2016.name
    path.write_bytes(VOTED_2016.read_bytes() + b";;;;;;;;")
    assert read_pivot(path, 2016).rows.equals(rows)


def test_a_column_name_that_comes_twice_stops_the_reader_and_names_the_file(tmp_path):
    path = edited(tmp_path, VOTED_2016, b"CPLF 2015", b"AELF 2015")
    with pytest.raises(PivotError, match=r"LFI2016-BG-Action_Titre\.csv: .*\['aelf 2015'\]"):
        read_pivot(path, 2016)


@pytest.mark.parametrize(
    ("old", "new", "field", "match"),
    [
        (b"CPLF 2015", b"CPLF 2015", "etplf", r"expected one `etplf <year>` column, got \[\]"),
        (b"CPLF 2015", b"AELF 2014", "aelf", r"got \['aelf 2015', 'aelf 2014'\]"),
        (b"AELF 2015", b"AELF 2014", "aelf", "'aelf 2014' is not the year before 2016"),
    ],
    ids=["no column", "two columns", "column of another year"],
)
def test_year_before_column_needs_exactly_one_column_of_the_year_before(
    tmp_path, old, new, field, match
):
    pivot = read_pivot(edited(tmp_path, VOTED_2016, old, new), 2016)
    with pytest.raises(PivotError, match=rf"LFI2016-BG-Action_Titre\.csv: .*{match}"):
        year_before_column(pivot, field, 2016)
