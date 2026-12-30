"""Tests of the section « D’où vient l’argent et où il va » of « Recettes et solde budgétaire »."""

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
from web.build import read_marts
from web.flow_chart import drawn_true_from
from web.flow_layout import Flow
from web.model import Chart, Content, Fold, Paragraph
from web.pages import budget_flows as section
from web.pages import recettes_et_solde as page
from web.typography import french

NOT_BALANCED = (
    "Pas de graphique pour 2026 : les deux côtés devraient être égaux, et les sorties dépassent "
    "les entrées de 7,5 millions d’euros."
)
LEVIES = (
    "Prélèvement sur les recettes au profit des collectivités territoriales",
    "Prélèvement sur les recettes au profit de l’Union européenne",
)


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
    """Return the text of the fold of the words, whose id is an address of the site."""
    (fold,) = [
        b
        for b in flows_of(content)
        if isinstance(b, Fold) and b.id == "les-mots-du-graphique-des-entrees-et-des-sorties"
    ]
    paragraphs = [b for b in fold.blocks if isinstance(b, Paragraph)]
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
    assert section.FLOW_NAMES["Tax refunds and relief"] == french(bf.LOCAL_REFUNDS_LABEL)


@pytest.mark.parametrize(
    ("kind", "label"),
    [(bf.KIND_LEVY, "PSR au profit d'un autre"), ("unknown_kind", "Quelque part")],
    ids=["a levy with an unknown label", "a flow of an unknown kind"],
)
def test_a_flow_that_the_page_cannot_name_stops_the_build_and_gives_the_year(
    kind: str, label: str
) -> None:
    rows = pd.DataFrame(
        {
            "year": [2031, 2031],
            "to_label": [section.BUDGET, label],
            "flow_kind": ["tax_revenue", kind],
            "amount_eur": [Decimal(100), Decimal(100)],
        }
    )

    with pytest.raises(ValueError, match="budget_flows, 2031: a flow has no name in the page"):
        section.lines_of_year(rows, [])


