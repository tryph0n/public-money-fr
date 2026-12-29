"""The page « Dépenses », built from the small marts of the support module."""

import dataclasses
import re
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from tests.site_support import read
from tests.voted_executed_support import chart_spec, depenses_site, frames
from web import voted_executed as ve
from web.model import NOT_COMPUTABLE
from web.pages.depenses import (
    choice_readings,
    gap_blocks,
    general_totals,
    key_figures,
    notes_rows,
    path_blocks,
    path_frame,
    table_rows,
    total_note,
)

SPACES = re.compile(r"[\u00a0\u202f\s]+")


@pytest.fixture(scope="module")
def page_site(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Path]:
    yield from depenses_site(tmp_path_factory.mktemp("depenses"))


def prose_of(site: Path) -> str:
    return SPACES.sub(" ", " ".join(read(site, "depenses.html").prose))


@pytest.mark.parametrize(
    "sentence",
    [
        pytest.param(
            "En 2025, au budget général, l’État a dépensé 168,0 M€ pour un budget voté de "
            "170,0 M€ : 2,0 M€ de moins que le vote, soit 1,2 %.",
            id="answer-for-the-last-complete-year",
        ),
        pytest.param(
            "va de −1,2 % en 2025 (le plus bas) à +8,7 % en 2024 (le plus haut) ; il est de "
            "−1,2 % en 2025.",
            id="lowest-highest-and-last-gap",
        ),
        pytest.param(
            "l’écart le plus grand est celui de 2024 : 18,0 M€ de plus que le vote. 5,0 M€ "
            "viennent de 1 programme qui n’a aucune ligne de budget voté cette année-là.",
            id="largest-gap-and-its-share-without-vote",
        ),
        pytest.param(
            "C’est : Nouvelle action (153, 5,0 M€).",
            id="programme-with-spending-and-no-vote",
        ),
        pytest.param(
            "C’est : Réserve (152, 10,0 M€).",
            id="programme-with-vote-and-no-spending",
        ),
        pytest.param(
            "un budget voté nul et un budget dépensé au-dessus de zéro. C’est : Crédit sans vote "
            "(154, 7,0 M€).",
            id="programme-with-zero-vote",
        ),
        pytest.param(
            "Total du budget général (2024), remboursements et dégrèvements d’impôts compris",
            id="total-that-holds-refunds-says-so",
        ),
        pytest.param(
            "Ce total contient les remboursements et dégrèvements d’impôts "
            "(programmes 200 et 201).",
            id="refunds-note-under-the-total",
        ),
        pytest.param(
            ve.NO_VALUE_REASONS["no_executed_part"],
            id="part-without-spending",
        ),
        pytest.param(
            "Dans ce programme, les dépenses de personnel (20,0 M€) ont un budget voté et pas de "
            "ligne de budget dépensé",
            id="title-groups-that-differ",
        ),
        pytest.param(
            "Le chemin ne boucle pas pour : le programme 160 (Chemin cassé) en 2023 : il manque "
            "10,0 M€ ; le programme 162 (Étapes en trop) en 2023 : les étapes dépassent les "
            "crédits ouverts de 10,0 M€. Le chemin de chaque programme est dans le fichier "
            "« Du budget voté aux crédits ouverts, par programme » (CSV)",
            id="path-names-only-the-programmes-that-break-it",
        ),
        pytest.param(
            "Soutien de l’enseignement (150, 2010) 100,0 110,0 non calculable non calculable",
            id="2010-has-no-gap",
        ),
        pytest.param(
            "Soutien de l’enseignement (150, 2010) 100,0 110,0 "
            + ve.NO_VALUE_REASONS["voted_2010"],
            id="2010-programme-says-why",
        ),
        pytest.param(
            f"Total Enseignement scolaire (2010) 100,0 110,0 {ve.NO_VALUE_REASONS['voted_2010']}",
            id="2010-mission-total-says-why",
        ),
        pytest.param(
            "Total du budget général (2025) 170,0 168,0 −2,0 −1,2 "
            "Total Enseignement scolaire (2025) 170,0 168,0 −2,0 −1,2 "
            "Soutien de l’enseignement (150, 2025) 120,0 118,0 −2,0 −1,7",
            id="part-total-then-mission-total-then-programmes-with-percent-of-the-voted-amount",
        ),
        pytest.param(
            "Total Défense (2024) 18,0 21,0 3,0 16,7",
            id="percent-of-a-mission-total-is-on-the-voted-amount",
        ),
        pytest.param(
            "Étude extraite (155, 2024), budget voté extrait d’un PDF 8,0 9,0 1,0 12,5",
            id="amount-from-a-pdf-says-so",
        ),
        pytest.param(
            "est celui des comptes de l’État, net des rétablissements de crédits (par exemple une "
            "somme payée à tort et rendue à l’État).",
            id="net-of-restored-credits-explained",
        ),
    ],
)
def test_the_page_says_each_figure_and_limit_next_to_what_it_qualifies(
    page_site: Path, sentence: str
) -> None:
    assert sentence in prose_of(page_site)


