from decimal import Decimal
from pathlib import Path

import pandas as pd
import pytest

from core.parse.budget_rows import BudgetRowError
from core.parse.decoding import read_table
from core.parse.numbers import AmountError
from core.sources.manifest import load_manifest
from core.tables.execution_ba import (
    CREDIT_OF_FILE,
    check_opened,
    credit_of_file,
    initial_credits,
    parse_ba,
    read_file,
)
from core.tables.schemas import LABEL_FRAME, LABEL_FRAME_KEY
from core.tables.writer import validate_table
from tests.bad_cell import copy_with_bad_cell
from tests.raw import RAW, require_pinned

LEGISLATIVE = "Ouverture_d'AE_liee_aux_mesures_legislatives_(LFR/LFG)"
ASKED = (
    "_a_demander_dans_le_projet_de_loi_relative_aux_resultats_de_la_gestion_et_portant_"
    "approbation_des_comptes_de_l'annee_"
)
BACEA_AE = (
    "Programme;Libelle;AE_Initiales;"
    f"{LEGISLATIVE};Annulation_d'AE_liee_aux_mesures_legislatives_(LFR/LFG);"
    "Ouverture_d'AE_liee_aux_mesures_reglementaires;Annulation_d'AE_liee_aux_mesures_reglementaires;"
    "Recyclage_d'AE;Fongibilite_asymetrique;Total_des_autorisations_d'engagement_;"
    "Autorisations_consommees_brutes;Retablissement_de_credits;Autorisations_consommees_nettes;"
    "Modif_Ouvertures;Modif_Annulations;Autorisations_reportees_a_N+1_"
)
BAPOIA_CP = (
    "Programme;Libelle;CP_Initiales;Modifications_de_credits_de_paiement_liees_aux_mesures_"
    "legislatives;Modifications_de_credits_de_paiement_liees_aux_mesures_reglementaires;"
    "Fongibilite_intertitres;Total_des_credits_de_paiement;Depenses_constatees;"
    "Retablissements_de_credits;Depenses_nettes;Modif_Ouvertures;Modif_Annulations;"
    "Credits_reportes_a_N+1"
)
BAPOIA_CP_2023 = BAPOIA_CP.replace(
    "Modif_Ouvertures;Modif_Annulations",
    f"Modifications_de_credits_de_paiement{ASKED}(ouvertures);"
    f"Modifications_de_credits_de_paiement{ASKED}(annulations)",
)
T2 = "Titre 2 - Dépenses de personnel"
AIRPORTS = "613- Soutien aux prestations de l'aviation civile"
MEMO = "Sans objet;(V) A déduire :  Fonds de concours et ADP (**)"
SOURCE = "plrg-2024-execution"
BACEA_ROWS = (
    f"{AIRPORTS};{T2};1341130265;0;-16000000;0;0;0;-955700;1324174565;1317887820,82;"
    "-955722,62;1316932098,2;0;7242466,8;0",
    f"{AIRPORTS};Titre 5 - Dépenses d'investissement;43089485;0;-2484279;9909757,47;100;"
    "2067026,92;0;52582090,39;10057950,35;0;10057950,35;0;32762078,39;9761961,65",
    f"{MEMO};0;0;0;0;0;0;0;0;0;0;0;0;0;0",
)


def csv(header: str, *rows: str) -> pd.DataFrame:
    table = read_table("\n".join([header, *rows]).encode())
    return table.set_axis(range(2, len(table) + 2))


def stage_amounts(rows: pd.DataFrame, title_group: str, stage: str) -> list[Decimal]:
    selected = rows[(rows["title_group"] == title_group) & (rows["stage"] == stage)]
    return list(selected["amount_eur"])


def test_bacea_ae_gives_the_stages_the_title_groups_and_no_row_for_a_memo_line() -> None:
    table = csv(BACEA_AE, *BACEA_ROWS)
    parsed = parse_ba(table, credit="AE", year=2024, source_id=SOURCE)
    rows, labels = parsed.rows, parsed.labels
    assert set(rows["stage"]) == {
        "voted",
        "amending_laws",
        "regulatory_moves",
        "asymmetric_fungibility",
        "opened",
        "executed",
    }
    assert set(rows["budget_part"]) == {"BA"}
    assert stage_amounts(rows, "T2", "voted") == [Decimal(1341130265)]
    assert stage_amounts(rows, "other", "amending_laws") == [Decimal(-2484279)]
    assert stage_amounts(rows, "other", "regulatory_moves") == [Decimal("9909757.47") + 100]
    assert stage_amounts(rows, "T2", "amending_laws") == [Decimal(-16000000)]
    assert stage_amounts(rows, "other", "executed") == [Decimal("10057950.35")]
    assert parsed.skipped == ["(V) A déduire :  Fonds de concours et ADP (**)"]
    assert set(labels["programme_label"]) == {"Soutien aux prestations de l'aviation civile"}
    assert labels["mission_code"].isna().all()
    assert labels["mission_label"].isna().all()
    validate_table(rows, "state_budget_lines")
    validate_table(labels, "label_frame", schema=LABEL_FRAME, key=LABEL_FRAME_KEY)


