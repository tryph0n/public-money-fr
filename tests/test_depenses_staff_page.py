"""The section « Effectifs : voté et exécuté » of the page `depenses.html`, on the small marts.

The staff mart of `tests.voted_executed_support`: 2021 has voted staff only, 2022 and 2023 have
both stages, 2024 has executed staff only. 2023 totals 1,730 voted and 1,565 executed ETPT.
"""

import json
import re
from collections.abc import Iterator
from pathlib import Path

import pandas as pd
import pytest

from core.publish.reader import MARTS_DIR_ENV
from projects.public_finance.staff_voted_executed import TABLE as STAFF_TABLE
from tests.download_support import build
from tests.site_support import read
from tests.voted_executed_support import (
    chart_records,
    chart_spec,
    depenses_site,
    publish,
    staff_frame,
)
from web.pages import depenses_effectifs
from web.pages.depenses import PAGE

SPACES = re.compile(r"[\u00a0\u202f\s]+")
SECTION = "Effectifs : voté et exécuté"


@pytest.fixture(scope="module")
def page_site(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Path]:
    yield from depenses_site(tmp_path_factory.mktemp("effectifs"))


def prose_of(site: Path) -> str:
    return SPACES.sub(" ", " ".join(read(site, "depenses.html").prose))


@pytest.mark.parametrize(
    "sentence",
    [
        pytest.param(SECTION, id="heading"),
        pytest.param(
            "en équivalents temps plein travaillés (ETPT). Un ETPT n’est pas une personne",
            id="etpt-explained-and-not-a-person",
        ),
        pytest.param(
            "Le chiffre d’un programme n’est pas le plafond d’emplois que le Parlement vote : la "
            "loi de finances fixe ces plafonds par ministère et par budget annexe (loi organique "
            "relative aux lois de finances, article 34).",
            id="programme-figure-is-not-a-ceiling",
        ),
        pytest.param(
            "Les emplois payés par les opérateurs de l’État ne sont pas comptés",
            id="operators-are-not-counted",
        ),
        pytest.param(
            "En 2023, l’État (budget général et budgets annexes) a compté 1 565 ETPT exécutés "
            "pour 1 730 emplois votés : −165 ETPT, soit −9,5 %. Un écart n’est pas une faute",
            id="answer-for-the-last-year-with-both-stages",
        ),
        pytest.param(
            "De 2022 à 2023, les fichiers lus ici donnent les deux chiffres. En 2021, ils ne "
            "donnent que les emplois votés. En 2024, ils ne donnent que les ETPT exécutés. Pour "
            "une année qui n’a qu’un des deux, l’écart n’est pas calculable.",
            id="years-with-one-stage-are-named",
        ),
        pytest.param(
            "En 2021, 2022 et 2024, le total est celui du budget général seul : ces fichiers ne "
            "donnent pas les emplois des budgets annexes de ces années.",
            id="years-without-annex-budgets-are-named",
        ),
        pytest.param(
            "Programmes dont les fichiers ne donnent qu’un des deux chiffres : En 2023, "
            "le programme 152 (Réserve) a 80 ETPT votés, et le fichier de l’exécution ne donne pas "
            "son nombre d’ETPT exécutés.",
            id="programme-with-voted-only-is-named-and-not-given-a-zero",
        ),
        pytest.param(
            "En 2023, le programme 153 (Nouvelle action) a 20 ETPT exécutés, et le fichier de la "
            "loi de finances ne donne pas son nombre d’emplois votés.",
            id="programme-with-executed-only-is-named-and-not-given-a-zero",
        ),
        pytest.param(
            "Écart des ETPT exécutés aux emplois votés, par mission, comptabilité budgétaire de "
            "l’État, pour l’année choisie "
            "(2023 à l’ouverture de la page)",
            id="missions-caption-names-the-year-it-opens-on",
        ),
        pytest.param(
            "2021 1 000 pas de valeur non calculable non calculable 2022 1 500 1 450 −50 −3,3 "
            "2023 1 730 1 565 −165 −9,5 2024 pas de valeur 1 200 non calculable non calculable",
            id="years-table-gap-only-where-both-stages-exist",
        ),
        pytest.param(
            "Contrôle et exploitation aériens 50 45 −5 −10,0 "
            "Défense 80 20 −60 −75,0 Enseignement scolaire 1 600 1 500 −100 −6,3",
            id="missions-table-of-the-last-year",
        ),
    ],
)
def test_the_section_says_each_figure_and_limit(page_site: Path, sentence: str) -> None:
    assert sentence in prose_of(page_site)


