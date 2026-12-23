from decimal import Decimal
from pathlib import Path

import pandas as pd
import pytest

from core.parse.budget_rows import BudgetRowError
from core.parse.decoding import read_table
from core.parse.numbers import AmountError, find_scientific_cells
from core.sources.manifest import load_manifest
from core.tables.execution_g5 import (
    VOTED_FROM,
    check_missions,
    check_opened,
    parse_annex,
    read_annex,
)
from core.tables.schemas import LABEL_FRAME, LABEL_FRAME_KEY
from core.tables.writer import validate_table
from tests.bad_cell import copy_with_bad_cell
from tests.raw import RAW, require_pinned

FIXTURES = Path(__file__).parent / "fixtures" / "decoding"
T2 = "Titre 2 - Dépenses de personnel"
OTHER = "Autres titres - Autres dépenses"
AE_2023 = (
    "Mission;Programme;Titre;LFI;LFR;Report_N-1;Mvts_reglementaires;FDC_et_ADP;"
    "Fongibilite_asymetrique;Total_AE_Ouvertes;AE_Consommees;Modif_Ouvertures;Modif_Annulations"
)
CP_2024 = AE_2023.replace("AE_Ouvertes", "CP_Ouverts").replace(
    "AE_Consommees", "Depenses_constatees"
)
CATEGORIE = "Categorie;"
STAGES_2024 = {
    "voted",
    "amending_laws",
    "carried_over",
    "regulatory_moves",
    "funds_attached",
    "asymmetric_fungibility",
    "opened",
    "executed",
}


def csv(header: str, *rows: str) -> pd.DataFrame:
    table = read_table("\n".join([header, *rows]).encode())
    return table.set_axis(range(2, len(table) + 2))


def amounts(rows: pd.DataFrame, **where: str) -> list[Decimal]:
    selected = rows
    for column, value in where.items():
        selected = selected[selected[column] == value]
    return list(selected["amount_eur"])


def test_cp_2024_fixture_gives_the_eight_stages_and_the_two_title_groups() -> None:
    table = read_table(FIXTURES / "Annexe1-Etat_CP-2024.csv")
    parsed = parse_annex(table, annex=1, credit="CP", year=2024, source_id="plrg-2024-execution")
    rows, labels = parsed.rows[("BG", "CP")]
    assert set(rows["stage"]) == STAGES_2024
    assert len(rows) == 8 * len(table)
    assert amounts(rows, programme_code="105", title_group="T2", stage="voted") == [
        Decimal(789227766)
    ]
    assert amounts(rows, programme_code="105", title_group="other", stage="executed") == [
        Decimal("1336284314.54")
    ]
    assert labels["mission_code"].isna().all()
    assert "Action de la France en Europe et dans le monde" in set(labels["programme_label"])
    assert parsed.not_comparable == frozenset()
    validate_table(rows, "state_budget_lines")
    validate_table(labels, "label_frame", schema=LABEL_FRAME, key=LABEL_FRAME_KEY)


@pytest.mark.parametrize("credit", ["AE", "CP"])
def test_2023_gives_the_other_stages_and_no_voted_row(credit: str) -> None:
    if credit == "AE":
        table = csv(
            AE_2023,
            f"Défense;Équipement - 146;{OTHER};100;1;2;3;4;5;115;110;0;0",
        )
    else:
        table = read_table(FIXTURES / "Annexe1-Etat_CP-2023.csv")
    rows, _ = parse_annex(
        table, annex=1, credit=credit, year=2023, source_id="execution-2023"
    ).rows[("BG", credit)]
    assert set(rows["stage"]) == STAGES_2024 - {"voted"}
    if credit == "AE":
        assert amounts(rows, stage="opened") == [Decimal(115)]
        assert amounts(rows, stage="executed") == [Decimal(110)]