def test_bacea_title_5_sums_the_two_regulatory_columns_and_recycling_is_in_opened_only() -> None:
    table = csv(BACEA_AE, *BACEA_ROWS)
    assert check_opened(table, SOURCE).different == []
    rows = parse_ba(table, credit="AE", year=2024, source_id=SOURCE).rows
    stages = sum(
        (
            stage_amounts(rows, "other", stage)[0]
            for stage in ("voted", "amending_laws", "regulatory_moves", "asymmetric_fungibility")
        ),
        Decimal(0),
    )
    assert stage_amounts(rows, "other", "opened")[0] - stages == Decimal("2067026.92")


def test_bapoia_cp_executed_is_depenses_nettes_not_depenses_constatees() -> None:
    table = csv(
        BAPOIA_CP,
        "623 - Edition et diffusion;Titre 3 - Dépenses de fonctionnement;32197044;-2950664;0;"
        "690850,08;29937230,08;30223649,14;-286419,06;29937230,08;0;0;0",
    )
    rows = parse_ba(table, credit="CP", year=2024, source_id=SOURCE).rows
    assert stage_amounts(rows, "other", "executed") == [Decimal("29937230.08")]
    assert stage_amounts(rows, "other", "asymmetric_fungibility") == [Decimal("690850.08")]
    assert stage_amounts(rows, "other", "voted") == [Decimal(32197044)]


def test_2023_gives_no_voted_row_and_reads_amounts_with_spaces() -> None:
    table = csv(
        BAPOIA_CP_2023,
        "623 - Edition et diffusion;Titre 2 - Dépenses de personnel;1 282 000 727,00;0,00;0,00;"
        "0,00;1 282 000 727,00;1 000 000 000,00;0,00;1 000 000 000,00;0,00;0,00;0,00",
    )
    parsed = parse_ba(table, credit="CP", year=2023, source_id="execution-2023")
    assert "voted" not in set(parsed.rows["stage"])
    assert stage_amounts(parsed.rows, "T2", "opened") == [Decimal(1282000727)]
    assert initial_credits(table, "execution-2023") == {"T2": Decimal(1282000727), "other": 0}


@pytest.mark.parametrize(
    ("header", "row", "message"),
    [
        (BACEA_AE + ";New_column", f"{AIRPORTS};{T2};" + ";".join(["0"] * 14), "not in the stage"),
        (
            BACEA_AE.replace("AE_Initiales;", ""),
            f"{AIRPORTS};{T2};" + ";".join(["0"] * 13),
            "voted",
        ),
        (BACEA_AE, f"123- Police;{T2};" + ";".join(["0"] * 14), "not of the part BA"),
        (BACEA_AE, f"{AIRPORTS};Titre 10 - Autres;" + ";".join(["0"] * 14), "Unknown title"),
        (
            BACEA_AE.replace("Programme;", ""),
            f"{T2};" + ";".join(["0"] * 14),
            "no column Programme",
        ),
        (
            BACEA_AE.replace("Libelle;", ""),
            f"{AIRPORTS};" + ";".join(["0"] * 14),
            "no column Libelle",
        ),
    ],
)
def test_a_file_that_the_table_does_not_describe_fails(header: str, row: str, message: str) -> None:
    with pytest.raises(BudgetRowError, match=message):
        parse_ba(csv(header, row), credit="AE", year=2024, source_id=SOURCE)


def test_opened_check_lists_a_row_above_the_tolerance() -> None:
    wrong = BACEA_ROWS[0].replace(";1324174565;", ";1324174575;")
    check = check_opened(csv(BACEA_AE, wrong, BACEA_ROWS[1]), SOURCE)
    assert check.compared == 2
    assert [(item.where[:7], item.difference) for item in check.different] == [
        ("line 2,", Decimal(10))
    ]


def test_opened_check_names_the_line_of_a_row_when_the_lines_are_not_contiguous() -> None:
    wrong = BACEA_ROWS[0].replace(";1324174565;", ";1324174575;")
    table = csv(BACEA_AE, BACEA_ROWS[1], wrong).set_axis([2, 5])
    check = check_opened(table, SOURCE)
    assert [(item.where[:7], item.difference) for item in check.different] == [
        ("line 5,", Decimal(10))
    ]


@pytest.mark.parametrize(
    ("name", "credit"),
    [
        ("BACEA-Dev_AEN-2024.csv", "AE"),
        ("BACEA-Dev_CPN-2025.csv", "CP"),
        ("BAPOIA-Synt_CP-2023.csv", "CP"),
    ],
)
def test_credit_of_file_comes_from_its_name(name: str, credit: str) -> None:
    assert credit_of_file(Path(name)) == credit