def test_the_section_follows_the_sections_of_the_page(page_site: Path) -> None:
    text = prose_of(page_site)
    assert text.index("Du budget voté aux crédits ouverts") < text.index(SECTION)


def test_the_chart_of_the_years_draws_voted_and_executed_staff_in_their_own_layers(
    page_site: Path,
) -> None:
    spec = chart_spec(page_site, "effectifs")
    voted, executed = spec["layer"]
    assert (voted["mark"]["style"], voted["encoding"]["y"]["field"]) == ("fill.spending.voted", "v")
    assert (executed["mark"]["style"], executed["encoding"]["y"]["field"]) == (
        "fill.spending.outturn",
        "e",
    )
    by_year = {r["y"]: (r["v"], r["e"]) for r in chart_records(page_site, "effectifs")}
    assert by_year == {
        2021: (1.0, None),
        2022: (1.5, 1.45),
        2023: (1.73, 1.565),
        2024: (None, 1.2),
    }


def test_the_chart_of_the_missions_reads_the_year_and_draws_the_gap_of_missions_with_both_stages(
    page_site: Path,
) -> None:
    spec = chart_spec(page_site, "effectifs-missions")
    bars, zero = spec["layer"]
    assert bars["encoding"]["x"]["field"] == "gap"
    assert "annee_effectifs" in json.dumps(bars["transform"])
    assert zero["mark"]["type"] == "rule" and zero["encoding"]["x"]["field"] == "zero"
    assert {(r["y"], r["m"]): r["gap"] for r in chart_records(page_site, "effectifs-missions")} == {
        (2022, "Enseignement scolaire"): -50.0,
        (2023, "Contrôle et exploitation\naériens"): -5.0,
        (2023, "Défense"): -60.0,
        (2023, "Enseignement scolaire"): -100.0,
    }


def test_the_control_of_the_section_offers_the_years_with_both_stages_and_opens_on_the_last(
    page_site: Path,
) -> None:
    html = (page_site / "depenses.html").read_text("utf-8")
    select = re.search(r'<select[^>]*id="filtre-annee_effectifs".*?</select>', html, re.S)
    assert select is not None
    assert re.findall(r"<option[^>]*value=\"(\d+)\"", select.group(0)) == ["2022", "2023"]
    assert re.search(r"<option[^>]*value=\"2023\"[^>]*selected", select.group(0))


def test_the_section_says_that_the_data_are_not_published_while_its_mart_is_not(
    tmp_path: Path,
) -> None:
    marts = tmp_path / "marts"
    publish(marts)
    (marts / "finance" / f"{STAFF_TABLE}.parquet").unlink()
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv(MARTS_DIR_ENV, str(marts))
        site = build(tmp_path / "site", PAGE)
    text = prose_of(site)
    staff_part = text[text.index(SECTION) :]
    assert "Les données de cette partie ne sont pas encore publiées." in staff_part
    assert "Du budget voté aux crédits ouverts" in text


@pytest.mark.parametrize(
    ("parts_by_year", "sentence"),
    [
        pytest.param(
            {2011: ["BG"], 2012: ["BG", "BA"]},
            "En 2011, le total est celui du budget général seul : ces fichiers ne donnent pas "
            "les emplois des budgets annexes de cette année.",
            id="one-year-without-annex",
        ),
        pytest.param(
            {2011: ["BG"], 2012: ["BG"], 2013: ["BG", "BA"]},
            "De 2011 à 2012, le total est celui du budget général seul : ces fichiers ne donnent "
            "pas les emplois des budgets annexes de ces années.",
            id="years-in-a-row-without-annex",
        ),
        pytest.param(
            {2011: ["BG", "BA"], 2012: ["BG", "BA"]}, "", id="every-year-has-the-same-parts"
        ),
    ],
)
def test_the_sentence_on_the_general_budget_comes_from_the_parts_of_each_year(
    parts_by_year: dict[int, list[str]], sentence: str
) -> None:
    rows = pd.DataFrame(
        [
            {"year": year, "budget_part": part}
            for year, parts in parts_by_year.items()
            for part in parts
        ]
    )
    assert depenses_effectifs.general_budget_only(rows) == sentence


