import dataclasses
from decimal import Decimal
from pathlib import Path

import pytest

from core.parse.budget_rows import BudgetRowError, loaded_total
from core.sources.manifest import load_manifest
from core.tables.execution_2010_2012 import (
    entry_year,
    parse_execution,
    read_execution,
    records_off_total,
)
from core.tables.schemas import LABEL_FRAME, LABEL_FRAME_KEY
from core.tables.writer import validate_table
from tests.raw import RAW, require_pinned

FIXTURES = Path(__file__).parent / "fixtures" / "execution_2010_2012"
SOURCE = "fixture"
ALL_PARTS = ("BG", "CAS", "CCF")


def parsed(name: str, year: int, credit: str, parts: tuple[str, ...], table=None):
    table = read_execution(FIXTURES / name, SOURCE) if table is None else table
    result = parse_execution(table, source_id=SOURCE, year=year, credit_type=credit, parts=parts)
    for rows, labels in result.values():
        validate_table(rows, "state_budget_lines")
        validate_table(labels, "label_frame", schema=LABEL_FRAME, key=LABEL_FRAME_KEY)
    return result


def amounts(result, part: str, credit: str) -> dict[tuple[str, str], float]:
    rows = result[(part, credit)][0]
    return {(r.programme_code, r.title_group): r.amount_eur for r in rows.itertuples()}


def test_wide_2010_puts_title_2_in_t2_and_the_rest_in_other_with_no_mission_label() -> None:
    result = parsed("bg_cp_2010.json", 2010, "CP", ("BG",))
    assert amounts(result, "BG", "CP") == {
        ("209", "T2"): 37570946,
        ("209", "other"): 73435290,
        ("214", "T2"): -28,
        ("214", "other"): 218813409 + 39942,
    }
    labels = result[("BG", "CP")][1]
    assert labels["mission_label"].isna().all()
    assert set(labels["programme_label"]) >= {"Solidarité à l'égard des pays en développement"}


def test_an_empty_title_cell_gives_no_row_and_a_zero_cell_gives_one() -> None:
    result = parsed("bg_cp_2010.json", 2010, "CP", ("BG",))
    rows = result[("BG", "CP")][0]
    assert len(rows) == 4
    only_zero = parsed("cas_ae_2011.json", 2011, "AE", ("CAS",))[("CAS", "AE")][0]
    assert list(zip(only_zero["title_group"], only_zero["amount_eur"], strict=True)) == [
        ("other", 0.0)
    ]


def test_long_2011_sums_each_title_group_of_a_programme() -> None:
    result = parsed("bg_ae_2011_long.json", 2011, "AE", ("BG",))
    assert amounts(result, "BG", "AE") == {
        ("105", "T2"): 63347612 + 4106599,
        ("105", "other"): 17021463 - 9229 + 2485085 + 1112362 + 2169238 + 41697548,
    }
    assert result[("BG", "AE")][1]["mission_label"].notna().all()


def test_wide_2012_gives_the_three_parts_from_the_programme_code() -> None:
    result = parsed("cp_2012.json", 2012, "CP", ALL_PARTS)
    assert set(result) == {("BG", "CP"), ("CAS", "CP"), ("CCF", "CP")}
    assert set(amounts(result, "CAS", "CP")) == {("731", "other")}
    assert amounts(result, "CCF", "CP") == {("842", "other"): 268145230}
    assert amounts(result, "BG", "CP")[("134", "other")] == 34888633 + 166958225 - 120000000
    assert result[("CCF", "CP")][1]["mission_label"].tolist() == ["Avances à l'audiovisuel public"]


def test_a_ministry_dataset_gives_no_mission_label_and_a_text_amount_is_read() -> None:
    result = parsed("ccf_ae_2010.json", 2010, "AE", ("CCF",))
    assert amounts(result, "CCF", "AE") == {("842", "other"): 241934420}
    assert result[("CCF", "AE")][1]["mission_label"].isna().all()


@pytest.mark.parametrize(
    ("name", "year", "credit", "parts", "code", "message"),
    [
        ("bg_cp_2010.json", 2010, "CP", ("BG",), "775", "CAS"),
        ("cp_2012.json", 2012, "CP", ALL_PARTS, "612", "BA"),
    ],
)
def test_a_programme_of_a_part_that_the_dataset_does_not_hold_fails(
    name, year, credit, parts, code, message
) -> None:
    table = read_execution(FIXTURES / name, SOURCE)
    table[next(c for c in ("pgm", "programme") if c in table.columns)] = code
    with pytest.raises(BudgetRowError, match=message):
        parsed(name, year, credit, parts, table)