def test_the_chart_draws_the_voted_amount_in_the_voted_layer_and_the_executed_one_in_the_other(
    page_site: Path,
) -> None:
    spec = chart_spec(page_site)
    records = {(r["y"], r["prog"]): (r["v"], r["e"]) for r in next(iter(spec["datasets"].values()))}
    voted, executed, marker = spec["layer"]

    assert records[(2024, "150")] == (0.1, 0.11)
    assert records[(2025, "151")] == (0.05, 0.05)
    assert (voted["mark"]["style"], voted["encoding"]["y"]["field"]) == ("fill.spending.voted", "v")
    assert (executed["mark"]["style"], executed["encoding"]["y"]["field"]) == (
        "fill.spending.outturn",
        "e",
    )
    assert marker["mark"]["type"] == "point"


def test_the_key_figures_are_the_voted_amount_the_executed_amount_and_the_percent_of_the_gap() -> (
    None
):
    rows = ve.prepare(frames()[0])
    last = next(t for t in ve.totals(rows) if (t.year, t.part) == (2025, "BG"))

    voted, executed, percent = key_figures(last)

    assert (float(voted.value), float(executed.value)) == (
        pytest.approx(0.17),
        pytest.approx(0.168),
    )
    assert percent.value == pytest.approx(-1.1765, abs=1e-4)


def test_the_path_gives_no_value_where_a_budget_has_no_step_and_the_file_gives_each_step() -> None:
    opened = ve.path_rows(ve.prepare(frames()[0]))

    table = next(b for b in path_blocks(opened) if hasattr(b, "rows"))
    annex = next(r for r in table.rows if r.name == "Total des budgets annexes (2023)")
    file = path_frame(opened)
    programme_200 = file[(file["annee"] == 2023) & (file["programme"] == "200")].iloc[0]

    assert annex.values[1] is None and annex.values[2] is None and annex.values[4] is None
    assert annex.values[0] == pytest.approx(3.0)
    assert programme_200["rectifications_en_cours_d_annee_eur"] == 3_500_000
    assert programme_200["credits_ouverts_eur"] == pytest.approx(43_500_000.5)


def test_a_programme_of_two_missions_has_a_sentence_for_each_and_another_has_one() -> None:
    rows = ve.prepare(frames()[0])
    rows.loc[(rows["programme_code"] == "150") & (rows["year"] == 2010), "mission_family"] = (
        "Defence"
    )

    readings = choice_readings(rows, general_totals(ve.totals(rows)))

    found = {(r.keys.get("mission"), r.keys["programme"]): r.sentence for r in readings}
    said = "Programme 150 « Soutien de l'enseignement »"
    assert {key: text for key, text in found.items() if key[1] == "150"} == {
        ("tous", "150"): f"{said}, budget dépensé : de 110,0 M€ en 2010 à 118,0 M€ en 2025 "
        "(valeur la plus haute).",
        ("Défense", "150"): f"{said}, mission « Défense », budget dépensé : une seule valeur, "
        "110,0 M€ en 2010. Pas de valeur ensuite.",
        ("Enseignement scolaire", "150"): f"{said}, mission « Enseignement scolaire », budget "
        "dépensé : de 110,0 M€ en 2024 à 118,0 M€ en 2025.",
    }
    assert found["Contrôle et exploitation aériens", "tous"] == (
        "Mission « Contrôle et exploitation aériens », budget dépensé : pas de valeur."
    )
    assert [key for key in found if key[1] == "154"] == [(None, "154")]


def test_the_figure_of_a_negative_spending_says_that_the_source_gives_it() -> None:
    rows = ve.prepare(frames()[0])
    rows.loc[(rows["programme_code"] == "151") & (rows["year"] == 2025), "executed"] = Decimal(-5e6)

    readings = choice_readings(rows, general_totals(ve.totals(rows)))

    (said,) = [r for r in readings if r.keys["programme"] == "151"]
    assert (said.figure, said.beside) == (
        "−5,0 M€",
        "en 2025, programme 151 « Vie de l'élève », budget dépensé, "
        "un montant négatif dans la source officielle",
    )


