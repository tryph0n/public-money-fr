"""The marts of the page « Dépenses : voté et exécuté », small enough to read: both tables, built
by the code of the project from a few lines of `state_budget_lines`."""

from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path

import pandas as pd
import pytest

from core.publish.mart import Mart
from core.publish.reader import MARTS_DIR_ENV, load_mart
from core.tables.writer import write_table
from projects.public_finance.spending_voted_executed import (
    DATASET,
    PROGRAMME_KEY,
    PROGRAMME_SCHEMA,
    PROGRAMME_TABLE,
    SCHEMA,
    TABLE,
    TITLE_KEY,
    spending,
)
from tests.download_support import build
from tests.sources_support import OPEN
from web.pages.depenses import PAGE

LABELS = {
    "150": ("Soutien de l'enseignement", "Éducation", "Family A"),
    "151": ("Vie de l'élève", "Éducation", "Family A"),
    "152": ("Réserve", "Défense", "Family B"),
    "153": ("Nouvelle action", "Défense", "Family B"),
    "154": ("Crédit sans vote", "Défense", "Family B"),
    "155": ("Étude extraite", "Défense", "Family B"),
    "160": ("Chemin cassé", "Défense", "Family B"),
    "161": ("Ouverture sans vote", "Défense", "Family B"),
    "162": ("Étapes en trop", "Défense", "Family B"),
    "200": ("Remboursements et dégrèvements", "Gestion des finances", "Family C"),
    "760": ("Compte spécial", "Comptes", "Family D"),
    "900": ("Budget annexe", "Contrôle", "Family E"),
}


def line(
    stage: str,
    amount: str,
    programme: str,
    year: int,
    *,
    title: str = "other",
    part: str = "BG",
    basis: str = "budget",
) -> dict[str, object]:
    """One line of the state budget; `amount` is in millions of euros."""
    return {
        "year": year,
        "budget_part": part,
        "programme_code": programme,
        "title_group": title,
        "stage": stage,
        "credit_type": "CP",
        "basis": basis,
        "amount_eur": (Decimal(amount) * 1_000_000).quantize(Decimal("0.01")),
        "source_id": OPEN,
    }


def state_budget_lines() -> list[dict[str, object]]:
    """The lines of three years: a complete year, a year that holds each case, and 2010."""
    return [
        line("voted", "100.00", "150", 2010),
        line("executed", "110.00", "150", 2010),
        line("voted", "100.00", "150", 2024),
        line("executed", "110.00", "150", 2024),
        line("voted", "20.00", "151", 2024, title="T2"),
        line("voted", "30.00", "151", 2024),
        line("executed", "20.00", "151", 2024, title="T2"),
        line("executed", "30.00", "151", 2024),
        line("voted", "10.00", "152", 2024),
        line("executed", "5.00", "153", 2024),
        line("voted", "0.00", "154", 2024),
        line("executed", "7.00", "154", 2024),
        line("voted", "8.00", "155", 2024, basis="pdf_extraction"),
        line("executed", "9.00", "155", 2024),
        line("voted", "40.00", "200", 2024),
        line("executed", "45.00", "200", 2024),
        line("voted", "10.00", "760", 2024, part="CAS"),
        line("voted", "120.00", "150", 2025),
        line("executed", "118.00", "150", 2025),
        line("voted", "20.00", "151", 2025, title="T2"),
        line("voted", "30.00", "151", 2025),
        line("executed", "50.00", "151", 2025),
        line("voted", "100.00", "160", 2023),
        line("executed", "100.00", "160", 2023),
        line("opened", "110.00", "160", 2023),
        line("voted", "40.00", "200", 2023),
        line("executed", "40.00", "200", 2023),
        line("amending_laws", "3.50", "200", 2023),
        line("opened", "43.50000050", "200", 2023),
        line("carried_over", "5.00", "161", 2023),
        line("opened", "5.00", "161", 2023),
        line("voted", "100.00", "162", 2023),
        line("executed", "100.00", "162", 2023),
        line("opened", "90.00", "162", 2023),
        line("voted", "3.00", "900", 2023, part="BA"),
        line("opened", "3.00", "900", 2023, part="BA"),
    ]


def nomenclature(lines: pd.DataFrame) -> pd.DataFrame:
    keys = lines[list(PROGRAMME_KEY)].drop_duplicates()
    keys = keys.assign(
        programme_label=[LABELS[c][0] for c in keys["programme_code"]],
        mission_code="AB",
        mission_label=[LABELS[c][1] for c in keys["programme_code"]],
        mission_family=[LABELS[c][2] for c in keys["programme_code"]],
    )
    return keys.reset_index(drop=True)


def frames() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return the programme table and the title-group table."""
    lines = pd.DataFrame(state_budget_lines()).astype({"year": "int16"})
    labels = nomenclature(lines)
    return (
        spending(lines, labels, by_title_group=False),
        spending(lines, labels, by_title_group=True),
    )


def write_marts(folder: Path, source_ids: tuple[str, ...] = (OPEN,)) -> None:
    """Write both tables where the reader of the marts finds them, from the given sources."""
    programmes, titles = frames()
    write_table(
        programmes,
        PROGRAMME_TABLE,
        folder / "finance" / f"{PROGRAMME_TABLE}.parquet",
        list(source_ids),
        schema=PROGRAMME_SCHEMA,
        key=PROGRAMME_KEY,
    )
    write_table(
        titles,
        TABLE,
        folder / "finance" / f"{TABLE}.parquet",
        list(source_ids),
        schema=SCHEMA,
        key=TITLE_KEY,
    )


def read_marts(folder: Path) -> tuple[Mart, Mart]:
    """Write both tables into `folder` and read them back: the programme table, then the title-group
    table."""
    write_marts(folder)
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv(MARTS_DIR_ENV, str(folder))
        return (
            load_mart(DATASET, PROGRAMME_TABLE),
            load_mart(DATASET, TABLE),
        )


def depenses_site(folder: Path) -> Iterator[Path]:
    """Build the page `depenses.html` on the small marts and yield its site, as a fixture does.

    The marts are read through `PUBLIC_MONEY_MARTS_DIR` until the fixture ends.
    """
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv(MARTS_DIR_ENV, str(folder / "marts"))
        write_marts(folder / "marts")
        yield build(folder / "site", PAGE)
