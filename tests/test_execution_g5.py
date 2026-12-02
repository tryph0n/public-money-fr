from decimal import Decimal
from pathlib import Path

import pandas as pd
import pytest

from core.parse.budget_rows import BudgetRowError
from core.parse.decoding import read_table
from core.sources.manifest import load_manifest
from core.tables.execution_g5 import (
    parse_annex,
    read_annex,
)
from core.tables.schemas import LABEL_FRAME, LABEL_FRAME_KEY
from core.tables.writer import validate_table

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
    return read_table("\n".join([header, *rows]).encode())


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
    with pytest.raises(BudgetRowError, match="Categorie disagrees"):
        parse_annex(wrong, year=2025, **kwargs)


@pytest.mark.parametrize(
    ("cell", "title", "message"),
    [
        ("Police - 701", OTHER, "holds the parts"),
        ("Police - 176", "Titre 3", "unknown Titre"),
        ("Police", OTHER, "0 cells give the code"),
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
        with pytest.raises(BudgetRowError, match="cells give the code"):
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


def test_file_of_another_year_is_refused(tmp_path: Path) -> None:
    source = load_manifest()["plrg-2024-execution"]
    (tmp_path / "Annexe1-Etat_CP-2023.csv").write_text("Mission\n", encoding="utf-8")
    with pytest.raises(BudgetRowError, match="does not end with the year"):
        read_annex(tmp_path / "Annexe1-Etat_CP-2023.csv", source)
