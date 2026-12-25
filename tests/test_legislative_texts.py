import dataclasses
from decimal import Decimal
from pathlib import Path

import pytest

from core.sources.manifest import load_manifest
from core.sources.periods import PeriodsRead
from core.tables.build import BuildError
from core.tables.legislative_texts import (
    FILE_2013_2023,
    FILE_2024,
    SOURCE_ID,
    assemble,
    check_years,
)
from core.tables.schemas import KEYS, SCHEMAS
from tests.raw import RAW, require_pinned
from tests.test_periods import build

LABELS = ["Niveau", "Niveau ligne", "Catégorie", "Sous-catégorie", "Ligne", "Texte législatif"]
SOLDE = ["0", "Nul", "Solde budgétaire", "Solde budgétaire", "Solde budgétaire"]
STAFF = ["2", "Sous-total de niveau 2", "Dépenses", "Budget général", "Dépenses de personnel  "]


def test_the_two_files_give_a_row_for_each_line_text_and_year_with_a_value(
    tmp_path: Path,
) -> None:
    first = build(
        ["2013", "2014", "", " "],
        [
            [*SOLDE, "LFI", "-1,125", "-2", "", ""],
            [*STAFF, "LFI", "", "3,5", "", ""],
            [*STAFF, "Exécution", "4", "5", "", ""],
        ],
        labels=LABELS,
    )
    second = build(["2015", "2016"], [[*SOLDE, "LFI", "-6,0396", "7"]], labels=LABELS)
    (tmp_path / FILE_2013_2023).write_bytes(first)
    (tmp_path / FILE_2024).write_bytes(second)
    real = load_manifest()[SOURCE_ID]
    assert real.last_update is not None
    through = {FILE_2013_2023: "2014", FILE_2024: "2015"}
    source = dataclasses.replace(
        real, last_update=dataclasses.replace(real.last_update, through=through)
    )
    files = {SOURCE_ID: [tmp_path / FILE_2013_2023, tmp_path / FILE_2024]}

    table = assemble(files, {SOURCE_ID: source})

    SCHEMAS["legislative_texts"].validate(table)
    rows = table[["year", "legislative_text", "line_label", "amount_eur"]].values.tolist()
    assert rows == [
        [2013, "LFI", "Solde budgétaire", Decimal("-1.13")],
        [2014, "LFI", "Solde budgétaire", Decimal("-2.00")],
        [2014, "LFI", "Dépenses de personnel", Decimal("3.50")],
        [2013, "Exécution", "Dépenses de personnel", Decimal("4.00")],
        [2014, "Exécution", "Dépenses de personnel", Decimal("5.00")],
        [2015, "LFI", "Solde budgétaire", Decimal("-6.04")],
    ]


def years(*periods: tuple[str, ...]) -> list[tuple[str, PeriodsRead]]:
    return [(f"f{n}.csv", PeriodsRead(periods=p, rows=())) for n, p in enumerate(periods)]


@pytest.mark.parametrize(
    ("reads", "message"),
    [
        (years(("2013",), ("2015",)), "year 2014 is in none of the files"),
        (years(("2013", "2014"), ("2014", "2015")), "year 2014 is in two files"),
    ],
    ids=["gap-between-the-files", "files-overlap"],
)
def test_a_missing_or_doubled_year_stops_the_build_and_names_the_year(
    reads: list[tuple[str, PeriodsRead]], message: str
) -> None:
    with pytest.raises(BuildError, match=message):
        check_years(reads)


def test_the_pinned_files_give_each_year_text_and_line_with_a_value_rounded_to_the_cent() -> None:
    require_pinned(SOURCE_ID)
    manifest = load_manifest()
    files = {SOURCE_ID: sorted((RAW / SOURCE_ID).iterdir())}

    table = assemble(files, manifest)

    SCHEMAS["legislative_texts"].validate(table)
    assert not table.duplicated(list(KEYS["legislative_texts"])).any()
    assert sorted(set(table["year"])) == list(range(2013, 2026))
    by_line = table.set_index(["legislative_text", "line_label", "year"])["amount_eur"]
    assert by_line[("LFI", "Solde budgétaire", 2015)] == Decimal("-74427970372.04")
    assert by_line[("LFI", "Impôt sur les sociétés", 2022)] == Decimal("40011803823.15")
    total = "Total dépenses nettes du budget général"
    assert by_line[("Dernière LFR/LFG", total, 2020)] == Decimal("413412915892.96")
    assert by_line[("LFI", total, 2015)] == Decimal("296095000000.00")
    lfi_2015 = table[(table["legislative_text"] == "LFI") & (table["year"] == 2015)]
    general = lfi_2015[
        (lfi_2015["category"] == "Dépenses") & (lfi_2015["sub_category"] == "Budget général")
    ]
    assert list(general["line_label"]) == [total]
    assert len(table) == 60 * 13 - 7
