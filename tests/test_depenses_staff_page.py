"""The section « Effectifs : voté et exécuté » of the page `depenses.html`, on the small marts.

The staff mart of `tests.voted_executed_support`: 2021 has voted staff only, 2022 and 2023 have
both stages, 2024 has executed staff only. 2023 totals 1,730 voted and 1,565 executed ETPT.
"""

import json
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from core.publish.reader import MARTS_DIR_ENV
from projects.public_finance.staff_voted_executed import TABLE as STAFF_TABLE
from tests.download_support import build
from tests.site_support import read
from tests.voted_executed_support import depenses_site, write_marts
from web.pages import depenses_effectifs
from web.pages.depenses import PAGE

SPACES = re.compile(r"[\u00a0\u202f\s]+")
SECTION = "Effectifs : voté et exécuté"


@pytest.fixture(scope="module")
def page_site(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Path]:
    yield from depenses_site(tmp_path_factory.mktemp("effectifs"))


def prose_of(site: Path) -> str:
    return SPACES.sub(" ", " ".join(read(site, "depenses.html").prose))


def records_of(site: Path, name: str) -> list[dict[str, Any]]:
    """The rows of the data of the chart `name`, from the block of data that the page carries."""
    blocks = [json.loads(script) for script in read(site, "depenses.html").scripts[1:]]
    (found,) = [b for b in blocks if "spec" in b and b["options"]["downloadFileName"] == name]
    return list(next(iter(found["spec"]["datasets"].values())))


def spec_of(site: Path, name: str) -> dict[str, Any]:
    blocks = [json.loads(script) for script in read(site, "depenses.html").scripts[1:]]
    (found,) = [b for b in blocks if "spec" in b and b["options"]["downloadFileName"] == name]
    return found["spec"]  # type: ignore[no-any-return]


@pytest.mark.parametrize(
    "sentence",
    [
        pytest.param(SECTION, id="heading"),
        pytest.param(
            "emplois en équivalent temps plein travaillé (ETPT). Un ETPT n’est pas une personne",
            id="etpt-explained-and-not-a-person",
        ),
        pytest.param("« emplois votés du programme »", id="programme-figure-is-not-a-ceiling"),
        pytest.param(
            "Les emplois que paient les opérateurs de l’État ne sont pas comptés",
            id="operators-are-not-counted",
        ),
        pytest.param(
            "En 2023, l’État (budget général et budgets annexes) a compté 1 565 ETPT exécutés "
            "pour 1 730 emplois votés : −165 ETPT, soit −9,5 %. Un écart n’est pas une faute",
            id="answer-for-the-last-year-with-both-stages",
        ),
        pytest.param(
            "Les deux chiffres existent de 2022 à 2023. Pour 2021, seuls les emplois votés sont "
            "connus. Pour 2024, seuls les ETPT exécutés sont connus.",
            id="years-with-one-stage-are-named",
        ),
        pytest.param(
            "En 2023, le programme 152 (Réserve) a 80 ETPT votés et aucun ETPT exécuté : il "
            "compte dans le total voté et pas dans l’autre.",
            id="programme-with-voted-only-is-named-with-its-amount",
        ),
        pytest.param(
            "En 2023, le programme 153 (Nouvelle action) a 20 ETPT exécutés et aucun emploi "
            "voté : il compte dans le total exécuté et pas dans l’autre.",
            id="programme-with-executed-only-is-named-with-its-amount",
        ),
        pytest.param(
            "2021 1 000 pas de valeur non calculable non calculable 2022 1 500 1 450 −50 −3,3 "
            "2023 1 730 1 565 −165 −9,5 2024 pas de valeur 1 200 non calculable non calculable",
            id="years-table-gap-only-where-both-stages-exist",
        ),
        pytest.param(
            "Contrôle 50 45 −5 −10,0 Défense 80 20 −60 −75,0 Éducation 1 600 1 500 −100 −6,3",
            id="missions-table-of-the-last-year",
        ),
    ],
)
def test_the_section_says_each_figure_and_limit(page_site: Path, sentence: str) -> None:
    assert sentence in prose_of(page_site)


def test_the_section_follows_the_sections_of_the_page_and_the_ceiling_word_is_used_once(
    page_site: Path,
) -> None:
    text = prose_of(page_site)
    assert text.index("Du budget voté aux crédits ouverts") < text.index(SECTION)
    staff_part = text[text.index(SECTION) :]
    assert staff_part.count("plafond") == 3
    assert "plafond d’emplois que le Parlement vote" in staff_part


def test_the_chart_of_the_years_draws_voted_and_executed_staff_in_their_own_layers(
    page_site: Path,
) -> None:
    spec = spec_of(page_site, "effectifs")
    voted, executed = spec["layer"]
    assert (voted["mark"]["style"], voted["encoding"]["y"]["field"]) == ("fill.spending.voted", "v")
    assert (executed["mark"]["style"], executed["encoding"]["y"]["field"]) == (
        "fill.spending.outturn",
        "e",
    )
    by_year = {r["y"]: (r["v"], r["e"]) for r in records_of(page_site, "effectifs")}
    assert by_year == {
        2021: (1.0, None),
        2022: (1.5, 1.45),
        2023: (1.73, 1.565),
        2024: (None, 1.2),
    }


def test_the_chart_of_the_missions_reads_the_year_and_draws_the_gap_of_missions_with_both_stages(
    page_site: Path,
) -> None:
    spec = spec_of(page_site, "effectifs-missions")
    assert spec["encoding"]["x"]["field"] == "gap"
    assert "annee_effectifs" in json.dumps(spec["transform"])
    assert {(r["y"], r["m"]): r["gap"] for r in records_of(page_site, "effectifs-missions")} == {
        (2022, "Éducation"): -50.0,
        (2023, "Contrôle"): -5.0,
        (2023, "Défense"): -60.0,
        (2023, "Éducation"): -100.0,
    }


def test_the_control_of_the_section_offers_the_years_with_both_stages_and_opens_on_the_last(
    page_site: Path,
) -> None:
    html = (page_site / "depenses.html").read_text("utf-8")
    select = re.search(r'<select[^>]*id="filtre-annee_effectifs".*?</select>', html, re.S)
    assert select is not None
    assert re.findall(r"<option[^>]*value=\"(\d+)\"", select.group(0)) == ["2022", "2023"]
    assert re.search(r"<option[^>]*value=\"2023\"[^>]*selected", select.group(0))


def test_the_section_leaves_out_while_its_mart_is_not_published(tmp_path: Path) -> None:
    marts = tmp_path / "marts"
    write_marts(marts)
    (marts / "finance" / f"{STAFF_TABLE}.parquet").unlink()
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv(MARTS_DIR_ENV, str(marts))
        site = build(tmp_path / "site", PAGE)
    text = prose_of(site)
    assert SECTION not in text and "Du budget voté aux crédits ouverts" in text


def test_the_file_of_the_section_gives_the_reason_of_a_missing_gap() -> None:
    from tests.voted_executed_support import staff_frame

    frame = staff_frame()
    names = {f: f for f in frame["mission_family"].unique()}
    rows = depenses_effectifs.download_frame(frame, names)
    chosen = rows[(rows["annee_effectifs"] == 2023) & (rows["programme"].isin(["152", "153"]))]
    assert dict(zip(chosen["programme"], chosen["raison_sans_ecart"], strict=True)) == {
        "152": "no_executed_row",
        "153": "no_voted_row",
    }