def test_the_gap_chart_has_a_bar_for_each_year_with_a_gap_and_the_table_gives_the_totals() -> None:
    totals = ve.totals(ve.prepare(frames()[0]))

    sentence, figure = gap_blocks(general_totals(totals))

    bars = next(v for k, v in figure.spec["datasets"].items() if v and "gap" in v[0])
    assert bars == [
        {"y": 2010, "gap": None},
        {"y": 2023, "gap": 0.0},
        {"y": 2024, "gap": pytest.approx(0.018)},
        {"y": 2025, "gap": pytest.approx(-0.002)},
    ]
    assert figure.table is not None
    assert [(row.name, row.values) for row in figure.table.rows] == [
        ("2010", (0.1, 0.11, NOT_COMPUTABLE, NOT_COMPUTABLE)),
        ("2023", (0.24, 0.24, 0.0, 0.0)),
        (
            "2024",
            (
                pytest.approx(0.208),
                pytest.approx(0.226),
                pytest.approx(0.018),
                pytest.approx(8.6538, abs=1e-4),
            ),
        ),
        ("2025", (0.17, 0.168, pytest.approx(-0.002), pytest.approx(-1.1765, abs=1e-4))),
    ]
    assert ve.VOTED_2010_TOTALS["general"] in "".join(sentence.parts)


def test_the_figure_of_the_gap_says_that_a_negative_gap_is_a_smaller_spent_amount() -> None:
    general = general_totals(ve.totals(ve.prepare(frames()[0])))
    last = dataclasses.replace(general[-1], gap=Decimal(-2_000_000_000))

    _, figure = gap_blocks([*general[:-1], last])

    assert figure.readings[0].beside == "en 2025, un budget dépensé plus petit que le budget voté"


def test_the_long_tables_start_with_the_newest_year_and_keep_the_order_inside_a_year() -> None:
    programmes, by_title = (ve.prepare(frame) for frame in frames())

    years = {
        "table": [row.keys["annee"] for row in table_rows(programmes)],
        "notes": [row.keys["annee"] for row in notes_rows(programmes, by_title)],
    }

    for opened in years.values():
        assert opened == sorted(opened, reverse=True)
        assert len(set(opened)) > 1
    first = table_rows(programmes)[0]
    assert (first.keys["annee"], first.keys["mission"]) == (max(years["table"]), "tous")


def lines_of(rows: list[dict[str, Any]]) -> pd.DataFrame:
    return ve.prepare(
        pd.DataFrame(
            [
                {
                    "mission_family": "Defence",
                    "programme_label": "Programme",
                    "voted_basis": "budget",
                    "executed_basis": "budget",
                    "gap_eur": None,
                    "gap_pct": None,
                    "no_gap_reason": None,
                    "voted": None,
                    "executed": None,
                    **row,
                }
                for row in rows
            ]
        )
    )


def test_a_note_names_a_negative_spending_and_a_voted_file_above_the_law() -> None:
    rows = lines_of(
        [
            {
                "year": 2014,
                "budget_part": "BA",
                "programme_code": "613",
                "voted": Decimal(100),
                "executed": Decimal(-5),
            },
            {
                "year": 2015,
                "budget_part": "BA",
                "programme_code": "613",
                "voted": Decimal(100),
                "executed": Decimal(5),
            },
        ]
    )
    empty = pd.DataFrame(
        columns=["year", "budget_part", "programme_code", "title_group", "voted", "executed"]
    )

    notes = {r.name: r.values[2] for r in notes_rows(rows, empty)}

    assert notes["Programme (613, 2014)"] == (
        "Le fichier officiel donne ici 165,5 M€ de plus que la loi de finances. "
        "Le budget dépensé est négatif dans la source officielle."
    )
    assert "Programme (613, 2015)" not in notes
    assert notes["Total Défense (2014)"] == (
        "Le fichier officiel donne ici 165,5 M€ de plus que la loi de finances."
    )


def test_the_refunds_note_is_under_the_total_of_a_part_and_not_under_their_own_mission() -> None:
    general = ve.summarise(
        lines_of([{"year": 2024, "budget_part": "BG", "programme_code": "200", "voted": 1}]),
        2024,
        "BG",
    )
    mission = ve.summarise(
        lines_of([{"year": 2024, "budget_part": "BG", "programme_code": "200", "voted": 1}]),
        2024,
        "Tax refunds and relief",
    )

    assert "remboursements et dégrèvements" in total_note(general)
    assert total_note(mission) == ""
