"""The last figure and the sentence of a chart, from its values."""

import pytest

from web.amounts import balance_word
from web.model import Break, Reading
from web.readings import (
    BOTH,
    BOTTOM,
    HIGHEST,
    NEITHER,
    Extremes,
    balance_reading,
    by_year,
    ranking,
    reading,
    since_break,
)
from web.typography import number


def md(value: float) -> str:
    return f"{number(value, 1)} Md€"


@pytest.mark.parametrize(
    ("values", "sentence"),
    [
        (
            [1.0, 9.0, 4.0],
            "De 1,0 Md€ en 2020 à 4,0 Md€ en 2022. Valeur la plus haute : 9,0 Md€ en 2021.",
        ),
        ([1.0, 4.0, 9.0], "De 1,0 Md€ en 2020 à 9,0 Md€ en 2022 (valeur la plus haute)."),
        ([9.0, 4.0, 1.0], "De 9,0 Md€ en 2020 (valeur la plus haute) à 1,0 Md€ en 2022."),
        (
            [1.0, 9.0, 4.0, 9.0],
            "De 1,0 Md€ en 2020 à 9,0 Md€ en 2023 (valeur la plus haute, comme en 2021).",
        ),
        (
            [4.0, 9.0, 4.0],
            "4,0 Md€ en 2020 comme en 2022. Valeur la plus haute : 9,0 Md€ en 2021.",
        ),
        ([9.0, 4.0, 9.0], "9,0 Md€ en 2020 comme en 2022 (valeur la plus haute)."),
        ([1.0, 9.0], "De 1,0 Md€ en 2020 à 9,0 Md€ en 2021."),
        ([9.04, 9.01, 9.0], "Toujours la même valeur, 9,0 Md€, en 2020 comme en 2022."),
        ([None, 9.0], "Une seule valeur, 9,0 Md€ en 2021."),
        (
            [0.0, None, 0.0, None],
            "La même valeur, 0,0 Md€, en 2020, en 2022 et chaque fois que la source en donne une "
            "entre les deux. Pas de valeur ensuite.",
        ),
        ([None, 9.0, 9.0], "Toujours la même valeur, 9,0 Md€, en 2021 comme en 2022."),
        (
            [1.0, 9.0, 9.0, 9.0, 4.0],
            "De 1,0 Md€ en 2020 à 4,0 Md€ en 2024. "
            "Valeur la plus haute : 9,0 Md€ en 2021, en 2022 et en 2023.",
        ),
        (
            [1.0, 9.0, 9.0, 9.0, 9.0, 4.0],
            "De 1,0 Md€ en 2020 à 4,0 Md€ en 2025. "
            "Valeur la plus haute : 9,0 Md€ en 2021, en 2022, en 2023 et 1 autre fois.",
        ),
        (
            [1.0, 9.0, 9.0, 9.0, 9.0, 9.0, 4.0],
            "De 1,0 Md€ en 2020 à 4,0 Md€ en 2026. "
            "Valeur la plus haute : 9,0 Md€ en 2021, en 2022, en 2023 et 2 autres fois.",
        ),
    ],
    ids=[
        "highest-within",
        "highest-last",
        "highest-first",
        "highest-last-and-within",
        "first-is-last",
        "first-is-last-and-highest",
        "two-values-have-no-extreme",
        "one-text",
        "one-value",
        "one-text-with-a-year-missing-between",
        "one-text-with-a-year-missing-before",
        "three-dates",
        "four-dates",
        "five-dates",
    ],
)
def test_the_sentence_gives_the_first_the_last_and_the_highest_value_without_repetition(
    values: list[float | None], sentence: str
) -> None:
    assert reading(by_year(enumerate(values, 2020)), md).sentence == sentence


@pytest.mark.parametrize(
    ("extremes", "sentence"),
    [
        (
            BOTH,
            "De −2,0 Md€ en 2020 à −4,0 Md€ en 2023. Valeur la plus haute : 1,0 Md€ en 2021 ; "
            "valeur la plus basse : −9,0 Md€ en 2022.",
        ),
        (
            BOTTOM,
            "De −2,0 Md€ en 2020 à −4,0 Md€ en 2023. Valeur la plus basse : −9,0 Md€ en 2022.",
        ),
        (NEITHER, "De −2,0 Md€ en 2020 à −4,0 Md€ en 2023."),
    ],
    ids=["both", "lowest-only", "neither"],
)
def test_the_sentence_gives_the_extremes_that_the_page_asks_for(
    extremes: Extremes, sentence: str
) -> None:
    series = by_year(enumerate([-2.0, 1.0, -9.0, -4.0], 2020))

    assert reading(series, md, extremes=extremes).sentence == sentence