def test_an_unknown_title_makes_the_parser_fail_and_names_it() -> None:
    table = read_execution(FIXTURES / "bg_ae_2011_long.json", SOURCE)
    table.loc[1, "t_categorie"] = "T9"
    with pytest.raises(BudgetRowError, match="'9'"):
        parsed("bg_ae_2011_long.json", 2011, "AE", ("BG",), table)


def test_a_category_that_is_not_a_title_names_its_record() -> None:
    table = read_execution(FIXTURES / "bg_ae_2011_long.json", SOURCE)
    table.loc[2, "t_categorie"] = "9"
    with pytest.raises(BudgetRowError, match=r"record 2: t_categorie \['9'\], expected T1"):
        parsed("bg_ae_2011_long.json", 2011, "AE", ("BG",), table)


def test_a_record_that_is_off_its_total_general_makes_the_parser_fail_and_names_it() -> None:
    table = read_execution(FIXTURES / "bg_cp_2010.json", SOURCE).drop(columns="t3")
    with pytest.raises(BudgetRowError, match=r"total_general differs .*first records \[1"):
        parsed("bg_cp_2010.json", 2010, "CP", ("BG",), table)


def test_the_year_is_the_single_year_of_the_manifest_entry() -> None:
    source = load_manifest()["execution-2012-cp"]
    assert entry_year(source) == 2012
    with pytest.raises(BudgetRowError, match="2012 to 2013"):
        entry_year(dataclasses.replace(source, last_year=2013))


def test_records_off_total_lists_the_records_that_differ() -> None:
    table = read_execution(FIXTURES / "bg_cp_2010.json", SOURCE)
    assert records_off_total(table) == []
    table.loc[2, "t3"] += Decimal(1)
    assert records_off_total(table) == [2]
    assert records_off_total(table.drop(index=1)) == [2]
    assert records_off_total(read_execution(FIXTURES / "cp_2012.json", SOURCE)) == []


MEASURED = {
    ("execution-2010-bg-ae", "BG"): "408070724923",
    ("execution-2010-bg-cp", "BG"): "412638450240",
    ("execution-2010-cas-ae", "CAS"): "58471048734",
    ("execution-2010-cas-cp", "CAS"): "58656644709",
    ("execution-2010-ccf-ae", "CCF"): "87275326324",
    ("execution-2010-ccf-cp", "CCF"): "74563349897",
    ("execution-2011-bg-ae", "BG"): "380172108444",
    ("execution-2011-bg-cp", "BG"): "375646668584",
    ("execution-2011-cas-ae", "CAS"): "55367495877",
    ("execution-2011-cas-cp", "CAS"): "55472157450",
    ("execution-2011-ccf-ae", "CCF"): "95459810494",
    ("execution-2011-ccf-cp", "CCF"): "102458126149",
    ("execution-2012-ae", "BG"): "388150081016",
    ("execution-2012-cp", "BG"): "390094314407",
    ("execution-2012-ae", "CAS"): "70049326996",
    ("execution-2012-cp", "CAS"): "69260353036",
    ("execution-2012-ae", "CCF"): "98693014467",
    ("execution-2012-cp", "CCF"): "98374650895",
}


@pytest.mark.parametrize(("source_id", "part"), list(MEASURED))
def test_full_records_match_the_measured_totals_and_total_general(
    source_id: str, part: str
) -> None:
    require_pinned(f"{source_id}/records.json")
    manifest = load_manifest()
    year = entry_year(manifest[source_id])
    credit = source_id.rsplit("-", 1)[1].upper()
    table = read_execution(RAW / source_id / "records.json", source_id)
    parts = ALL_PARTS if year == 2012 else (part,)
    result = parse_execution(table, source_id=source_id, year=year, credit_type=credit, parts=parts)
    assert loaded_total(result[(part, credit)][0]) == Decimal(MEASURED[(source_id, part)])
    assert records_off_total(table) == []


@pytest.mark.parametrize(
    ("name", "record", "column", "value", "message"),
    [
        ("bg_cp_2010.json", 2, "pgm", "751", r"parts \['CAS'\] \(record 2\)"),
        ("bg_cp_2010.json", 2, "pgm", None, r"record 2: programme nan \(null or missing\)"),
        ("bg_ae_2011_long.json", 3, "programme", "751", r"parts \['CAS'\] \(record 3\)"),
    ],
    ids=["wide-other-part", "wide-null-programme", "long-other-part"],
)
def test_a_bad_programme_names_the_record_in_both_shapes(
    name, record, column, value, message
) -> None:
    table = read_execution(FIXTURES / name, SOURCE)
    table.loc[record, column] = value
    with pytest.raises(BudgetRowError, match=message):
        parsed(name, 2010, "CP", ("BG",), table)