def test_the_file_of_the_section_gives_the_reason_of_a_missing_gap() -> None:
    frame = staff_frame()
    rows = depenses_effectifs.download_frame(frame)
    chosen = rows[(rows["annee"] == 2023) & (rows["programme"].isin(["152", "153"]))]
    assert dict(zip(chosen["programme"], chosen["raison_sans_ecart"], strict=True)) == {
        "152": "no_executed_row",
        "153": "no_voted_row",
    }


def transfer_rows(*programmes: tuple[int, str, str, float]) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "year": year,
                "programme_code": code,
                "programme_label": "Politique de la ville" if code == "147" else "Conduite",
                "mission_family": family,
                "voted": voted,
            }
            for year, code, family, voted in programmes
        ]
    )


HOUSING = "Territorial cohesion and housing"
ECOLOGY = "Ecology and sustainable development"
MOVED = (
    "Des emplois votés pour un programme peuvent passer, pendant l’année, à un programme d’une "
    "autre mission : l’écart des deux missions contient alors ce transfert."
)
MOVED_2017 = (
    " En 2017, l’ensemble des moyens du programme 337 (12 288 ETPT votés) est transféré au "
    "programme 217 (Cour des comptes, exécution budgétaire 2017, p. 43). Dans le tableau par "
    "mission, le premier est dans la mission « Cohésion des territoires » et le second dans la "
    "mission « Écologie, développement et mobilité durables ». Ces emplois sont comptés dans "
    "l’exécution du programme 217 : ils sont donc dans les deux totaux de l’État."
)
MOVED_147 = (
    " Au programme 147 (Politique de la ville), 264,5 ETPT sont transférés à d’autres "
    "programmes en 2022, pour 291 votés (rapport annuel de performances 2023, p. 217)."
)


@pytest.mark.parametrize(
    ("rows", "text"),
    [
        pytest.param(
            transfer_rows(
                (2017, "337", HOUSING, 12288.0),
                (2017, "217", ECOLOGY, 28681.0),
                (2022, "147", HOUSING, 291.0),
                (2023, "147", HOUSING, 291.0),
            ),
            MOVED + MOVED_2017 + MOVED_147,
            id="both-notes-with-the-figures-of-the-mart",
        ),
        pytest.param(
            transfer_rows((2022, "147", HOUSING, 291.0), (2017, "217", ECOLOGY, 1.0)),
            MOVED + MOVED_147,
            id="programme-337-absent-leaves-its-sentence-out",
        ),
        pytest.param(
            transfer_rows((2023, "147", HOUSING, 291.0), (2017, "217", ECOLOGY, 1.0)),
            None,
            id="no-row-of-the-notes-no-paragraph",
        ),
    ],
)
def test_the_paragraph_on_transfers_is_there_with_its_rows_and_absent_without_them(
    rows: pd.DataFrame, text: str | None
) -> None:
    paragraph = depenses_effectifs.transfers(rows)
    shown = None
    if paragraph is not None:
        shown = SPACES.sub(
            " ", "".join(p if isinstance(p, str) else p.text for p in paragraph.parts)
        )
    assert shown == text


@pytest.mark.parametrize(
    ("low", "high", "labels", "expected"),
    [
        pytest.param(-16814, 11985, 2, [-15000, 0], id="both sides, two labels"),
        pytest.param(-16814, 11985, 4, [-10000, 0, 10000], id="both sides, four labels"),
        pytest.param(-17226, 1, 5, [-15000, -10000, -5000, 0], id="negative gaps, five labels"),
        pytest.param(-3, 0, 2, [-3, 0], id="small values keep zero and one more"),
        pytest.param(0, 40, 2, [0, 40], id="positive gaps"),
        pytest.param(0, 0, 3, [0], id="no gap at all"),
    ],
)
def test_the_axis_of_the_gap_has_zero_and_round_values_inside_the_data_range(
    low: float, high: float, labels: int, expected: list[int]
) -> None:
    assert depenses_effectifs.axis_ticks(low, high, labels) == expected
