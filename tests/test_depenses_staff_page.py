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

from core.publish.mart import Mart
from core.publish.reader import MARTS_DIR_ENV
from core.tables.writer import TableMetadata
from projects.public_finance.staff_voted_executed import TABLE as STAFF_TABLE
from tests.download_support import build
from tests.form_support import drawn_levels
from tests.site_support import read
from tests.sources_support import OPEN
from tests.voted_executed_support import (
    chart_spec,
    depenses_site,
    publish,
    staff_frame,
)
from web.model import Break, Chart, Fold, Paragraph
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
            "Un ETPT n’est pas une personne : une personne qui travaille à mi-temps",
            id="etpt-explained-and-not-a-person",
        ),
        pytest.param(
            "Le chiffre d’un programme n’est pas le plafond d’emplois que le Parlement vote, et "
            "les emplois payés par les opérateurs de l’État ne sont pas comptés La loi de finances "
            "fixe les plafonds d’emplois par ministère et par budget annexe",
            id="programme-figure-is-not-a-ceiling-and-operators-are-not-counted",
        ),
        pytest.param(
            "En 2023, l’État (budget général et budgets annexes) a compté 1 565 équivalents "
            "temps plein travaillés (ETPT) exécutés pour 1 730 emplois votés : 165 ETPT de moins, "
            "soit 9,5 %. Un écart n’est pas une faute",
            id="answer-for-the-last-year-with-both-stages",
        ),
        pytest.param(
            "De 2022 à 2023, les fichiers lus ici donnent les deux chiffres. En 2021, ils ne "
            "donnent que les emplois votés. En 2024, ils ne donnent que les ETPT exécutés. Pour "
            "une année qui n’a qu’un des deux, l’écart n’est pas calculable.",
            id="years-with-one-stage-are-named",
        ),
        pytest.param(
            "En 2021, 2022 et 2024, le total est celui du budget général seul : les fichiers lus "
            "ici ne donnent pas les emplois des budgets annexes de ces années.",
            id="years-without-annex-budgets-are-named",
        ),
        pytest.param(
            "leur écart n’est pas calculable En 2023, le programme 152 (Réserve) a 80 ETPT "
            "votés, et le fichier de l’exécution ne donne pas son nombre d’ETPT exécutés.",
            id="programme-with-voted-only-is-named-and-not-given-a-zero",
        ),
        pytest.param(
            "En 2023, le programme 153 (Nouvelle action) a 20 ETPT exécutés, et le fichier de la "
            "loi de finances ne donne pas son nombre d’emplois votés.",
            id="programme-with-executed-only-is-named-and-not-given-a-zero",
        ),
        pytest.param(
            "165 ETPT de moins que les emplois votés en 2023",
            id="figure-of-the-chosen-year-says-what-its-sign-means",
        ),
        pytest.param(
            "2024 pas de valeur 1 200 non calculable non calculable 2023 1 730 1 565 −165 −9,5 "
            "2022 1 500 1 450 −50 −3,3 2021 1 000 pas de valeur non calculable non calculable",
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


def test_more_staff_than_voted_is_said_in_words() -> None:
    latest = {"voted": 1000.0, "executed": 1025.0, "gap": 25.0, "gap_pct": 2.5}
    said = SPACES.sub(" ", depenses_effectifs.answer(2025, latest))
    assert (
        "1 025 équivalents temps plein travaillés (ETPT) exécutés pour 1 000 emplois votés : "
        "25 ETPT de plus, soit 2,5 %." in said
    )


def test_the_section_follows_the_sections_of_the_page(page_site: Path) -> None:
    text = prose_of(page_site)
    assert text.rindex("Avant de comparer") < text.rindex(SECTION)


def test_the_chart_of_the_years_draws_voted_and_executed_staff_in_their_own_layers(
    page_site: Path,
) -> None:
    spec = chart_spec(page_site, "effectifs")
    voted, executed = (
        drawn_levels(spec, f"fill.spending.{stage}") for stage in ("voted", "outturn")
    )
    assert voted == {2021: 1.0, 2022: 1.5, 2023: 1.73, 2024: None}
    assert executed == {2021: None, 2022: 1.45, 2023: 1.565, 2024: 1.2}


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
    ("parts_by_year", "executed", "sentence"),
    [
        pytest.param(
            {2011: ["BG"], 2012: ["BG", "BA"]},
            None,
            "En 2011, le total voté est celui du budget général seul : les fichiers lus ici ne "
            "donnent pas les emplois des budgets annexes de cette année.",
            id="one-year-without-annex-and-without-executed-staff",
        ),
        pytest.param(
            {2011: ["BG"], 2012: ["BG"], 2013: ["BG", "BA"]},
            100.0,
            "De 2011 à 2012, le total est celui du budget général seul : les fichiers lus ici "
            "ne donnent pas les emplois des budgets annexes de ces années.",
            id="years-in-a-row-without-annex",
        ),
        pytest.param(
            {2011: ["BG", "BA"], 2012: ["BG", "BA"]},
            100.0,
            "",
            id="every-year-has-the-same-parts",
        ),
    ],
)
def test_the_sentence_on_the_general_budget_comes_from_the_parts_of_each_year(
    parts_by_year: dict[int, list[str]], executed: float | None, sentence: str
) -> None:
    rows = pd.DataFrame(
        [
            {"year": year, "budget_part": part, "executed": executed}
            for year, parts in parts_by_year.items()
            for part in parts
        ]
    )
    assert depenses_effectifs.general_budget_only(rows) == sentence