def test_credit_of_file_rejects_another_file() -> None:
    with pytest.raises(BudgetRowError, match="not an annex budget file"):
        credit_of_file(Path("BACEA-Bilan-2024.csv"))


#: Initial credits (a check in 2023), opened and executed of each year and credit type of the
#: full files, BACEA plus BAPOIA (parent issue #133).
TOTALS = {
    (2023, "AE"): ("2256427854", "2385869688.65", "2260055553.93"),
    (2023, "CP"): ("2274412855", "2326373589.77", "2247903777.18"),
    (2024, "AE"): ("2610364571", "2678685326.35", "2459879826.78"),
    (2024, "CP"): ("2414614412", "2403594343.93", "2359709493.07"),
    (2025, "AE"): ("2502659050", "2659407141.85", "2509010652.89"),
    (2025, "CP"): ("2479204448", "2474227058.17", "2441753520.56"),
}
#: Initial credits of 2023 by title group, equal to voted 2023 of the voted 2023 records.
INITIAL_2023 = {"AE": ("1347316202", "909111652"), "CP": ("1347316202", "927096653")}
SKIPPED = {"BACEA-Dev_AEN": 1, "BACEA-Dev_CPN": 4, "BAPOIA-Synt_AE": 2, "BAPOIA-Synt_CP": 3}
SOURCES = {2023: "execution-2023", 2024: "plrg-2024-execution", 2025: "execution-2025"}


@pytest.mark.parametrize("year", [2023, 2024, 2025])
def test_full_files_give_the_totals_and_the_checks_of_the_issue(year: int) -> None:
    source_id = SOURCES[year]
    require_pinned(*(f"{source_id}/{name}-{year}.csv" for name in CREDIT_OF_FILE))
    source = load_manifest()[source_id]
    totals = {
        (credit, stage): Decimal(0)
        for credit in ("AE", "CP")
        for stage in ("voted", "opened", "executed")
    }
    initial = {credit: {"T2": Decimal(0), "other": Decimal(0)} for credit in ("AE", "CP")}
    for name, credit in CREDIT_OF_FILE.items():
        table, found = read_file(RAW / source_id / f"{name}-{year}.csv", source)
        assert found == credit
        parsed = parse_ba(table, credit=credit, year=year, source_id=source_id)
        for stage in ("voted", "opened", "executed"):
            totals[credit, stage] += sum(
                parsed.rows.loc[parsed.rows["stage"] == stage, "amount_eur"], Decimal(0)
            )
        for group, amount in initial_credits(table, source_id).items():
            initial[credit][group] += amount
        check = check_opened(table, source_id)
        assert check.compared == (12 if name.startswith("BACEA") else 10)
        assert check.different == []
        assert check.largest == 0
        assert len(parsed.skipped) == SKIPPED[name]
        validate_table(parsed.rows, "state_budget_lines")
        validate_table(parsed.labels, "label_frame", schema=LABEL_FRAME, key=LABEL_FRAME_KEY)
    for credit in ("AE", "CP"):
        voted, opened, executed = TOTALS[year, credit]
        assert sum(initial[credit].values()) == Decimal(voted)
        assert totals[credit, "voted"] == (Decimal(voted) if year >= 2024 else 0)
        assert totals[credit, "opened"] == Decimal(opened)
        assert totals[credit, "executed"] == Decimal(executed)
        if year == 2023:
            assert tuple(initial[credit].values()) == tuple(map(Decimal, INITIAL_2023[credit]))


@pytest.mark.parametrize("shift", ["blank-line", "quoted-break"])
def test_a_bad_amount_and_a_wrong_programme_name_the_line_after_a_blank_line_or_a_quoted_break(
    tmp_path: Path, shift: str
) -> None:
    path = tmp_path / "BACEA-Dev_AEN-2024.csv"
    source = load_manifest()["plrg-2024-execution"]
    original = tmp_path / "original.csv"
    original.write_text("\n".join([BACEA_AE, *BACEA_ROWS]), encoding="utf-8")
    line = copy_with_bad_cell(
        original,
        path,
        amount_column="Total_des_autorisations",
        label_column="Libelle",
        shift=shift,
        only=("Libelle", "Titre"),
    )
    table, credit = read_file(path, source)
    with pytest.raises(AmountError, match=rf"{SOURCE}: line {line}, column .Total_des_aut"):
        parse_ba(table, credit=credit, year=2024, source_id=SOURCE)
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace("613-", "523-"), encoding="utf-8")
    table, _ = read_file(path, source)
    with pytest.raises(
        BudgetRowError,
        match=rf"{SOURCE}: programmes .* are not of the part BA \(line 2, {line}\)",
    ):
        parse_ba(table, credit=credit, year=2024, source_id=SOURCE)