@pytest.mark.parametrize(
    ("values", "sentence", "beside"),
    [
        (
            [-4.0, -1.0, -9.0, -5.0],
            "De −4,0 Md€ en 2020 à −5,0 Md€ en 2023. Déficit le plus faible : 1,0 Md€ en 2021 ; "
            "déficit le plus élevé : 9,0 Md€ en 2022.",
            "en 2023, un déficit",
        ),
        (
            [-1.0, -4.0, -9.0],
            "De −1,0 Md€ en 2020 (déficit le plus faible) à −9,0 Md€ en 2022 "
            "(déficit le plus élevé).",
            "en 2022, un déficit",
        ),
        (
            [-4.0, 0.04, -9.0, -0.04],
            "De −4,0 Md€ en 2020 à 0,0 Md€ en 2023 (déficit le plus faible, comme en 2021). "
            "Déficit le plus élevé : 9,0 Md€ en 2022.",
            "en 2023, un solde nul",
        ),
        (
            [1.0, -4.0, -9.0, 0.1],
            "De 1,0 Md€ en 2020 (valeur la plus haute) à 0,1 Md€ en 2023. "
            "Valeur la plus basse : −9,0 Md€ en 2022.",
            "en 2023, un excédent",
        ),
    ],
    ids=["deficits-within", "deficits-at-the-ends", "shown-as-zero", "a-surplus"],
)
def test_a_balance_names_its_deficits_until_one_value_shows_a_surplus(
    values: list[float], sentence: str, beside: str
) -> None:
    said = balance_reading(by_year(enumerate(values, 2020)), md)

    assert (said.sentence, said.beside) == (sentence, beside)


def test_a_last_year_with_no_value_gives_the_last_measured_year_and_says_so() -> None:
    said = reading(by_year([(2023, 1.0), (2024, 2.0), (2025, None), (2026, float("nan"))]), md)

    assert said == Reading(
        "De 1,0 Md€ en 2023 à 2,0 Md€ en 2024. Pas de valeur ensuite.", "2,0 Md€", "en 2024"
    )


def test_a_series_with_no_value_gives_a_sentence_and_no_figure() -> None:
    assert reading(by_year([(2025, None)]), md, subject="budget voté") == Reading(
        "Budget voté : pas de valeur."
    )


def test_the_subject_and_the_meaning_of_the_last_value_stand_beside_the_figure() -> None:
    said = reading(
        by_year([(2024, 3.0), (2025, -2.0)]),
        md,
        subject="solde de l’État",
        meaning=lambda value: "un déficit" if value < 0 else "un excédent",
        after="Des prévisions ensuite.",
    )

    assert said == Reading(
        "Solde de l’État : de 3,0 Md€ en 2024 à −2,0 Md€ en 2025. Des prévisions ensuite.",
        "−2,0 Md€",
        "en 2025, solde de l’État, un déficit",
    )


@pytest.mark.parametrize(
    ("values", "sentence"),
    [
        (
            [(2021, 900.0), (2022, 800.0), (2023, 454.6), (2025, 441.2)],
            "De 454,6 Md€ en 2023 à 441,2 Md€ en 2025. "
            "Les montants d’avant 2023 ne se comparent pas directement.",
        ),
        ([(2023, 454.6), (2025, 441.2)], "De 454,6 Md€ en 2023 à 441,2 Md€ en 2025."),
        (
            [(2021, 900.0), (2022, 800.0), (2023, None)],
            "De 900,0 Md€ en 2021 à 800,0 Md€ en 2022. Pas de valeur ensuite.",
        ),
    ],
    ids=["values-on-both-sides", "no-value-before", "no-value-since"],
)
def test_the_sentence_never_compares_a_year_before_the_break_with_a_later_one(
    values: list[tuple[int, float | None]], sentence: str
) -> None:
    assert since_break(values, md, Break(2023)).sentence == sentence


ENTRIES = [("Impôts", 5.0), ("Cotisations", 5.0), ("Dons", None), ("Taxes", 1.0)]


@pytest.mark.parametrize(
    ("total", "highest", "lowest", "expected"),
    [
        (
            8.0,
            {"entrée la plus grande": ENTRIES, "sortie la plus grande": [("École", 7.0)]},
            False,
            Reading(
                "En 2025, entrée la plus grande : 5,0 Md€ (« Impôts » et « Cotisations ») ; "
                "sortie la plus grande : 7,0 Md€ (École).",
                "8,0 Md€",
                "en 2025, le total",
            ),
        ),
        (
            24.0,
            {HIGHEST: [(name, 5.0) for name in "ABCDE"] + [("F", -1.0)]},
            True,
            Reading(
                "En 2025, valeur la plus haute : 5,0 Md€ (« A », « B », « C » et 2 autres) ; "
                "valeur la plus basse : −1,0 Md€ (F).",
                "24,0 Md€",
                "en 2025, le total, un excédent",
            ),
        ),
        (
            None,
            {HIGHEST: [("Dons", None)]},
            False,
            Reading("En 2025, pas de valeur.", "", "en 2025, le total"),
        ),
    ],
    ids=["two-sides-and-equal-names", "many-equal-names-and-the-lowest", "no-value"],
)
def test_a_chart_of_one_year_gives_its_highest_value_with_its_name(
    total: float | None,
    highest: dict[str, list[tuple[str, float | None]]],
    lowest: bool,
    expected: Reading,
) -> None:
    meaning = balance_word if lowest else None

    said = ranking("en 2025", ("le total", total), highest, md, lowest=lowest, meaning=meaning)

    assert said == expected