def test_annexe2_part_comes_from_categorie_or_else_from_the_code() -> None:
    kwargs = {"annex": 2, "credit": "CP", "source_id": "execution-2025"}
    values = "0;0;0;0;0;0;0;0;0;0"
    with_categorie = csv(
        CATEGORIE + CP_2024,
        f"Comptes d’affectation spéciale;Pensions;Pensions civiles - 741;{OTHER};{values}",
        f"Comptes de concours financiers;Prêts;Avances - 832;{OTHER};{values}",
    )
    parsed = parse_annex(with_categorie, year=2025, **kwargs)
    assert {part: len(rows) for (part, _), (rows, _) in parsed.rows.items()} == {"CAS": 8, "CCF": 8}
    without = csv(
        CP_2024,
        f"Pensions;Pensions civiles - 741;{OTHER};{values}",
        f"Prêts;Avances - 832;{OTHER};{values}",
    )
    assert (
        parse_annex(without, year=2023, **kwargs)
        .rows[("CCF", "CP")][0]["programme_code"]
        .eq("832")
        .all()
    )
    wrong = with_categorie.assign(Categorie="Comptes de concours financiers")
    with pytest.raises(BudgetRowError, match="line 2: Categorie disagrees"):
        parse_annex(wrong, year=2025, **kwargs)
    unknown = with_categorie.assign(Categorie=["Comptes de concours financiers", "Foo"])
    with pytest.raises(BudgetRowError, match="execution-2025: line 3: .*part: 'Foo'"):
        parse_annex(unknown, year=2025, **kwargs)


@pytest.mark.parametrize(
    ("cell", "title", "message"),
    [
        ("Police - 601", OTHER, "line 2: Annexe1 holds the parts"),
        ("Police - 701", OTHER, "line 2: Annexe1 holds the parts"),
        ("Police - 801", OTHER, "line 2: Annexe1 holds the parts"),
        ("Police - 176", "Titre 3", "line 2: unknown Titre"),
        ("Police", OTHER, "line 2: 0 cells give the code"),
    ],
)
def test_annexe1_row_that_breaks_a_rule_fails(cell: str, title: str, message: str) -> None:
    table = csv(CP_2024, f"Sécurités;{cell};{title};0;0;0;0;0;0;0;0;0;0")
    with pytest.raises(BudgetRowError, match=message):
        parse_annex(table, annex=1, credit="CP", year=2024, source_id="plrg-2024-execution")


def test_cell_cut_before_its_code_takes_the_code_of_the_one_cp_cell_that_starts_like_it() -> None:
    values = f"{OTHER};0;0;0;0;0;0;0;0;0;0"
    ae = csv(AE_2023, f"Santé;Prévention, sécurité sanitaire et offre de so;{values}")
    kwargs = {"annex": 1, "credit": "AE", "year": 2024, "source_id": "plrg-2024-execution"}
    one = csv(
        CP_2024,
        f"Santé;Prévention, sécurité sanitaire et offre de soins - 379 ;{values}",
        f"Santé;Protection maladie - 183;{values}",
    )
    rows, labels = parse_annex(ae, reference=one, **kwargs).rows[("BG", "AE")]
    assert set(rows["programme_code"]) == {"379"}
    assert labels["programme_label"].tolist() == [
        "Prévention, sécurité sanitaire et offre de soins"
    ]
    two = pd.concat(
        [one, one.assign(Programme="Prévention, sécurité sanitaire et offre de so - 380")]
    )
    for reference in (None, one.iloc[1:], two):
        with pytest.raises(BudgetRowError, match="line 2: .* cells give the code"):
            parse_annex(ae, reference=reference, **kwargs)


def test_executed_cell_in_scientific_notation_is_loaded_as_written_and_not_comparable() -> None:
    table = csv(
        CP_2024,
        f"Remboursements;Remboursements d'impôts - 200;{OTHER};0;0;0;0;0;0;1000;1,37322E+11;0;0",
    )
    parsed = parse_annex(table, annex=1, credit="CP", year=2023, source_id="execution-2023")
    rows, _ = parsed.rows[("BG", "CP")]
    assert amounts(rows, stage="executed") == [Decimal(137322000000)]
    assert parsed.not_comparable == {("BG", "CP", "executed")}


def test_opened_check_lists_a_row_above_the_tolerance_of_each_cell_summed() -> None:
    table = csv(
        CP_2024,
        f"A;Un - 101;{OTHER};10;1;0;0;0;0;12,5;0;0;0",
        f"A;Deux - 102;{OTHER};10;1;0;0;0;0;15;0;0;0",
    )
    check = check_opened(table, "CP")
    assert (check.compared, check.largest) == (2, Decimal(4))
    assert [(item.where, item.difference) for item in check.different] == [
        ("line 3, Deux - 102", Decimal(4))
    ]