def test_a_year_of_the_chart_has_one_band_for_each_flow_and_one_for_the_small_missions_together(
    marts: Path,
) -> None:
    spec = chart_of(page.PAGE.content(read_marts(page.PAGE))).spec

    rows = spec["datasets"][spec["data"]["name"]]
    of_year = [r for r in rows if r["year"] == 2025 and "tone" in r]
    assert [
        (r["part"], r["tone"], one_line(r["wide_name"]), one_line(r["amount"])) for r in of_year
    ] == [
        ("in", "revenue", "Impôts et taxes", "52,0 Md€"),
        ("in", "revenue", "Recettes non fiscales", "6,4 Md€"),
        ("in", "revenue", "Fonds de concours et attributions de produits", "2,1 Md€"),
        ("in", "balance", "Excédent des budgets annexes", "0,5 Md€"),
        ("in", "balance", "Déficit budgétaire de l’État", "31,0 Md€"),
        ("out", "spending", "Défense", "30,0 Md€"),
        ("out", "spending", "Enseignement scolaire", "8,5 Md€"),
        ("out", "spending", "Autres missions", "10,2 Md€"),
        ("out", "revenue", LEVIES[0], "25,0 Md€"),
        ("out", "revenue", LEVIES[1], "16,0 Md€"),
        ("out", "balance", "Déficit des comptes spéciaux", "2,3 Md€"),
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
    assert [(r.sentence, r.figure) for r in drawn.readings if r.keys["flow_year"] == 2026] == [
        (NOT_BALANCED, "")
    ]
    rows = drawn.spec["datasets"][drawn.spec["data"]["name"]]
    of_year = [r for r in rows if r["year"] == 2026]
    assert {r["part"] for r in of_year} == {"none"}
    assert {one_line(r["lists_name"]) for r in of_year} == {NOT_BALANCED}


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


def test_an_amount_is_drawn_larger_under_3_px_at_the_scale_of_the_trunk_and_of_the_lists() -> None:
    # A total of 880 fills 440 px, and an amount of 588 has a bar of 196 px on a page of 320 px.
    years = {
        2024: [Flow("a", "", 100, True, "revenue"), Flow("b", "", 100, False, "spending")],
        2025: [
            Flow("a", "", 588, True, "revenue"),
            Flow("c", "", 292, True, "revenue"),
            Flow("b", "", 440, False, "spending"),
            Flow("d", "", 440, False, "spending"),
        ],
    }

    assert drawn_true_from(years) == pytest.approx((6, 9))


def test_the_note_says_under_which_amounts_a_band_is_larger_than_its_amount() -> None:
    assert "un montant de moins de 4 Md€ environ (5 Md€ sur un petit écran)" in (
        section.how_to_read(3.6, 5.4)
    )


def test_the_definitions_say_why_the_annex_budgets_have_no_band_before_2017(
    marts: Path, tmp_path: Path
) -> None:
    html = (build(tmp_path / "site", page.PAGE) / "recettes-et-solde.html").read_text("utf-8")

    assert "Avant 2017, la source donne 0 pour le solde des budgets annexes." in html


DRAWN = """
() => {
  const box = (node) => {
    const { left, right, top, bottom } = node.getBoundingClientRect();
    return { left, right, top, bottom };
  };
  const svg = document.querySelector('.chart-view svg');
  return {
    whole: box(svg),
    bands: [...svg.querySelectorAll('.mark-area path')].map(box),
    bars: [...svg.querySelectorAll('.mark-rect path')].map(box),
    texts: [...svg.querySelectorAll('.mark-text text')].map((text) => [
      [...text.children].map((line) => line.textContent).join('\\n') || text.textContent,
      box(text),
    ]),
  };
}
"""
"""The boxes of the drawing, of its bands, of its bars with the trunk, and of its texts."""

type Box = dict[str, float]


def sides_of(drawn: dict[str, Any], kind: str, trunk: Box) -> list[list[Any]]:
    """Return the boxes of a kind on the left of the trunk, then on its right, from the top."""
    of = (lambda found: found[1]) if kind == "texts" else (lambda found: found)
    return [
        sorted((f for f in drawn[kind] if on_side(of(f))), key=lambda f: of(f)["top"])
        for on_side in (
            lambda box: box["right"] <= trunk["left"] + 1,
            lambda box: box["left"] >= trunk["right"] - 1,
        )
    ]


def drawn_amounts(browsed: Page) -> list[dict[str, float]]:
    """Return the height of the end of each band by its name, for the inflows then the outflows.

    Each band goes from the trunk to its end: this checks it for the band of each end.
    """
    drawn = browsed.evaluate(DRAWN)
    trunk = max(drawn["bars"], key=lambda box: box["bottom"] - box["top"])
    found = []
    for texts, ends, bands, at_trunk, at_end in zip(
        sides_of(drawn, "texts", trunk),
        sides_of(drawn, "bars", trunk),
        sides_of(drawn, "bands", trunk),
        ("right", "left"),
        ("left", "right"),
        strict=True,
    ):
        for end, band in zip(ends, bands, strict=True):
            edges = trunk[at_end], end[at_trunk]
            assert (band[at_trunk], band[at_end]) == pytest.approx(edges, abs=1)
        names = [one_line(text) for text, _ in texts if not text.endswith("€")]
        heights = [end["bottom"] - end["top"] for end in ends]
        found.append(dict(zip(names, heights, strict=True)))
    return found


def test_choosing_another_year_draws_its_flows_and_choosing_the_first_again_draws_the_first_drawing(
    browser: Browser, marts: Path, tmp_path: Path
) -> None:
    site = build(tmp_path / "site", page.PAGE)
    # The trunk of 2025, the largest total, is 440 px high for 92 billion.
    px = 440 / 92

    with browsing(browser, site) as seen:
        browsed = seen.open("recettes-et-solde.html")
        wait_for_charts(browsed)
        first = drawing(browsed)
        assert drawn_amounts(browsed)[0]["Impôts et taxes"] == pytest.approx(52 * px, abs=0.2)

        browsed.select_option("#filtre-flow_year", "2024")
        wait_for_drawing(browsed, first, same=False)
        inflows, outflows = drawn_amounts(browsed)
        assert inflows == pytest.approx(
            {
                "Impôts et taxes": 7.5 * px,
                "Recettes non fiscales": 5.2 * px,
                "Fonds de concours et attributions de produits": 1.3 * px,
                "Excédent des comptes spéciaux": 3,  # 0.04 billion: the least height
                "Déficit budgétaire de l’État": 46 * px,
            },
            abs=0.2,
        )
        assert outflows == pytest.approx(
            {
                "Défense": 9 * px,
                "Enseignement scolaire": 12 * px,
                "Autres missions": 7 * px,
                LEVIES[0]: 20 * px,
                LEVIES[1]: 11 * px,
                "Déficit des budgets annexes": 1.04 * px,
            },
            abs=0.2,
        )

        second = drawing(browsed)
        browsed.select_option("#filtre-flow_year", "2026")
        wait_for_drawing(browsed, second, same=False)
        drawn = browsed.evaluate(DRAWN)
        assert [one_line(text) for text, _ in drawn["texts"]] == [NOT_BALANCED]
        assert (drawn["bands"], drawn["bars"]) == ([], [])

        browsed.select_option("#filtre-flow_year", "2025")
        wait_for_drawing(browsed, first)
        assert drawing(browsed) == first
        assert seen.problems == []


LIST_TITLES = ("Entrées en 2025 : 92,0 Md€", "Sorties en 2025 : 92,0 Md€")
ON_TRUNK = ("Budget général en 2025 92,0 Md€",)


@pytest.mark.parametrize(
    ("width", "bands", "totals"),
    [(320, 0, LIST_TITLES), (700, 0, LIST_TITLES), (720, 11, ON_TRUNK), (1280, 11, ON_TRUNK)],
    ids=[
        "the narrowest page",
        "a page just too narrow for a trunk",
        "the first page with one",
        "wide",
    ],
)
def test_each_name_and_amount_is_whole_and_over_no_other_text_and_no_bar(
    browser: Browser, marts: Path, tmp_path: Path, width: int, bands: int, totals: tuple[str, ...]
) -> None:
    site = build(tmp_path / "site", page.PAGE)

    with browsing(browser, site, viewport={"width": width, "height": 800}) as seen:
        browsed = seen.open("recettes-et-solde.html")
        wait_for_charts(browsed)
        drawn = browsed.evaluate(DRAWN)

    whole = drawn["whole"]
    assert len(drawn["bands"]) == bands
    assert [one_line(t) for t, _ in drawn["texts"] if one_line(t) in totals] == list(totals)
    boxes = [box for text, box in drawn["texts"] if one_line(text) not in ON_TRUNK]
    # The 11 names and the 11 amounts, with the titles of the two lists.
    assert len(boxes) == 22 + (0 if bands else 2)
    lines = [line for text, _ in drawn["texts"] for line in text.split("\n")]
    assert [line for line in lines if line.startswith((":", "Md€"))] == []
    for box in boxes:
        assert whole["left"] <= box["left"] and box["right"] <= whole["right"]
        assert whole["top"] <= box["top"] and box["bottom"] <= whole["bottom"]
    over = [
        (one, other)
        for one, other in combinations([*boxes, *drawn["bars"]], 2)
        if one in boxes
        and one["left"] < other["right"]
        and other["left"] < one["right"]
        # The box of a text is 1 px higher than its line.
        and one["top"] + 1.5 < other["bottom"]
        and other["top"] + 1.5 < one["bottom"]
    ]
    assert over == []


@pytest.mark.parametrize("scheme", ["light", "dark"], ids=["the drawing stays", "a new drawing"])
def test_the_page_of_a_phone_is_printed_with_the_trunk_and_has_its_two_lists_again_after(
    browser: Browser, marts: Path, tmp_path: Path, scheme: str
) -> None:
    site = build(tmp_path / "site", page.PAGE)
    at_the_print = f"""matchMedia('print').addEventListener('change', ({{ matches }}) => {{
      if (matches) window.printed = ({DRAWN})().bands.length;
    }})"""

    with browsing(
        browser, site, color_scheme=scheme, viewport={"width": 390, "height": 800}
    ) as seen:
        seen.context.add_init_script(at_the_print)
        browsed = seen.open("recettes-et-solde.html")
        wait_for_charts(browsed)
        before = drawing(browsed)

        browsed.pdf(format="A4")

        assert browsed.evaluate("printed") == 11
        wait_for_drawing(browsed, before)
        assert seen.problems == []
