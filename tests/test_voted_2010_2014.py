import dataclasses
from decimal import Decimal
from pathlib import Path

import pytest

from core.parse.budget_rows import BudgetRowError, loaded_total, title_group_of
from core.sources.manifest import load_manifest
from core.tables.annex import records_off_annex_total
from core.tables.schemas import LABEL_FRAME, LABEL_FRAME_KEY
from core.tables.voted_2010_2014 import (
    entry_year,
    parse_voted,
    parse_voted_annex,
    read_voted,
    records_off_vote,
)
from core.tables.writer import validate_table
from tests.raw import RAW, require_pinned

FIXTURES = Path(__file__).parent / "fixtures" / "voted_2010_2014"
SOURCE = "fixture"


def checked(result):
    for rows, labels in result.values():
        validate_table(rows, "state_budget_lines")
        validate_table(labels, "label_frame", schema=LABEL_FRAME, key=LABEL_FRAME_KEY)
    return result


def voted(name: str, year: int, part: str, table=None):
    table = read_voted(FIXTURES / name, SOURCE) if table is None else table
    return checked(parse_voted(table, source_id=SOURCE, year=year, part=part))


def amounts(result, key: tuple[int, str, str, str]) -> dict[tuple[str, str], float]:
    return {(r.programme_code, r.title_group): r.amount_eur for r in result[key][0].itertuples()}


def test_voted_2011_gives_three_stages_of_2011_and_only_voted_of_2010() -> None:
    result = voted("bg_2011.json", 2011, "BG")
    assert {key[:2] for key in result} == {
        (2011, "bill"),
        (2011, "amendments"),
        (2011, "voted"),
        (2010, "voted"),
    }
    assert amounts(result, (2011, "bill", "BG", "AE")) == {
        ("304", "other"): 700000000 + 4770000 + 230000,
        ("105", "other"): 125304524 + 10442527,
        ("105", "T2"): 99326245,
    }
    assert amounts(result, (2011, "voted", "BG", "CP"))[("105", "other")] == 129535589 + 15498379
    assert (
        amounts(result, (2010, "voted", "BG", "AE"))[("304", "other")]
        == 1591891393 + 9761000 + 300000
    )
    assert amounts(result, (2010, "voted", "BG", "CP"))[("105", "T2")] == 99949380


def test_a_negative_amendment_is_kept_in_the_sum() -> None:
    result = voted("bg_2011.json", 2011, "BG")
    assert amounts(result, (2011, "amendments", "BG", "AE")) == {
        ("304", "other"): -13069336 + 41500 + 0,
        ("105", "other"): -101192 - 8433,
        ("105", "T2"): 0,
    }


def test_labels_have_a_mission_and_no_programme_label() -> None:
    labels = voted("bg_2011.json", 2011, "BG")[(2011, "voted", "BG", "AE")][1]
    assert labels["programme_label"].isna().all()
    assert set(labels["mission_label"]) == {
        "Solidarité, insertion et égalité des chances",
        "Action extérieure de l'État",
    }


def test_2013_gives_the_title_group_from_the_first_digit_of_the_category() -> None:
    result = voted("bg_2013.json", 2013, "BG")
    assert amounts(result, (2013, "voted", "BG", "AE")) == {
        ("207", "other"): 3299713 + 840000,
        ("207", "T2"): 31598907 + 45509733 + 96728,
        ("501", "other"): 103483252,
    }
    assert {key[:2] for key in result} == {(2013, "bill"), (2013, "amendments"), (2013, "voted")}


def test_a_ccf_dataset_by_category_gives_part_ccf() -> None:
    result = voted("ccf_2013.json", 2013, "CCF")
    assert set(result) == {
        (2013, stage, "CCF", c) for stage in ("bill", "amendments", "voted") for c in ("AE", "CP")
    }
    assert set(result[(2013, "voted", "CCF", "AE")][0]["title_group"]) == {"other"}
    assert set(result[(2013, "voted", "CCF", "AE")][0]["budget_part"]) == {"CCF"}


def test_the_datasets_of_2012_to_2014_do_not_load_the_year_before() -> None:
    assert {key[:2] for key in voted("bg_2014.json", 2014, "BG")} == {
        (2014, "bill"),
        (2014, "amendments"),
        (2014, "voted"),
    }


@pytest.mark.parametrize(
    ("name", "year", "old", "new"),
    [
        ("bg_2014.json", 2014, "aelf_2013", "aelf_2012"),
        ("bg_2014.json", 2014, "cplf_2013", "cplf_2012"),
        ("bg_2014.json", 2014, "cplf_2013", "cplf_n1"),
        ("bg_2011.json", 2011, "aelf_2010", "aelf_2009"),
        ("bg_2011.json", 2012, "aelf_2010", "aelf_2010"),
    ],
)
def test_a_column_of_the_year_before_that_is_not_the_year_before_fails(
    name, year, old, new
) -> None:
    table = read_voted(FIXTURES / name, SOURCE).rename(columns={old: new})
    with pytest.raises(BudgetRowError, match="year before"):
        voted(name, year, "BG", table)