def test_opened_check_reads_the_rows_by_their_line_when_the_lines_are_not_contiguous() -> None:
    table = csv(
        CP_2024,
        f"A;Un - 101;{OTHER};10;1;0;0;0;0;11;0;0;0",
        f"A;Deux - 102;{OTHER};10;1;0;0;0;0;15;0;0;0",
    ).set_axis([2, 5])
    check = check_opened(table, "CP")
    assert [(item.where, item.difference) for item in check.different] == [
        ("line 5, Deux - 102", Decimal(4))
    ]


def test_mission_check_compares_the_sum_of_the_programmes_and_lists_what_it_cannot() -> None:
    zeros = "0;0;0;0;0;0"
    annex = {
        "AE": csv(
            AE_2023,
            f"A;Un - 101;{OTHER};{zeros};10;5;0;0",
            f"A;Deux - 102;{OTHER};{zeros};20,5;6;0;0",
        ),
        "CP": csv(CP_2024, f"A;Un - 101;{OTHER};{zeros};30;2;0;0"),
    }
    missions = csv(
        "Mission;AE_Ouvertes;AE_Consommees;CP_Ouverts;CP_Consommes", "A;30;11;30,5;20", "B;1;1;1;1"
    )
    check = check_missions(missions, annex)
    assert check.compared == 4
    assert [(item.where, item.difference) for item in check.different] == [
        ("A, CP_Consommes", Decimal(-18))
    ]
    assert check.not_comparable[0] == "B, AE_Ouvertes, no row"


def test_file_of_another_year_is_refused(tmp_path: Path) -> None:
    source = load_manifest()["plrg-2024-execution"]
    (tmp_path / "Annexe1-Etat_CP-2023.csv").write_text("Mission\n", encoding="utf-8")
    with pytest.raises(BudgetRowError, match="does not end with the year"):
        read_annex(tmp_path / "Annexe1-Etat_CP-2023.csv", source)


#: Rows, programmes, voted (None in 2023: a check), opened and executed of each year, part and
#: credit type of the full files, and the stages that are not comparable (parent issue #26).
TOTALS = {
    (2023, "BG", "AE"): (182, 129, None, "649724675129.28", "590785389677.50", "voe"),
    (2023, "BG", "CP"): (185, 131, None, "614125914014.70", "591887410601.46", "voe"),
    (2023, "CAS", "AE"): (17, 14, None, "92887513840.70", "82418660571.64", ""),
    (2023, "CAS", "CP"): (17, 14, None, "93441073399.50", "82574674986.98", ""),
    (2023, "CCF", "AE"): (20, 20, None, "140942832275", "136134650844.72", "voe"),
    (2023, "CCF", "CP"): (23, 23, None, "140950444544", "136759323640.72", "voe"),
    (2024, "BG", "AE"): (180, 127, "586620606852", "636335505647.54", "575104246155.51", ""),
    (2024, "BG", "CP"): (184, 130, "582031147844", "601024936317.55", "584981581788.17", ""),
    (2024, "CAS", "AE"): (17, 14, "79951764321", "86543190958.27", "79984114615.48", ""),
    (2024, "CAS", "CP"): (17, 14, "79951764321", "86983897736.09", "80003160646.47", ""),
    (2024, "CCF", "AE"): (21, 21, "149122470475", "147944654998", "141205291581.89", ""),
    (2024, "CCF", "CP"): (23, 23, "149112673279", "147768857802", "141181390812.24", ""),
    (2025, "BG", "AE"): (175, 127, "615594222754", "666433680451.27", "591344073901.26", ""),
    (2025, "BG", "CP"): (177, 129, "582396983244", "591452148618.10", "578038661317.33", ""),
    (2025, "CAS", "AE"): (17, 14, "76430492240", "81116486538.82", "75516582634.30", ""),
    (2025, "CAS", "CP"): (17, 14, "76430492240", "81544022987.66", "75380924957.42", ""),
    (2025, "CCF", "AE"): (19, 19, "149750847982", "147484591818", "140955366802.17", ""),
    (2025, "CCF", "CP"): (20, 20, "149879650533", "146760194794", "142045987987.59", ""),
}
#: The `LFI` sums of 2023 (a check, not rows), by part and credit type, as in the issue.
LFI_2023 = {
    ("BG", "AE"): "575839780112",
    ("BG", "CP"): "577037745723",
    ("CAS", "AE"): "84083858477",
    ("CAS", "CP"): "83943858477",
    ("CCF", "AE"): "140738295551",
    ("CCF", "CP"): "140855207820",
}
SOURCES = {2023: "execution-2023", 2024: "plrg-2024-execution", 2025: "execution-2025"}
#: The largest difference of the opened check: 0.5 on the Annexe1 files of 2023, 0 elsewhere.
OPENED_LARGEST = {(2023, 1): "0.5"}


