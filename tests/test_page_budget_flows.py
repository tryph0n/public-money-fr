"""Tests of the section « D’où vient l’argent et où il va » of the page « Recettes et solde »."""

from decimal import Decimal
from typing import Any

import pandas as pd
import pytest

from projects.public_finance import budget_flows as bf
from projects.public_finance.totals_check import PSR_LINES
from tests import revenue_marts_support
from tests.test_import_boundaries import ROOT
from web.pages import budget_flows as section
from web.state_budget import MISSION_NAMES
from web.typography import french

#: The families of the special accounts and of the annex budgets, which the mart gives as a balance,
#: and a plan of the budget général that ended before its first year.
WITHOUT_FLOW = {
    "Advances to State services and public bodies",
    "Advances to local authorities",
    "Advances to public broadcasting",
    "Advances to social security bodies",
    "Agricultural and rural development",
    "Air traffic control and operations",
    "Apprenticeship funding",
    "Clean vehicle fund advances",
    "Clean vehicle grants",
    "Contracted national passenger transport",
    "Economic recovery plan 2009",
    "Energy transition",
    "Forest commitments against climate change",
    "Greek debt relief",
    "International monetary agreements",
    "Loans to foreign States",
    "Loans to individuals and private bodies",
    "Official publications and administrative information",
    "Pensions",
    "Radio spectrum",
    "Road traffic and parking control",
    "Rural electrification",
    "State real estate",
    "State shareholdings",
}


def test_the_kinds_the_reasons_and_the_labels_of_the_section_are_those_of_the_builder() -> None:
    kinds = {*section.INFLOWS, *section.OUTFLOW_BALANCES, bf.KIND_FAMILY, bf.KIND_LEVY}

    assert kinds == set(bf.KINDS)
    assert set(section.REASONS) == set(bf.REASONS)
    assert section.BUDGET == bf.BUDGET_NODE
    assert set(section.LEVIES) == set(PSR_LINES)


def test_each_mission_family_with_a_flow_has_a_name_of_the_nomenclature() -> None:
    missions = pd.read_csv(ROOT / "core" / "tables" / "mission_families.csv")
    programmes = pd.read_csv(ROOT / "core" / "tables" / "programme_families.csv")
    names = {(family, name.casefold()) for family, name in MISSION_NAMES.items()}
    labels = {(r.mission_family, french(r.mission_label).casefold()) for r in missions.itertuples()}

    families = {*missions["mission_family"], *programmes["mission_family"]}
    assert families - set(MISSION_NAMES) == WITHOUT_FLOW
    assert {family for family, _ in names - labels} == {"Tax refunds and relief"}


def test_a_mission_that_reaches_10_billion_in_one_year_has_a_band_and_the_largest_is_first() -> (
    None
):
    missions = [
        ("Justice", "10000000000.00"),
        ("Justice", "1000000000.00"),
        ("Culture", "9999999999.99"),
        ("Culture", "9999999999.99"),
        ("Defence", "30000000000.00"),
    ]
    rows = pd.DataFrame(
        [("mission_family", family, Decimal(amount)) for family, amount in missions],
        columns=["flow_kind", "to_label", "amount_eur"],
    )

    assert section.own_bands(rows) == ["Defence", "Justice"]


@pytest.mark.parametrize(
    ("reason", "gap", "expected"),
    [
        (bf.REASON_LINE_MISSING, None, "il manque dans le fichier de la source un des montants"),
        (bf.REASON_NO_SPENDING, None, "nous n’avons pas les dépenses exécutées"),
        (bf.REASON_NEGATIVE, None, "un des montants est négatif"),
        (
            bf.REASON_NOT_BALANCED,
            Decimal("12340000.00"),
            "les entrées dépassent les sorties de 12,3 millions d’euros.",
        ),
        (
            bf.REASON_NOT_BALANCED,
            Decimal("-12340000.00"),
            "les sorties dépassent les entrées de 12,3 millions d’euros.",
        ),
    ],
    ids=["line missing", "spending missing", "negative", "more in", "more out"],
)
def test_each_reason_of_a_year_with_no_flow_has_its_sentence_with_the_year(
    reason: str, gap: Decimal | None, expected: str
) -> None:
    sentence = section.message({"year": 2017, "reason": reason, "gap_eur": gap})

    assert sentence.startswith("Pas de graphique pour 2017 : ")
    assert expected in sentence


def tax_frame(*years: tuple[int, str]) -> pd.DataFrame:
    """Return the tax revenue of the source from (year, billions)."""
    rows = [(year, revenue_marts_support.euros(amount)) for year, amount in years]
    return pd.DataFrame(rows, columns=["year", "executed_eur"])


TWO_AMOUNTS = (
    "Deux montants pour les impôts et taxes de 2022 sur cette page : 330,3 Md€ dans ce graphique, "
    "323,3 Md€ dans les recettes nettes (). De 2021 à 2022, la source a déjà retiré des recettes "
    "les remboursements d’impôts locaux, soit 7,0 Md€ en 2022 ; ici, nous les y remettons, parce "
    "qu’ils sont aussi dans les sorties."
)


@pytest.mark.parametrize(
    ("in_source", "expected"),
    [
        pytest.param(
            tax_frame((2021, "290.00"), (2022, "323.30"), (2023, "340.00")),
            TWO_AMOUNTS + " À partir de 2023, les deux montants sont égaux.",
            id="apart until 2022",
        ),
        pytest.param(
            tax_frame((2021, "290.00"), (2022, "323.30")),
            TWO_AMOUNTS,
            id="apart in every year",
        ),
        pytest.param(tax_frame((2023, "340.00")), "", id="equal"),
    ],
)
def test_the_two_amounts_of_the_taxes_are_explained_with_the_years_in_which_they_differ(
    in_source: pd.DataFrame, expected: str
) -> None:
    flows = tax_frame((2021, "295.00"), (2022, "330.30"), (2023, "340.00"))
    flows = flows.rename(columns={"executed_eur": "amount_eur"}).assign(flow_kind="tax_revenue")
    net_revenue: Any = object()

    blocks = section.two_tax_amounts(flows, in_source, net_revenue)

    assert "".join(p for b in blocks for p in b.parts if isinstance(p, str)) == expected
