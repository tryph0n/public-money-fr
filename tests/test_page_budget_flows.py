"""Tests of the section « D’où vient l’argent et où il va » of the page « Recettes et solde »."""

import re
from decimal import Decimal
from itertools import combinations
from pathlib import Path
from typing import Any

import pandas as pd
import pytest
from playwright.sync_api import Browser, Page

from core.publish.reader import MARTS_DIR_ENV
from projects.public_finance import budget_flows as bf
from projects.public_finance.totals_check import PSR_LINES
from tests import revenue_marts_support
from tests.browser_support import browsing, drawing, wait_for_charts, wait_for_drawing
from tests.budget_flows_marts_support import publish
from tests.download_support import build
from tests.site_support import read
from tests.sources_support import OPEN
from tests.test_import_boundaries import ROOT
from web.build import read_marts
from web.flow_chart import WIDE
from web.model import Chart, Content, Paragraph
from web.pages import budget_flows as section
from web.pages import recettes_et_solde as page
from web.state_budget import MISSION_NAMES
from web.typography import french

NOT_BALANCED = (
    "Pas de graphique pour 2026 : les deux côtés devraient être égaux, et les sorties dépassent "
    "les entrées de 7,5 millions d’euros."
)
LEVIES = (
    "Prélèvement sur les recettes au profit des collectivités territoriales",
    "Prélèvement sur les recettes au profit de l’Union européenne",
)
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


