"""The page « Dépenses », built from the small marts of the support module."""

import json
import re
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from tests.form_support import drawn_levels
from tests.site_support import read
from tests.voted_executed_support import chart_spec, depenses_site, frames
from web import voted_executed as ve
from web.model import NOT_COMPUTABLE, PageLink
from web.pages.depenses import (
    choice_readings,
    choices,
    gap_blocks,
    gap_readings,
    general_totals,
    notes_rows,
    overview_caveat,
    path_fold,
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
            "En 2025, au budget général, l’État a dépensé 168,0 M€, net des rétablissements de "
            "crédits (par exemple une somme payée à tort et rendue à l’État), pour un budget voté "
            "de 170,0 M€ : 2,0 M€ de moins que le vote, soit 1,2 %.",
            id="answer-for-the-last-complete-year",
        ),
        pytest.param(
            "va de −1,2 % en 2025 (le plus bas) à +8,7 % en 2024 (le plus haut) ; il est de "
            "−1,2 % en 2025.",
            id="lowest-highest-and-last-gap",
        ),
        pytest.param(
            "l’écart le plus grand est celui de 2024 : 18,0 M€ de plus que le vote. 5,0 M€ "
            "viennent de 1 programme qui n’a aucune ligne de budget voté cette année-là. Le total "
            "de cette année, dans le tableau 3 , le nomme.",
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
            "Non calculable (n. c.) : 2010 à 2022.", id="years-with-no-gap-in-the-first-chart"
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
            "Les fichiers donnent ces étapes et les crédits ouverts en 2023 seulement.",
            id="years-of-the-path-come-from-the-data",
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
    voted, executed = (
        drawn_levels(spec, f"fill.spending.{stage}", mission="tous", programme="150")
        for stage in ("voted", "outturn")
    )

    assert (voted[2024], executed[2024]) == (100.0, 110.0)


def test_the_path_gives_no_value_where_a_budget_has_no_step_and_the_file_gives_each_step(
    page_site: Path,
) -> None:
    opened = ve.path_rows(ve.prepare(frames()[0]))

    table = next(b for b in path_fold(opened).blocks if hasattr(b, "rows"))
    annex = next(r for r in table.rows if r.name == "Total des budgets annexes (2023)")
    file = json.loads((page_site / "depenses.chemin.data.json").read_text(encoding="utf-8"))
    rows = [dict(zip(file["columns"], row, strict=True)) for row in file["rows"]]
    (programme_200,) = [r for r in rows if (r["annee"], r["programme"]) == (2023, "200")]

    assert annex.values[1] is None and annex.values[2] is None and annex.values[4] is None
    assert annex.values[0] == pytest.approx(3.0)
    assert programme_200["rectifications_en_cours_d_annee_eur"] == 3_500_000
    assert programme_200["credits_ouverts_eur"] == pytest.approx(43_500_000.5)


def test_a_programme_of_two_missions_has_a_sentence_for_each_and_another_has_one() -> None:
    rows = ve.prepare(frames()[0])
    rows.loc[(rows["programme_code"] == "150") & (rows["year"] == 2010), "mission_family"] = (
        "Defence"
    )

    readings = choice_readings(choices(rows, general_totals(ve.totals(rows))))

    found = {(r.keys.get("mission"), r.keys["programme"]): r.sentence for r in readings}
    said = "Programme 150 « Soutien de l'enseignement »"
    assert {key: text for key, text in found.items() if key[1] == "150"} == {
        ("tous", "150"): f"{said}, budget dépensé : de 110,0 M€ en 2010 à 118,0 M€ en 2025 "
        "(valeur la plus haute). Pas de valeur (n. c.) : 2011 à 2023.",
        ("Défense", "150"): f"{said}, mission « Défense », budget dépensé : une seule valeur, "
        "110,0 M€ en 2010. Pas de valeur (n. c.) : 2011 à 2025.",
        ("Enseignement scolaire", "150"): f"{said}, mission « Enseignement scolaire », budget "
        "dépensé : de 110,0 M€ en 2024 à 118,0 M€ en 2025. Pas de valeur (n. c.) : 2010 à 2023.",
    }
    assert found["Contrôle et exploitation aériens", "tous"] == (
        "Mission « Contrôle et exploitation aériens », budget dépensé : pas de valeur. Budget "
        "voté, pas de valeur (n. c.) : 2010 à 2022, 2024 et 2025. Budget dépensé, pas "
        "de valeur (n. c.) : 2010 à 2025."
    )
    assert [key for key in found if key[1] == "154"] == [(None, "154")]


def test_a_mission_says_that_its_programmes_change_only_when_they_are_not_the_same_each_year() -> (
    None
):
    rows = lines_of(
        [
            {"year": year, "budget_part": "BG", "programme_code": code, "mission_family": family}
            | {"voted": Decimal(1), "executed": Decimal(1)}
            for year, code, family in (
                (2024, "152", "Defence"),
                (2025, "152", "Defence"),
                (2024, "150", "School education"),
                (2025, "150", "School education"),
                (2025, "151", "School education"),
            )
        ]
    )

    readings = choice_readings(choices(rows, general_totals(ve.totals(rows))))

    said = {r.keys["mission"]: r.sentence for r in readings if r.keys["programme"] == "tous"}
    changed = "Cette mission ne réunit pas les mêmes programmes chaque année"
    assert {mission: changed in sentence for mission, sentence in said.items()} == {
        "tous": False,
        "Défense": False,
        "Enseignement scolaire": True,
    }


@pytest.mark.parametrize(
    ("spent", "figure"),
    [(Decimal("5e9"), "5\u202f000,0 M€"), (Decimal(42_000), "42\u202f000 €")],
    ids=["billions", "an-amount-that-millions-round-to-zero"],
)
def test_the_figure_of_a_choice_has_the_unit_of_its_chart(spent: Decimal, figure: str) -> None:
    rows = ve.prepare(frames()[0])
    rows.loc[(rows["programme_code"] == "151") & (rows["year"] == 2025), "executed"] = spent

    readings = choice_readings(choices(rows, general_totals(ve.totals(rows))))

    assert [r.figure for r in readings if r.keys["programme"] == "151"] == [figure]


def test_the_figure_of_a_negative_spending_says_that_the_source_gives_it() -> None:
    rows = ve.prepare(frames()[0])
    rows.loc[(rows["programme_code"] == "151") & (rows["year"] == 2025), "executed"] = Decimal(-5e6)

    readings = choice_readings(choices(rows, general_totals(ve.totals(rows))))

    (said,) = [r for r in readings if r.keys["programme"] == "151"]
    assert (said.figure, said.beside) == (
        "−5,0 M€",
        "en 2025, programme 151 « Vie de l'élève », budget dépensé, "
        "un montant négatif dans la source officielle",
    )


def test_the_first_chart_and_its_table_give_the_gap_of_each_year_and_the_reason_of_2010() -> None:
    general = general_totals(ve.totals(ve.prepare(frames()[0])))

    figure, fold = gap_blocks(general, general[-1])

    assert drawn_levels(figure.spec, "fill.spending.outturn") == {
        2023: 0.0,
        2024: pytest.approx(0.018),
        2025: pytest.approx(-0.002),
    }
    assert figure.table is fold.blocks[0]
    assert figure.table is not None
    assert [(row.name, row.values) for row in figure.table.rows] == [
        ("2025", (0.17, 0.168, pytest.approx(-0.002), pytest.approx(-1.1765, abs=1e-4))),
        (
            "2024",
            (
                pytest.approx(0.208),
                pytest.approx(0.226),
                pytest.approx(0.018),
                pytest.approx(8.6538, abs=1e-4),
            ),
        ),
        ("2023", (0.24, 0.24, 0.0, 0.0)),
        ("2010", (0.1, 0.11, NOT_COMPUTABLE, NOT_COMPUTABLE)),
    ]
    said = ve.VOTED_2010_TOTALS["general"].format(voted="4,1 Md€")
    assert said in figure.readings[0].sentence


@pytest.mark.parametrize(
    ("keys", "gaps", "reason"),
    [
        pytest.param(
            {"mission": "tous", "programme": "tous"},
            {2010: None, 2023: 0.0, 2024: 18.0, 2025: -2.0},
            ve.VOTED_2010_TOTALS["general"].format(voted="4\u202f102,0 M€"),
            id="general-budget",
        ),
        pytest.param(
            {"mission": "Enseignement scolaire", "programme": "tous"},
            {2010: None, 2023: None, 2024: 10.0, 2025: -2.0},
            ve.NO_VALUE_REASONS["voted_2010"],
            id="mission",
        ),
        pytest.param(
            {"programme": "150"},
            {2010: None, 2023: None, 2024: 10.0, 2025: -2.0},
            ve.NO_VALUE_REASONS["voted_2010"],
            id="programme",
        ),
    ],
)
def test_each_choice_draws_its_gaps_and_says_why_2010_has_none(
    page_site: Path, keys: dict[str, str], gaps: dict[int, float | None], reason: str
) -> None:
    rows = ve.prepare(frames()[0])
    readings = gap_readings(choices(rows, general_totals(ve.totals(rows))))
    (said,) = [r.sentence for r in readings if r.keys == keys]

    drawn = drawn_levels(chart_spec(page_site, "ecart-par-choix"), "fill.spending.outturn", **keys)

    assert {year: drawn.get(year) for year in gaps} == gaps
    assert f"Écart non calculable (n. c.) : 2010. {reason}" in said


@pytest.mark.parametrize(
    ("gaps", "start", "empty"),
    [
        pytest.param(
            {2018: Decimal(5_000_000), 2022: Decimal(7_000_000)},
            "de 5,0 M€ en 2018 à 7,0 M€ en 2022.",
            "2019 et 2021",
            id="reason-between-two-empty-years",
        ),
        pytest.param({}, "non calculable.", "2018, 2019, 2021 et 2022", id="no-gap-at-all"),
    ],
)
def test_a_year_with_no_gap_has_its_reason_and_is_not_also_a_year_with_no_value(
    gaps: dict[int, Decimal], start: str, empty: str
) -> None:
    every_year = [
        {"year": y, "budget_part": "BG", "programme_code": "1"} for y in range(2018, 2023)
    ]
    line = {"budget_part": "BG", "programme_code": "356", "executed": Decimal(9_000_000)}
    no_vote = {**line, "year": 2020, "no_gap_reason": "no_voted_row"}
    with_gap = [{**line, "year": year, "gap_eur": gap} for year, gap in gaps.items()]
    rows = lines_of([*every_year, no_vote, *with_gap])

    (said,) = [r for r in gap_readings(choices(rows, [])) if r.keys["programme"] == "356"]

    subject = "Programme 356 « Programme », écart : "
    assert SPACES.sub(" ", said.sentence) == (
        f"{subject}{start} Écart non calculable (n. c.) : 2020. "
        "Pas de budget voté pour ce programme cette année : l’écart n’est pas calculable. "
        f"Pas de valeur (n. c.) : {empty}."
    )


@pytest.mark.parametrize(
    ("budget", "reason"),
    [
        pytest.param({"voted": Decimal(1)}, ve.TOTAL_WITHOUT["executed"], id="no-spending"),
        pytest.param({"executed": Decimal(1)}, ve.TOTAL_WITHOUT["voted"], id="no-vote"),
    ],
)
def test_a_mission_total_with_one_budget_says_which_one_is_missing(
    budget: dict[str, Decimal], reason: str
) -> None:
    rows = lines_of([{"year": 2024, "budget_part": "BG", "programme_code": "152", **budget}])

    assert reason in total_note(ve.summarise(rows, 2024, "Defence"))


def test_the_notes_of_the_search_give_billions_in_the_unit_of_its_table() -> None:
    part = {"year": 2010, "budget_part": "BG", "programme_code": "315"}
    recovery = lines_of([{**part, "executed": Decimal("2.4e9"), "no_gap_reason": "voted_2010"}])
    late = lines_of([{**part, "executed": Decimal("2.4e9"), "no_gap_reason": "no_voted_row"}])

    of_2010, of_a_programme = (
        total_note(ve.summarise(rows, 2010, "Economic recovery plan 2009"))
        for rows in (recovery, late)
    )

    assert "a voté 4\u202f102,0 M€ pour cette mission" in of_2010
    assert "(315, 2\u202f400,0 M€)" in of_a_programme


def net_totals(voted: int, executed: int) -> pd.DataFrame:
    """Return the net totals of 2024, in millions of euros, as `state_budget_three_way` has them."""
    return pd.DataFrame(
        {
            "year": [2024, 2024],
            "series": ["decided", "done"],
            "amount_eur": [Decimal(voted) * 10**6, Decimal(executed) * 10**6],
        }
    )


def test_the_page_explains_the_two_totals_and_the_two_gaps_of_a_year_that_reconciles() -> None:
    rows = ve.prepare(frames()[0])

    said = overview_caveat(2024, rows, net_totals(168, 181))

    assert said is not None
    parts = [part for paragraph in said.answer for part in paragraph.parts]
    text = SPACES.sub(" ", " ".join(p for p in parts if isinstance(p, str)))
    assert PageLink("Vue d’ensemble", "finances-publiques.html") in parts
    assert "13,0 M€ de plus que le vote" in text
    assert "ont coûté 45,0 M€ pour 40,0 M€ votés, soit 5,0 M€ de plus" in text


def test_the_page_explains_no_other_total_when_the_net_amounts_are_not_published() -> None:
    assert overview_caveat(2024, ve.prepare(frames()[0]), None) is None


def test_the_table_gives_the_full_name_that_the_list_of_choices_shortens() -> None:
    rows = lines_of([{"year": 2024, "budget_part": "BG", "programme_code": "149", "voted": 1}])
    name = "Compétitivité et durabilité de l’agriculture, de l’agroalimentaire et de la forêt"
    rows["programme_label"] = name

    (row,) = [r for r in table_rows(rows) if r.keys["programme"] == "149"]

    assert row.name.startswith(name)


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
    assert "remboursements et dégrèvements" not in total_note(mission)
