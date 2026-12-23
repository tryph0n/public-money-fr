"""Parser of the annex budget files of the settlement law, 2023 to 2025 (generation G5).

The annex budgets (budgets annexes: `Contrôle et exploitation aériens` and `Publications
officielles et information administrative`) are not in the `Annexe1` and `Annexe2` files. Each
year has four files of their own, `BACEA-Dev_AEN`, `BACEA-Dev_CPN` (programmes 612 to 614) and
`BAPOIA-Synt_AE`, `BAPOIA-Synt_CP` (programmes 623 and 624), with a row for each programme and
title, and some memo lines that give no row. The files have no year column, so the year is the
one of the manifest entry, and they give no mission.
"""

import re
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

import pandas as pd

from core.parse.budget_rows import (
    TOLERANCE_PER_CELL,
    BudgetRowError,
    check_programmes,
    map_budget_rows,
)
from core.parse.numbers import parse_amount
from core.sources.manifest import Source
from core.tables.execution_g5 import Check, RowDifference, read_annex

CREDIT_OF_FILE = {
    "BACEA-Dev_AEN": "AE",
    "BACEA-Dev_CPN": "CP",
    "BAPOIA-Synt_AE": "AE",
    "BAPOIA-Synt_CP": "CP",
}
VOTED_FROM = 2024
_LEGISLATIVE = (
    "Ouverture_d'AE_liee_aux_mesures_legislatives_(LFR/LFG)",
    "Annulation_d'AE_liee_aux_mesures_legislatives_(LFR/LFG)",
    "Ouverture_de_CP_liee_aux_mesures_legislatives_(LFR/LFG)",
    "Annulation_de_CP_liee_aux_mesures_legislatives_(LFR/LFG)",
    "Modifications_d'autorisations_d'engagement_liees_aux_mesures_legislatives",
    "Modifications_de_credits_de_paiement_liees_aux_mesures_legislatives",
)
_REGULATORY = (
    "Ouverture_d'AE_liee_aux_mesures_reglementaires",
    "Annulation_d'AE_liee_aux_mesures_reglementaires",
    "Ouverture_de_CP_liee_aux_mesures_reglementaires",
    "Annulation_de_CP_liee_aux_mesures_reglementaires",
    "Modifications_d'autorisations_d'engagement_liees_aux_mesures_reglementaires",
    "Modifications_de_credits_de_paiement_liees_aux_mesures_reglementaires",
)
_ASKED_IN_THE_LAW = (
    "_a_demander_dans_le_projet_de_loi_relative_aux_resultats_de_la_gestion_et_portant_"
    "approbation_des_comptes_de_l'annee_"
)
#: The stage of each column that a file can hold; `None` is a column with no stage (rule 4 of
#: the model page). The names differ between files and years by a trailing `_` and by `paiement`
#: or `paiements`, so each name is listed, and a name that is not here makes the parser fail.
STAGES: dict[str, str | None] = {
    **dict.fromkeys(("AE_Initiales", "CP_Initiaux", "CP_Initiales"), "voted"),
    **dict.fromkeys(_LEGISLATIVE, "amending_laws"),
    **dict.fromkeys(_REGULATORY, "regulatory_moves"),
    **dict.fromkeys(
        ("Fongibilite_asymetrique", "Fongibilite_intertitres"), "asymmetric_fungibility"
    ),
    **dict.fromkeys(
        (
            "Total_des_autorisations_d'engagement_",
            "Total_des_autorisations_d'engagement",
            "Total_des_credits_de_paiements",
            "Total_des_credits_de_paiement",
        ),
        "opened",
    ),
    **dict.fromkeys(
        (
            "Autorisations_consommees_nettes",
            "Autorisations_consommees",
            "Depenses_nettes_",
            "Depenses_nettes",
        ),
        "executed",
    ),
    **dict.fromkeys(
        (
            "Recyclage_d'AE",
            "Autorisations_consommees_brutes",
            "Depenses_constatees",
            "Retablissement_de_credits",
            "Retablissements_de_credits",
            f"Modifications_d'autorisations_d'engagement{_ASKED_IN_THE_LAW}(ouvertures)",
            f"Modifications_d'autorisations_d'engagement{_ASKED_IN_THE_LAW}(annulations)",
            f"Modifications_de_credits_de_paiement{_ASKED_IN_THE_LAW}(ouvertures)",
            f"Modifications_de_credits_de_paiement{_ASKED_IN_THE_LAW}(annulations)",
            "Modif_Ouvertures",
            "Modif_Annulations",
            "Autorisations_reportees_a_N+1",
            "Autorisations_reportees_a_N+1_",
            "Credits_reportes_a_N+1",
            "Credits_reportes_a_N+1_",
        ),
        None,
    ),
}
#: The columns that sum to `opened`: the stages from `voted` to `asymmetric_fungibility`, and
#: `Recyclage_d'AE`, which has no stage but is part of the opened AE of BACEA.
_OPENED_PARTS = {"voted", "amending_laws", "regulatory_moves", "asymmetric_fungibility"}
_RECYCLING = "Recyclage_d'AE"
_PROGRAMME = re.compile(r"^(\d{3})\s*-\s*")
_TITLE = re.compile(r"^Titre\s+(\d+)\b")


