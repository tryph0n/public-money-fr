"""The marts of the page « Dépenses : voté et exécuté », small enough to read: both tables, built
by the code of the project from a few lines of `state_budget_lines`."""

import json
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path
from typing import Any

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
from projects.public_finance.staff_voted_executed import KEY as STAFF_KEY
from projects.public_finance.staff_voted_executed import SCHEMA as STAFF_SCHEMA
from projects.public_finance.staff_voted_executed import TABLE as STAFF_TABLE
from projects.public_finance.staff_voted_executed import staff
from tests.download_support import build
from tests.site_support import read
from tests.sources_support import OPEN
from web.pages.depenses import PAGE

LABELS = {
    "150": ("Soutien de l'enseignement", "Éducation", "School education"),
    "151": ("Vie de l'élève", "Éducation", "School education"),
    "152": ("Réserve", "Défense", "Defence"),
    "153": ("Nouvelle action", "Défense", "Defence"),
    "154": ("Crédit sans vote", "Défense", "Defence"),
    "155": ("Étude extraite", "Défense", "Defence"),
    "160": ("Chemin cassé", "Défense", "Defence"),
    "161": ("Ouverture sans vote", "Défense", "Defence"),
    "162": ("Étapes en trop", "Défense", "Defence"),
    "200": ("Remboursements et dégrèvements", "Gestion des finances", "Tax refunds and relief"),
    "760": ("Compte spécial", "Comptes", "State real estate"),
    "900": (
        "Budget annexe",
        "Contrôle et exploitation aériens",
        "Air traffic control and operations",
    ),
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


def staff_row(
    stage: str, fte: float, programme: str, year: int, part: str = "BG"
) -> dict[str, object]:
    return {
        "year": year,
        "budget_part": part,
        "programme_code": programme,
        "stage": stage,
        "fte": fte,
        "source_id": OPEN,
    }


def staff_frame() -> pd.DataFrame:
    """Return the staff mart: 2021 voted only, 2022 and 2023 with both stages, 2024 executed only.

    2023 holds a programme with a voted figure only (152), one with an executed figure only (153)
    and an annex budget (900); the totals of 2023 are 1,730 voted and 1,565 executed ETPT.
    """
    rows = [
        staff_row("voted", 1000.0, "150", 2021),
        staff_row("voted", 1000.0, "150", 2022),
        staff_row("executed", 900.0, "150", 2022),
        staff_row("voted", 500.0, "151", 2022),
        staff_row("executed", 550.0, "151", 2022),
        staff_row("voted", 1100.0, "150", 2023),
        staff_row("executed", 1000.0, "150", 2023),
        staff_row("voted", 500.0, "151", 2023),
        staff_row("executed", 500.0, "151", 2023),
        staff_row("voted", 80.0, "152", 2023),
        staff_row("executed", 20.0, "153", 2023),
        staff_row("voted", 50.0, "900", 2023, "BA"),
        staff_row("executed", 45.0, "900", 2023, "BA"),
        staff_row("executed", 1200.0, "150", 2024),
    ]
    employment = pd.DataFrame(rows).astype({"year": "int16"})
    return staff(employment, nomenclature(employment))


def write_marts(folder: Path, source_ids: tuple[str, ...] = (OPEN,)) -> None:
    """Write the three tables where the reader of the marts finds them, from the given sources."""
    programmes, titles = frames()
    write_table(
        staff_frame(),
        STAFF_TABLE,
        folder / "finance" / f"{STAFF_TABLE}.parquet",
        list(source_ids),
        schema=STAFF_SCHEMA,
        key=STAFF_KEY,
    )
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


def chart_spec(site: Path, name: str = "depenses") -> dict[str, Any]:
    """The spec of the chart `name` of the page, from the block of data that the page carries."""
    blocks = [json.loads(script) for script in read(site, "depenses.html").scripts[1:]]
    (found,) = [
        block["spec"]
        for block in blocks
        if "spec" in block and block["options"]["downloadFileName"] == name
    ]
    return found  # type: ignore[no-any-return]


def chart_records(site: Path, name: str) -> list[dict[str, Any]]:
    """The rows of the data of the chart `name`."""
    return list(next(iter(chart_spec(site, name)["datasets"].values())))
