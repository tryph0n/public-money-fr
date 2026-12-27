"""The page « Dépenses : voté et exécuté », built from the small marts of the support module."""

import re
from collections.abc import Iterator
from pathlib import Path

import pytest

from tests.site_support import read
from tests.voted_executed_support import depenses_site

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
            "Un écart n’est ni une faute ni une prévision",
            id="a-gap-is-not-a-fault",
        ),
        pytest.param(
            "Les deux sont des crédits de paiement (ce que l’État peut payer dans l’année).",
            id="payment-credits-explained",
        ),
        pytest.param(
            "Ce sont : Nouvelle action (153, 5,0 M€).",
            id="programme-with-spending-and-no-vote",
        ),
        pytest.param(
            "Ce sont : Réserve (152, 10,0 M€).",
            id="programme-with-vote-and-no-spending",
        ),
        pytest.param(
            "un budget voté nul et un budget dépensé au-dessus de zéro : Crédit sans vote "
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
            "Ce budget n’a pas de budget dépensé cette année dans les données.",
            id="part-without-spending",
        ),
        pytest.param(
            "Dans ce programme, les dépenses de personnel (20,0 M€) ont un budget voté et pas de "
            "ligne de budget dépensé",
            id="title-groups-that-differ",
        ),
        pytest.param(
            "Le chemin ne boucle pas pour : le programme 160 (Chemin cassé) en 2023 : il manque "
            "10,0 M€ ; le programme 161 (Ouverture sans vote) en 2023 a 5,0 M€ de crédits "
            "ouverts et aucun vote ; le programme 162 (Étapes en trop) en 2023 : les étapes "
            "dépassent les crédits ouverts de 10,0 M€.",
            id="path-names-only-the-programmes-that-break-it",
        ),
        pytest.param(
            "Soutien de l’enseignement (150, 2010) 100,0 110,0 non calculable non calculable",
            id="2010-has-no-gap",
        ),
    ],
)
def test_the_page_says_each_figure_and_limit_next_to_what_it_qualifies(
    page_site: Path, sentence: str
) -> None:
    assert sentence in prose_of(page_site)


def test_the_programme_200_of_2023_is_not_named_as_a_broken_path(page_site: Path) -> None:
    assert "le programme 200" not in prose_of(page_site)


def test_without_javascript_the_table_shows_the_default_year_only(page_site: Path) -> None:
    rows = [attrs for tag, attrs in read(page_site, "depenses.html").tags if tag == "tr"]

    assert sum("hidden" in attrs for attrs in rows) == 32