@pytest.mark.parametrize("year", [2023, 2024, 2025])
def test_full_files_give_the_totals_and_the_checks_of_the_issue(year: int) -> None:
    source_id = SOURCES[year]
    source = load_manifest()[source_id]
    folder = RAW / source_id
    require_pinned(
        *(
            f"{source_id}/Annexe{annex}-Etat_{credit}-{year}.csv"
            for annex in (1, 2)
            for credit in ("AE", "CP")
        ),
        f"{source_id}/Annexe1-Etat_AE_CP-{year}.csv",
    )
    tables = {
        (annex, credit): read_annex(folder / f"Annexe{annex}-Etat_{credit}-{year}.csv", source)
        for annex in (1, 2)
        for credit in ("AE", "CP")
    }
    for (annex, credit), table in tables.items():
        kwargs = {
            "annex": annex,
            "credit": credit,
            "source_id": source_id,
            "reference": tables[annex, "CP"] if credit == "AE" else None,
        }
        parsed = parse_annex(table, year=year, **kwargs)
        for (part, _), (rows, labels) in parsed.rows.items():
            count, programmes, voted, opened, executed, off = TOTALS[year, part, credit]
            assert len(rows.drop_duplicates(["programme_code", "title_group"])) == count
            assert rows["programme_code"].nunique() == programmes
            for stage, expected in (("voted", voted), ("opened", opened), ("executed", executed)):
                total = sum(rows.loc[rows["stage"] == stage, "amount_eur"], Decimal(0))
                assert total == (Decimal(expected) if expected else 0), (part, credit, stage)
            assert {s for p, c, s in parsed.not_comparable if (p, c) == (part, credit)} == {
                {"v": "voted", "o": "opened", "e": "executed"}[letter] for letter in off
            }
            validate_table(rows, "state_budget_lines")
            validate_table(labels, "label_frame", schema=LABEL_FRAME, key=LABEL_FRAME_KEY)
        if year == 2023:
            as_voted = parse_annex(table, year=VOTED_FROM, **kwargs)
            for (part, _), (rows, _) in as_voted.rows.items():
                total = sum(rows.loc[rows["stage"] == "voted", "amount_eur"], Decimal(0))
                assert total == Decimal(LFI_2023[part, credit]), (part, credit)
        largest = OPENED_LARGEST.get((year, annex), "0")
        opened_check = check_opened(table, credit)
        assert opened_check.different == []
        assert opened_check.largest == Decimal(largest)
        assert len(opened_check.not_comparable) == (1 if year == 2023 else 0)
        cells = find_scientific_cells(folder / f"Annexe{annex}-Etat_{credit}-{year}.csv")
        assert len(cells) == (3 if year == 2023 else 0)
    missions = read_table(folder / f"Annexe1-Etat_AE_CP-{year}.csv")
    check = check_missions(missions, {"AE": tables[1, "AE"], "CP": tables[1, "CP"]})
    assert check.different == []
    assert len(missions) == 33
    assert check.largest == Decimal("1.2" if year == 2023 else "0")
    assert len(check.not_comparable) == (4 if year == 2023 else 0)


@pytest.mark.parametrize("shift", ["blank-line", "quoted-break"])
def test_a_bad_amount_names_the_line_and_the_column_after_a_blank_line_or_a_quoted_break(
    tmp_path: Path, shift: str
) -> None:
    name = "Annexe1-Etat_CP-2024.csv"
    line = copy_with_bad_cell(
        FIXTURES / name,
        tmp_path / name,
        amount_column="Total_CP_Ouverts",
        label_column="Mission",
        shift=shift,
    )
    source = load_manifest()["plrg-2024-execution"]
    table = read_annex(tmp_path / name, source)
    with pytest.raises(AmountError, match=rf"plrg-2024: line {line}, column 'Total_CP_Ouverts'"):
        parse_annex(table, annex=1, credit="CP", year=2024, source_id="plrg-2024")