def test_the_file_of_the_section_gives_the_reason_of_a_missing_gap_in_words(
    page_site: Path,
) -> None:
    file = json.loads((page_site / "depenses.effectifs.data.json").read_text(encoding="utf-8"))
    rows = [dict(zip(file["columns"], row, strict=True)) for row in file["rows"]]
    reasons = {r["programme"]: r["raison_sans_ecart"] for r in rows if r["annee"] == 2023}

    assert reasons["152"].startswith("Le fichier de l’exécution ne donne pas")
    assert reasons["153"].startswith("Le fichier de la loi de finances ne donne pas")


def text_of(paragraph: Paragraph | None) -> str | None:
    if paragraph is None:
        return None
    parts = (
        part if isinstance(part, str) else getattr(part, "text", "") for part in paragraph.parts
    )
    return SPACES.sub(" ", "".join(parts))


def staff_with_aides(last: int, without: int | None = None) -> pd.DataFrame:
    """Return the staff mart up to a year, its programme 151 as the programme of the AESH.

    The executed staff of that programme is left out in the year `without`.
    """
    rows = staff_frame()
    rows = rows[rows["year"] <= last].replace({"programme_code": {"151": "230"}})
    rows.loc[(rows["programme_code"] == "230") & (rows["year"] == without), "executed"] = None
    return rows.reset_index(drop=True)


def years_chart(rows: pd.DataFrame) -> tuple[Chart, list[str]]:
    """Return the chart of the years, then the paragraphs of the section on the AESH."""
    metadata = TableMetadata(STAFF_TABLE, (OPEN,), "2026-12-27", "abc")
    blocks = depenses_effectifs.blocks_of(Mart("finance", STAFF_TABLE, rows, metadata))
    (drawn,) = (block for block in blocks if isinstance(block, Chart))
    told = [
        text_of(part) or ""
        for block in blocks
        if isinstance(block, Fold)
        for part in block.blocks
        if isinstance(part, Paragraph)
    ]
    return drawn, [text for text in told if "AESH" in text]


def test_the_years_chart_and_its_table_break_where_the_aesh_enter_the_count() -> None:
    chart, (paragraph,) = years_chart(staff_with_aides(2023))

    assert SPACES.sub(" ", chart.readings[0].sentence) == (
        "Exécutés : une seule valeur, 1 565 ETPT en 2023. Depuis 2023, des accompagnants d’élèves "
        "en situation de handicap que l’État payait déjà sont entrés dans ce compte : ces années "
        "ne se comparent pas directement aux précédentes. De 2021 à 2022, le total est celui du "
        "budget général seul : les fichiers lus ici ne donnent pas les emplois des budgets annexes "
        "de ces années."
    )
    assert "Rupture de 2023" in str(chart.spec)
    assert chart.table is not None and chart.table.broken == Break(2023)
    assert "qui passe de 550 ETPT exécutés en 2022 à 500 en 2023." in paragraph
    assert "Sans ce programme, le total passe de 900 à 1 065." in paragraph


@pytest.mark.parametrize(
    "rows",
    [
        pytest.param(staff_with_aides(2022), id="no-year-after-the-move"),
        pytest.param(staff_with_aides(2023, without=2022), id="no-value-before-the-move"),
        pytest.param(staff_with_aides(2023, without=2023), id="no-value-in-the-last-year"),
        pytest.param(staff_with_aides(2024), id="no-row-in-the-last-year"),
    ],
)
def test_the_section_has_no_break_when_the_mart_lacks_what_the_paragraph_on_the_aesh_compares(
    rows: pd.DataFrame,
) -> None:
    chart, paragraphs = years_chart(rows)

    assert paragraphs == []
    assert "accompagnants" not in chart.readings[0].sentence
    assert "Rupture" not in str(chart.spec)
    assert chart.table is not None and chart.table.broken is None


PROGRAMMES = {"147": "Politique de la ville", "230": "Vie de l’élève"}


def transfer_rows(
    *programmes: tuple[int, str, str, float], gap: float | None = None
) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "year": year,
                "programme_code": code,
                "programme_label": PROGRAMMES.get(code, "Conduite"),
                "mission_family": family,
                "voted": voted,
                "gap_fte": gap,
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

SCHOOL = "School education"
MOVED_230 = (
    " Au programme 230 (Vie de l’élève), une partie de l’écart de 2023 (−6 666 ETPT) vient des "
    "accompagnants d’élèves en situation de handicap : ils sont entrés dans ce compte moins vite "
    "que le vote ne le prévoyait (rapport annuel de performances 2023 de l’enseignement scolaire, "
    "p. 154)."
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
            transfer_rows((2023, "230", SCHOOL, 79607.89), gap=-6665.89),
            MOVED + MOVED_230,
            id="programme-230-gives-its-gap",
        ),
        pytest.param(
            transfer_rows((2023, "230", SCHOOL, 79607.89)),
            None,
            id="programme-230-without-a-gap",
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
    assert text_of(depenses_effectifs.transfers(rows)) == text