def is_title_row(programme: str, title: str) -> bool:
    """Tell a row of a programme and a title from a memo line.

    Args:
        programme: The cell of the column `Programme` (`<3 digits> - <label>`).
        title: The cell of the column `Libelle` (`Titre <number>` ...).

    Returns:
        `True` if the programme cell starts with a code and the title cell with `Titre`.
    """
    return bool(_PROGRAMME.match(programme) and _TITLE.match(title))


CHANGES = (
    "The annex budget files BACEA-Dev_AEN, BACEA-Dev_CPN, BAPOIA-Synt_AE and BAPOIA-Synt_CP "
    "give one row for each year, programme, title group, stage and credit type, for the part "
    "BA: Libelle gives the title group (title 2 gives T2, the other titles give other) and the "
    "columns give the stages. The two legislative columns of BACEA sum to amending_laws and "
    "the two regulatory columns to regulatory_moves. voted comes from the initial credits for "
    "2024 and 2025 only; those of 2023 are a check, because voted 2023 comes from the voted "
    "2023 records. Recyclage_d'AE and the columns of the gross spending, the carry-overs and "
    "the requests of the law give no stage, so in BACEA AE the stages from voted to "
    "asymmetric_fungibility do not add up to opened. The memo lines give no row. Amounts are "
    "as published."
)


@dataclass(frozen=True)
class Parsed:
    """The rows of one annex budget file and the `Libelle` of the memo lines that it skipped."""

    rows: pd.DataFrame
    labels: pd.DataFrame
    skipped: list[str]


def credit_of_file(path: Path) -> str:
    """Give the credit type (`AE` or `CP`) of an annex budget file from its name.

    Args:
        path: The file, for example `BACEA-Dev_AEN-2024.csv`.

    Returns:
        `AE` or `CP`.

    Raises:
        BudgetRowError: If the name is not one of the four files that this parser reads.
    """
    stem = re.sub(r"-\d{4}\.csv$", "", path.name)
    if stem not in CREDIT_OF_FILE:
        raise BudgetRowError(f"{path.name!r} is not an annex budget file that this parser reads")
    return CREDIT_OF_FILE[stem]


def read_file(path: Path, source: Source) -> tuple[pd.DataFrame, str]:
    """Read an annex budget file, after a check of the year in its name.

    Args:
        path: The file.
        source: The manifest entry; its year is the year of the rows.

    Returns:
        The cells as text, indexed by the line in the file where each row starts, and the credit
        type of the file.

    Raises:
        BudgetRowError: If the name is not that of an annex budget file or does not end with
            the year of the entry.
    """
    credit = credit_of_file(path)
    return read_annex(path, source), credit


def _title_rows(table: pd.DataFrame, source_id: str) -> tuple[pd.DataFrame, list[str]]:
    """Keep the rows of a programme and a title, and list the `Libelle` of the others.

    Raises:
        BudgetRowError: If `Programme` or `Libelle` is missing, a column is not in `STAGES`, or
            `voted`, `opened` or `executed` is not given by exactly one column.
    """
    for name in ("Programme", "Libelle"):
        if name not in table.columns:
            raise BudgetRowError(f"{source_id}: no column {name}")
    if unknown := sorted(set(table.columns) - {"Programme", "Libelle", *STAGES}):
        raise BudgetRowError(f"{source_id}: column not in the stage table: {unknown}")
    for stage in ("voted", "opened", "executed"):
        found = [c for c in table.columns if STAGES.get(c) == stage]
        if len(found) != 1:
            raise BudgetRowError(f"{source_id}: {len(found)} columns give {stage}, expected one")
    is_title = [
        is_title_row(programme, title)
        for programme, title in zip(table["Programme"], table["Libelle"], strict=True)
    ]
    kept = table[is_title]
    return kept, list(table.loc[[not flag for flag in is_title], "Libelle"])