def test_the_year_of_the_manifest_entry_is_the_year_of_its_id() -> None:
    manifest = load_manifest()
    assert entry_year(manifest["voted-2011-cas"]) == 2011
    assert entry_year(manifest["voted-2014-ba"]) == 2014
    with pytest.raises(BudgetRowError, match="expected 2013 to 2013"):
        entry_year(dataclasses.replace(manifest["voted-2013-bg"], last_year=2014))


def test_a_programme_of_another_part_fails() -> None:
    with pytest.raises(BudgetRowError, match=r"\['751'\] are not of the part BG"):
        voted("cas_2011.json", 2011, "BG")


def test_an_unknown_title_makes_the_parser_fail_and_names_it() -> None:
    table = read_voted(FIXTURES / "bg_2011.json", SOURCE)
    table.loc[4, "titre"] = "9"
    with pytest.raises(BudgetRowError, match="record 4: .*'9'"):
        voted("bg_2011.json", 2011, "BG", table)


@pytest.mark.parametrize(
    ("drop_fields", "message"),
    [
        pytest.param(False, "record 1: no titre or categorie", id="empty-title-of-a-record"),
        pytest.param(True, "no field titre or categorie in the records", id="no-title-field"),
    ],
)
def test_a_record_with_no_title_fails(drop_fields: bool, message: str) -> None:
    table = read_voted(FIXTURES / "bg_2011.json", SOURCE)
    if drop_fields:
        table = table.drop(columns=[c for c in ("titre", "categorie") if c in table.columns])
    else:
        table.loc[1, "titre"] = None
    with pytest.raises(BudgetRowError, match=message):
        voted("bg_2011.json", 2011, "BG", table)


def test_a_record_that_is_off_its_vote_makes_the_parser_fail_and_names_it() -> None:
    table = read_voted(FIXTURES / "bg_2011.json", SOURCE)
    assert records_off_vote(table) == []
    table.loc[3, "cpamt"] += Decimal(1)
    assert records_off_vote(table) == [3]
    assert records_off_vote(table.drop(index=1)) == [3]
    with pytest.raises(BudgetRowError, match=r"first records \[3\]"):
        voted("bg_2011.json", 2011, "BG", table)


def test_an_annex_dataset_gives_part_ba_with_the_title_groups_of_its_columns() -> None:
    table = read_voted(FIXTURES / "ba_2012.json", SOURCE)
    result = checked(parse_voted_annex(table, source_id=SOURCE, year=2012))
    assert set(result) == {(2012, "voted", "BA", "AE"), (2012, "voted", "BA", "CP")}
    assert amounts(result, (2012, "voted", "BA", "AE")) == {
        ("613", "T2"): 1104687753,
        ("613", "other"): 445404469,
        ("624", "T2"): 0,
        ("624", "other"): 86046571,
    }
    assert amounts(result, (2012, "voted", "BA", "CP"))[("613", "other")] == 439648470
    assert set(result[(2012, "voted", "BA", "CP")][0]["budget_part"]) == {"BA"}
    assert result[(2012, "voted", "BA", "AE")][1]["programme_label"].isna().all()


def test_an_annex_record_that_is_off_its_total_fails_and_a_programme_of_another_part_fails() -> (
    None
):
    table = read_voted(FIXTURES / "ba_2012.json", SOURCE)
    assert records_off_annex_total(table) == []
    table.loc[2, "ae_autres_titres"] += Decimal(1)
    assert records_off_annex_total(table) == [2]
    assert records_off_annex_total(table.drop(index=1)) == [2]
    with pytest.raises(BudgetRowError, match=r"first records \[2\]"):
        parse_voted_annex(table, source_id=SOURCE, year=2012)
    other = read_voted(FIXTURES / "bg_2014.json", SOURCE)
    with pytest.raises(BudgetRowError, match="not of the part BA"):
        parse_voted_annex(other, source_id=SOURCE, year=2014)