@pytest.fixture
def marts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The folder that the page reads, with the mart of the flows and no other."""
    folder = tmp_path / "marts"
    publish(folder)
    monkeypatch.setenv(MARTS_DIR_ENV, str(folder))
    return folder


def flows_of(content: Content) -> tuple[Any, ...]:
    (found,) = [s for s in content.sections if s.heading == "D’où vient l’argent et où il va"]
    return found.blocks


def chart_of(content: Content) -> Chart:
    (found,) = [b for b in flows_of(content) if isinstance(b, Chart)]
    return found


def words(content: Content) -> str:
    paragraphs = [b for b in flows_of(content) if isinstance(b, Paragraph)]
    return " ".join(p for b in paragraphs for p in b.parts if isinstance(p, str))


def one_line(text: str) -> str:
    """Return a drawn text with ordinary spaces and no line break."""
    return " ".join(text.split())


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


def test_a_year_of_the_chart_has_one_band_for_each_flow_and_one_for_the_small_missions_together(
    marts: Path,
) -> None:
    spec = chart_of(page.PAGE.content(read_marts(page.PAGE))).spec

    rows = spec["datasets"][spec["data"]["name"]]
    of_year = [r for r in rows if r["form"] == "narrow" and r["year"] == 2025]
    by_place = sorted(of_year, key=lambda r: r["text_y"])
    assert [(r["part"], r.get("tone"), one_line(r["text"])) for r in by_place] == [
        ("in", "revenue", "Impôts et taxes : 52,0 Md€"),
        ("in", "revenue", "Recettes non fiscales : 6,4 Md€"),
        ("in", "revenue", "Fonds de concours et attributions de produits : 2,1 Md€"),
        ("in", "balance", "Excédent des budgets annexes : 0,5 Md€"),
        ("in", "balance", "Déficit budgétaire de l’État : 31,0 Md€"),
        ("node", None, "Budget général en 2025 : 92,0 Md€"),
        ("out", "spending", "Défense : 30,0 Md€"),
        ("out", "spending", "Enseignement scolaire : 8,5 Md€"),
        ("out", "spending", "Autres missions : 10,2 Md€"),
        ("out", "revenue", f"{LEVIES[0]} : 25,0 Md€"),
        ("out", "revenue", f"{LEVIES[1]} : 16,0 Md€"),
        ("out", "balance", "Déficit des comptes spéciaux : 2,3 Md€"),
    ]


def test_the_table_gives_each_flow_of_a_year_and_each_mission_of_the_band_of_the_others(
    marts: Path,
) -> None:
    table = chart_of(page.PAGE.content(read_marts(page.PAGE))).table

    assert table is not None
    rows = [r for r in table.rows if r.keys == {"flow_year": 2024}]
    assert [(r.name, *r.values, r.total) for r in rows] == [
        ("Impôts et taxes", "entrée", "2024", 7500.0, False),
        ("Recettes non fiscales", "entrée", "2024", 5200.0, False),
        ("Fonds de concours et attributions de produits", "entrée", "2024", 1300.0, False),
        ("Excédent des comptes spéciaux", "entrée", "2024", 40.0, False),
        ("Déficit budgétaire de l’État", "entrée", "2024", 46000.0, False),
        ("Total des entrées", "entrée", "2024", 60040.0, True),
        ("Défense", "sortie", "2024", 9000.0, False),
        ("Enseignement scolaire", "sortie", "2024", 12000.0, False),
        ("Autres missions", "sortie", "2024", 7000.0, False),
        ("dont Justice", "sortie", "2024", 4000.0, False),
        ("dont Culture", "sortie", "2024", 3000.0, False),
        (LEVIES[0], "sortie", "2024", 20000.0, False),
        (LEVIES[1], "sortie", "2024", 11000.0, False),
        ("Déficit des budgets annexes", "sortie", "2024", 1040.0, False),
        ("Total des sorties", "sortie", "2024", 60040.0, True),
    ]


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


def test_a_year_that_does_not_balance_is_a_choice_whose_sentence_is_in_the_page_with_no_band(
    marts: Path, tmp_path: Path
) -> None:
    site = build(tmp_path / "site", page.PAGE)

    html = read(site, "recettes-et-solde.html")
    assert french(NOT_BALANCED) in html.text
    drawn = chart_of(page.PAGE.content(read_marts(page.PAGE)))
    (control,) = drawn.controls
    assert [o.value for o in control.options] == [2024, 2025, 2026]
    assert control.chosen == 2025
    rows = drawn.spec["datasets"][drawn.spec["data"]["name"]]
    of_year = [r for r in rows if r["year"] == 2026]
    assert {r["part"] for r in of_year} == {"none"}
    assert {one_line(r["text"]) for r in of_year} == {NOT_BALANCED}


def by_year(*years: tuple[int, str]) -> pd.DataFrame:
    """Return the net revenue of the source from (year, billions)."""
    rows = [(year, revenue_marts_support.euros(amount)) for year, amount in years]
    return pd.DataFrame(rows, columns=["year", "executed_eur"])


TWO_AMOUNTS = (
    "En 2022, les impôts et taxes et les recettes non fiscales de ce graphique font ensemble "
    "354,2 Md€, contre 347,2 Md€ de recettes nettes dans le . De 2021 à 2022, la source a déjà "
    "retiré des recettes les remboursements d’impôts locaux, soit 7,0 Md€ en 2022 ; ici, nous les "
    "y remettons, parce qu’ils sont aussi dans les sorties."
)


@pytest.mark.parametrize(
    ("in_source", "expected"),
    [
        pytest.param(
            by_year((2021, "310.00"), (2022, "347.20"), (2023, "360.00")),
            TWO_AMOUNTS + " À partir de 2023, les deux montants sont égaux.",
            id="apart until 2022",
        ),
        pytest.param(
            by_year((2021, "310.00"), (2022, "347.20")), TWO_AMOUNTS, id="apart in every year"
        ),
        pytest.param(by_year((2023, "360.00")), "", id="equal"),
    ],
)
def test_the_revenue_of_the_chart_and_the_net_revenue_are_compared_with_the_years_that_differ(
    in_source: pd.DataFrame, expected: str
) -> None:
    taxes = by_year((2021, "295.00"), (2022, "330.30"), (2023, "340.00"))
    others = by_year((2021, "20.00"), (2022, "23.90"), (2023, "20.00"))
    flows = pd.concat(
        [taxes.assign(flow_kind="tax_revenue"), others.assign(flow_kind="non_tax_revenue")],
        ignore_index=True,
    ).rename(columns={"executed_eur": "amount_eur"})
    net_revenue: Any = object()

    blocks = section.two_net_revenues(flows, in_source, net_revenue)

    assert "".join(p for b in blocks for p in b.parts if isinstance(p, str)) == expected


def test_the_page_compares_the_chart_with_the_net_revenue_of_its_first_chart(marts: Path) -> None:
    alone = page.PAGE.content(read_marts(page.PAGE))
    revenue = revenue_marts_support.frames(None)[page.REVENUE.table]
    net = revenue["line_label"] == page.NET_REVENUE
    # The chart holds 7.5 of taxes and 5.2 of other revenue in 2024, and 52.0 and 6.4 in 2025.
    for year, amount in ((2024, "11.20"), (2025, "58.40")):
        revenue.loc[net & (revenue["year"] == year), "executed_eur"] = revenue_marts_support.euros(
            amount
        )
    revenue_marts_support.publish(
        marts,
        {page.REVENUE.table},
        source_id={t: OPEN for t in revenue_marts_support.SOURCES},
        replaced={page.REVENUE.table: revenue},
    )

    both = words(page.PAGE.content(read_marts(page.PAGE)))

    assert "recettes nettes dans le" not in words(alone)
    assert "font ensemble 12,7 Md€, contre 11,2 Md€ de recettes nettes dans le" in both
    assert "soit 1,5 Md€ en 2024" in both
    assert "À partir de 2025, les deux montants sont égaux." in both


BEYOND = (
    "Le total de 2025, 92,0 Md€, dépasse les dépenses nettes du budget général (48,7 Md€), parce "
    "qu’il compte aussi les prélèvements sur les recettes et le déficit des comptes spéciaux."
)


@pytest.mark.parametrize(
    ("in_source", "marked", "said"),
    [("48.70", False, True), ("48.60", False, False), ("48.70", True, False)],
    ids=["the whole gap", "a gap that they leave", "a total that its lines do not give"],
)
def test_the_last_total_is_explained_only_when_the_flows_that_are_no_spending_are_the_whole_gap(
    marts: Path, in_source: str, marked: bool, said: bool
) -> None:
    check = revenue_marts_support.frames(None)[page.CHECK.table]
    of_2025 = check.iloc[[0]].assign(
        year=2025, total_eur=[revenue_marts_support.euros(in_source)], is_marked=marked
    )
    revenue_marts_support.publish(
        marts,
        {page.CHECK.table},
        source_id={t: OPEN for t in revenue_marts_support.SOURCES},
        replaced={page.CHECK.table: of_2025},
    )

    assert (BEYOND in words(page.PAGE.content(read_marts(page.PAGE)))) == said


def test_the_sentence_on_the_last_total_names_a_deficit_and_a_surplus_with_their_article() -> None:
    lines = [
        section.Line(section.INFLOWS["tax_revenue"], Decimal(10_000_000_000), True),
        section.Line(section.Name("Défense", "spending"), Decimal(6_000_000_000), False),
        section.Line(
            section.OUTFLOW_BALANCES["annex_budgets_balance"], Decimal(1_000_000_000), False
        ),
        section.Line(section.OUTFLOW_BALANCES["budget_balance"], Decimal(3_000_000_000), False),
    ]

    assert section.beyond_net_spending(2025, lines, Decimal(6_000_000_000)).endswith(
        "parce qu’il compte aussi le déficit des budgets annexes et l’excédent budgétaire de "
        "l’État. "
    )


def test_the_text_gives_the_amounts_under_which_a_band_is_thicker_than_its_amount(
    marts: Path,
) -> None:
    # The largest total is 92: 2 px are 0.86 in a trunk of 215 px, and 1.64 in one of 112 px.
    note = chart_of(page.PAGE.content(read_marts(page.PAGE))).note

    assert note is not None
    assert "moins de 1 Md€ environ (2 Md€ sur un écran étroit)" in note


def test_the_text_links_to_the_definitions_that_follow_the_drawing_its_note_and_its_table(
    marts: Path, tmp_path: Path
) -> None:
    html = (build(tmp_path / "site", page.PAGE) / "recettes-et-solde.html").read_text("utf-8")

    (target,) = re.findall(r'<a href="#([^"]+)">Les mots du graphique</a>', html)
    places = [
        html.index(part)
        for part in (
            "Ce graphique suit pendant une année",
            "Les mots du graphique</a>",
            '<div class="chart-place">',
            "Seules les bandes de moins de",
            "<table>",
            "Les entrées et les sorties viennent de deux fichiers",
            f'<section id="{target}">',
            "Une mission est un ensemble de dépenses",
        )
    ]
    assert places == sorted(places)


DRAWN = """
() => {
  const box = (node) => {
    const { left, right, top, bottom } = node.getBoundingClientRect();
    return { left, right, top, bottom };
  };
  const svg = document.querySelector('.chart svg');
  return {
    whole: box(svg),
    bands: [...svg.querySelectorAll('.mark-rect path')].map(box),
    names: [...svg.querySelectorAll('.mark-text text')].map((text) => [
      [...text.children].map((line) => line.textContent).join('\\n') || text.textContent,
      box(text),
    ]),
  };
}
"""
"""The boxes of the drawing, of its bands and of its names, each name with its text."""


def middle(box: dict[str, float]) -> float:
    return (box["top"] + box["bottom"]) / 2


def drawn_amounts(browsed: Page) -> dict[str, float]:
    """Return the amount that the thickness of each band draws, in billions, by its drawn name."""
    drawn = browsed.evaluate(DRAWN)
    return {
        one_line(name): min(
            (band["bottom"] - band["top"]) * 92 / WIDE.trunk
            for band in drawn["bands"]
            if abs(middle(band) - middle(box)) < 2
        )
        for name, box in drawn["names"]
        if not name.startswith("Budget")
    }


def test_choosing_another_year_draws_its_flows_and_choosing_the_first_again_draws_the_first_drawing(
    browser: Browser, marts: Path, tmp_path: Path
) -> None:
    site = build(tmp_path / "site", page.PAGE)

    with browsing(browser, site) as seen:
        browsed = seen.open("recettes-et-solde.html")
        wait_for_charts(browsed)
        first = drawing(browsed)
        assert drawn_amounts(browsed)["Impôts et taxes : 52,0 Md€"] == pytest.approx(52, abs=0.05)

        browsed.select_option("#filtre-flow_year", "2024")
        wait_for_drawing(browsed, first, same=False)
        assert drawn_amounts(browsed) == pytest.approx(
            {
                "Impôts et taxes : 7,5 Md€": 7.5,
                "Recettes non fiscales : 5,2 Md€": 5.2,
                "Fonds de concours et attributions de produits : 1,3 Md€": 1.3,
                "Excédent des comptes spéciaux : 0,04 Md€": 0.86,  # the thinnest line, of 2 px
                "Déficit budgétaire de l’État : 46,0 Md€": 46,
                "Défense : 9,0 Md€": 9,
                "Enseignement scolaire : 12,0 Md€": 12,
                "Autres missions : 7,0 Md€": 7,
                f"{LEVIES[0]} : 20,0 Md€": 20,
                f"{LEVIES[1]} : 11,0 Md€": 11,
                "Déficit des budgets annexes : 1,0 Md€": 1.04,
            },
            abs=0.05,
        )

        second = drawing(browsed)
        browsed.select_option("#filtre-flow_year", "2026")
        wait_for_drawing(browsed, second, same=False)
        drawn = browsed.evaluate(DRAWN)
        assert [one_line(name) for name, _ in drawn["names"]] == [NOT_BALANCED]
        assert drawn["bands"] == []

        browsed.select_option("#filtre-flow_year", "2025")
        wait_for_drawing(browsed, first)
        assert drawing(browsed) == first
        assert seen.problems == []


@pytest.mark.parametrize("width", [320, 1280], ids=["narrow form", "wide form"])
def test_each_name_is_whole_in_the_drawing_beside_the_bands_and_over_no_other_name(
    browser: Browser, marts: Path, tmp_path: Path, width: int
) -> None:
    site = build(tmp_path / "site", page.PAGE)

    with browsing(browser, site, viewport={"width": width, "height": 800}) as seen:
        browsed = seen.open("recettes-et-solde.html")
        wait_for_charts(browsed)
        drawn = browsed.evaluate(DRAWN)

    whole = drawn["whole"]
    names = [box for _, box in drawn["names"]]
    assert len(names) == 12
    lines = [line for name, _ in drawn["names"] for line in name.split("\n")]
    assert [line for line in lines if line.startswith((":", "Md€"))] == []
    for name in names:
        assert whole["left"] <= name["left"] and name["right"] <= whole["right"]
        assert whole["top"] <= name["top"] and name["bottom"] <= whole["bottom"]
    over = [
        (one, other)
        for one, other in combinations([*names, *drawn["bands"]], 2)
        if one in names
        and one["left"] < other["right"]
        and other["left"] < one["right"]
        and one["top"] < other["bottom"]
        and other["top"] < one["bottom"]
    ]
    assert over == []