def parse_ba(table: pd.DataFrame, *, credit: str, year: int, source_id: str) -> Parsed:
    """Turn the rows of an annex budget file into rows of the part `BA`.

    Only a row with a programme code and a title gives rows; the others are memo lines. The
    initial credits give `voted` from 2024 only.

    Args:
        table: The rows read by `read_file`.
        credit: `AE` or `CP`, the credit type of the file.
        year: The year of the manifest entry.
        source_id: The manifest id, named in the errors.

    Returns:
        The rows of `state_budget_lines`, the label frame (`mission_code` and `mission_label`
        null) and the `Libelle` of the skipped lines.

    Raises:
        BudgetRowError: If a column is not in `STAGES`, a programme code does not start with
            `6`, or a title is not one of the titles 1 to 7 (`Titre 0`, `Titre 8` and a number
            with two digits fail).
        AmountError: If an amount is not exact.
    """
    kept, skipped = _title_rows(table, source_id)
    codes = [_PROGRAMME.match(cell).group(1) for cell in kept["Programme"]]  # type: ignore[union-attr]
    columns = {
        column: (stage, credit)
        for column, stage in STAGES.items()
        if stage and column in kept.columns and (stage != "voted" or year >= VOTED_FROM)
    }
    frame = kept.assign(
        year=str(year),
        programme=codes,
        title=[_TITLE.match(cell).group(1) for cell in kept["Libelle"]],  # type: ignore[union-attr]
        programme_label=[_PROGRAMME.sub("", cell).strip() for cell in kept["Programme"]],
    )
    check_programmes(frame, "BA", source_id, row_name="line")
    rows, labels = map_budget_rows(
        frame,
        year=year,
        source_id=source_id,
        year_column="year",
        programme_column="programme",
        amount_columns=columns,
        part="BA",
        allowed_parts={"BA"},
        title_column="title",
        programme_label_column="programme_label",
        row_name="line",
    )
    return Parsed(rows, labels, skipped)


def initial_credits(table: pd.DataFrame, source_id: str) -> dict[str, Decimal]:
    """Sum the initial credits of a file, by title group (`T2` and `other`).

    The initial credits of 2023 are a check of voted 2023, not rows (the vote comes from the
    voted 2023 records).

    Args:
        table: The rows read by `read_file`.
        source_id: The manifest id, named in the errors.

    Returns:
        The sum for each title group.

    Raises:
        BudgetRowError: As `parse_ba`, for the columns.
        AmountError: If an amount is not exact.
    """
    kept, _ = _title_rows(table, source_id)
    (column,) = (c for c in kept.columns if STAGES.get(c) == "voted")
    totals = {"T2": Decimal(0), "other": Decimal(0)}
    for title, cell in zip(kept["Libelle"], kept[column], strict=True):
        group = "T2" if _TITLE.match(title).group(1) == "2" else "other"  # type: ignore[union-attr]
        totals[group] += parse_amount(cell) or Decimal(0)
    return totals


def check_opened(table: pd.DataFrame, source_id: str) -> Check:
    """Check that `opened` equals the sum of the columns between the initial credits and it.

    The columns are `voted`, `amending_laws`, `regulatory_moves` and `asymmetric_fungibility`
    and, in BACEA AE, `Recyclage_d'AE`. The tolerance is 0.50 euro for each non-empty cell
    summed.

    Args:
        table: The rows read by `read_file`.
        source_id: The manifest id, named in the errors.

    Returns:
        The number of title rows compared, the largest difference and the rows above the
        tolerance; no row is not comparable.

    Raises:
        BudgetRowError: As `parse_ba`, for the columns.
        AmountError: If an amount is not exact.
    """
    kept, _ = _title_rows(table, source_id)
    parts = [c for c in kept.columns if STAGES.get(c) in _OPENED_PARTS or c == _RECYCLING]
    (total,) = (c for c in kept.columns if STAGES.get(c) == "opened")
    different, largest = [], Decimal(0)
    for line in kept.index:
        cells = [parse_amount(kept[column][line]) for column in parts]
        summed = [amount for amount in cells if amount is not None]
        opened = parse_amount(kept[total][line]) or Decimal(0)
        gap = opened - sum(summed, Decimal(0))
        largest = max(largest, abs(gap))
        if abs(gap) > TOLERANCE_PER_CELL * len(summed):
            where = f"line {line}, {kept['Programme'][line]}, {kept['Libelle'][line]}"
            different.append(RowDifference(where, gap))
    return Check(len(kept), largest, different, [])