MEASURED = {
    ("voted-2011-bg", 2011, "bill"): (378380826683, 368557871114),
    ("voted-2011-bg", 2011, "amendments"): (135191934, -15608066),
    ("voted-2011-bg", 2011, "voted"): (378516018617, 368542263048),
    ("voted-2011-bg", 2010, "voted"): (378607060452, 375318937490),
    ("voted-2011-cas", 2011, "voted"): (60570333751, 60570333751),
    ("voted-2011-cas", 2010, "voted"): (57950543529, 57955543529),
    ("voted-2011-ccf", 2011, "voted"): (99099352536, 105044352536),
    ("voted-2011-ccf", 2010, "voted"): (72419668620, 72152668620),
    ("voted-2012-bg", 2012, "bill"): (381198744731, 376625794147),
    ("voted-2012-bg", 2012, "amendments"): (-452511150, -474276804),
    ("voted-2012-bg", 2012, "voted"): (380746233581, 376151517343),
    ("voted-2012-cas", 2012, "voted"): (63953432422, 64053432422),
    ("voted-2012-ccf", 2012, "voted"): (103155431607, 106945431607),
    ("voted-2012-ba", 2012, "voted"): (2394009610, 2387898252),
    ("voted-2013-bg", 2013, "bill"): (390916117185, 395371039655),
    ("voted-2013-bg", 2013, "amendments"): (121167179, 112667179),
    ("voted-2013-bg", 2013, "voted"): (391037284364, 395483706834),
    ("voted-2013-cas", 2013, "voted"): (74545257654, 74525257654),
    ("voted-2013-ccf", 2013, "voted"): (114975564260, 114925564260),
    ("voted-2013-ba", 2013, "voted"): (2496925727, 2499525727),
    ("voted-2014-bg", 2014, "bill"): (410458992562, 407409515462),
    ("voted-2014-bg", 2014, "amendments"): (-41083512, -41083512),
    ("voted-2014-bg", 2014, "voted"): (410417909050, 407368431950),
    ("voted-2014-cas", 2014, "voted"): (70836549025, 70923349025),
    ("voted-2014-ccf", 2014, "voted"): (124253321757, 124236321757),
    ("voted-2014-ba", 2014, "voted"): (2535601727, 2523148697),
}
VOTED_T2 = {2011: 117122817766, 2012: 118067046722, 2013: 120161744988, 2014: 120391810119}


def parse_full(source_id: str):
    year = entry_year(load_manifest()[source_id])
    table = read_voted(RAW / source_id / "records.json", source_id)
    if source_id.endswith("-ba"):
        return parse_voted_annex(table, source_id=source_id, year=year)
    part = source_id.rsplit("-", 1)[1].upper()
    return parse_voted(table, source_id=source_id, year=year, part=part)


@pytest.mark.parametrize("source_id", sorted({key[0] for key in MEASURED}))
def test_full_records_match_the_measured_totals_and_bill_plus_amendments_is_the_vote(
    source_id: str,
) -> None:
    require_pinned(f"{source_id}/records.json")
    result = parse_full(source_id)
    for (name, year, stage), expected in MEASURED.items():
        if name != source_id:
            continue
        for credit, amount in zip(("AE", "CP"), expected, strict=True):
            rows = result[(year, stage, source_id.rsplit("-", 1)[1].upper(), credit)][0]
            assert loaded_total(rows) == Decimal(amount)
            if source_id.endswith("-bg") and stage == "voted" and credit == "AE" and year != 2010:
                assert loaded_total(rows, "T2") == Decimal(VOTED_T2[year])


def test_the_category_rule_gives_the_title_groups_of_the_2012_dataset_by_title() -> None:
    require_pinned("voted-2012-bg/records.json", "voted-2013-bg/records.json")
    column = {"T2": Decimal(0), "other": Decimal(0)}
    for record in read_voted(RAW / "voted-2013-bg" / "records.json", "voted-2013-bg").itertuples():
        column[title_group_of(None, record.categorie)] += record.aelf_2012
    assert column == {"T2": Decimal(118067046722), "other": Decimal(262679186859)}
    voted_2012 = parse_full("voted-2012-bg")[(2012, "voted", "BG", "AE")][0]
    assert Decimal(loaded_total(voted_2012, "T2")) == column["T2"]
    assert Decimal(loaded_total(voted_2012, "other")) == column["other"]


@pytest.mark.parametrize("year", [2012, 2014])
def test_the_columns_of_the_year_before_add_up_to_the_vote_of_the_year_before(year: int) -> None:
    require_pinned(f"voted-{year}-bg/records.json", f"voted-{year - 1}-bg/records.json")
    source_id = f"voted-{year}-bg"
    table = read_voted(RAW / source_id / "records.json", source_id)
    before = parse_full(f"voted-{year - 1}-bg")
    for credit, column in (("AE", f"aelf_{year - 1}"), ("CP", f"cplf_{year - 1}")):
        rows = before[(year - 1, "voted", "BG", credit)][0]
        assert sum(table[column], Decimal(0)) == loaded_total(rows)


@pytest.mark.parametrize(
    ("programme", "message"),
    [(None, "record 3: programme None"), ("30", "record 3: programme '30'")],
    ids=["null", "short-code"],
)
def test_a_record_with_a_null_or_short_programme_names_the_record(programme, message) -> None:
    table = read_voted(FIXTURES / "bg_2011.json", SOURCE)
    table.loc[3, "programme"] = programme
    with pytest.raises(BudgetRowError, match=message):
        voted("bg_2011.json", 2011, "BG", table)


def test_records_with_no_programme_field_name_the_first_record() -> None:
    table = read_voted(FIXTURES / "bg_2011.json", SOURCE).drop(columns="programme")
    with pytest.raises(BudgetRowError, match="record 1: no programme field"):
        voted("bg_2011.json", 2011, "BG", table)


def test_an_annex_programme_of_another_part_names_the_record() -> None:
    table = read_voted(FIXTURES / "ba_2012.json", SOURCE)
    table.loc[2, "programme"] = "751"
    with pytest.raises(BudgetRowError, match=r"\['751'\] are not of the part BA \(record 2\)"):
        parse_voted_annex(table, source_id=SOURCE, year=2012)
