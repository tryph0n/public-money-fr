"""Parser of the bill (PLF) records of 2024 and 2025.

The datasets of the bills of 2024 and 2025 on data.economie.gouv.fr give one record for each
programme, action, sub-action and spending category of the four budget parts, with the bill in
`ae_plf` and `cp_plf`, the budget part in `type_mission`, the title code in `code_titre`, the
programme label and the mission code and label. The records have no year field, so the year
comes from the manifest entry. The fields `ae_prev_fdc_adp` and `cp_prev_fdc_adp` are forecasts
of attached funds, not credits of the bill, so they are not read.

The label frame gives the programmes that no other file of the year gives to `nomenclature`, and
the mission codes of 2024 and 2025, which the files of the finance law and of the execution of
these years do not give.
"""

from pathlib import Path

import pandas as pd

from core.parse.budget_rows import budget_part_of_value, map_budget_rows, non_empty_amount_cells
from core.parse.pivot import expected_year
from core.parse.records import read_records
from core.sources.manifest import Source

PART_FIELD = "type_mission"
PROGRAMME_FIELD = "programme"
AMOUNTS = {"ae_plf": ("bill", "AE"), "cp_plf": ("bill", "CP")}
#: The column that the parser adds with the year of the manifest entry.
YEAR_COLUMN = "year"
#: The dataset of each source on data.economie.gouv.fr.
DATASETS = {
    "plf-2024-bill": "plf-2024-depenses-2024-selon-nomenclatures-destination-et-nature",
    "plf-2025-bill": (
        "plf25-depenses-2025-du-bg-et-des-ba-selon-nomenclatures-destination-et-nature"
    ),
}
#: The date of the last update of the bill of 2024 (`last_update` of its manifest entry), which
#: the reuse of a dataset with no licence must name.
LAST_UPDATE_2024 = "3 October 2023"
_COLUMNS_NOTE = (
    "The records give one record for each programme, action, sub-action and spending category "
    "of the four budget parts. ae_plf and cp_plf give the stage bill, in AE and in CP; records "
    "are summed to year, part, programme, title group and credit type. type_mission gives the "
    "budget part, and code_titre gives the title group (2 gives T2, the other titles give "
    "other). Project choice: the fields ae_prev_fdc_adp and cp_prev_fdc_adp are not loaded, "
    "because they are forecasts of attached funds (fonds de concours and attributions de "
    "produits), not credits of the bill. Project choice: the stage amendments stays empty, "
    "because no file gives it and a difference between the vote and the bill is not a figure "
    "of the producer. Source limit (Direction du budget, dataset {dataset}): it has no record "
    "for the programmes {programmes}, which have a vote in {year}, so these programmes have no "
    "bill; no row of 0 is added from another file, because each year and part has one source. "
    "Amounts are as published; their sums equal the totals of the bill (articles {articles})."
)
#: The change note of each source.
CHANGES = {
    "plf-2024-bill": " ".join(
        (
            _COLUMNS_NOTE.format(
                dataset=DATASETS["plf-2024-bill"],
                programmes="367, 834 and 877",
                year=2024,
                articles="35, 36 and 37",
            ),
            "Basis of the reuse: the producer states no licence for this dataset; the reuse of "
            "its amounts, as of its labels and codes, rests on articles L321-1 and L322-1 of the "
            "code des relations entre le public et l'administration, which apply to the whole "
            "dataset, so the source (Direction du budget, dataset "
            f"{DATASETS['plf-2024-bill']} on data.economie.gouv.fr) and the date of its last "
            f"update ({LAST_UPDATE_2024}) are named, and the meaning is not distorted.",
        )
    ),
    "plf-2025-bill": _COLUMNS_NOTE.format(
        dataset=DATASETS["plf-2025-bill"],
        programmes="367, 385, 834, 841 to 845 and 847",
        year=2025,
        articles="42, 43 and 44",
    ),
}


def _read(path: Path, source: Source) -> pd.DataFrame:
    """Read the records, numbered from 1 as in the errors of `read_records`."""
    records = read_records(path, source.id, amount_fields=AMOUNTS, code_fields=(PROGRAMME_FIELD,))
    return records.set_axis(pd.RangeIndex(1, len(records) + 1))


def parse_bill_records(path: Path, source: Source) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Parse the records of the bill of 2024 or 2025.

    Args:
        path: The `records.json` file written by the fetcher.
        source: The manifest entry; its year is the year of the rows.

    Returns:
        The rows of `state_budget_lines`, of the stage `bill` only, and the label frame, which
        has the programme label and the mission code and label of each programme.

    Raises:
        RecordsError: If an amount is a text that is not an exact amount, or a number has an
            exponent (the message names the record and the field).
        BudgetRowError: If a field is missing (the message names it), or a record has a
            programme that is not a whole number of three digits, an unknown budget part or
            title, an amount that is not a number, or a programme with two labels (the message
            names the record).
    """
    year = expected_year(source)
    return map_budget_rows(
        _read(path, source).assign(**{YEAR_COLUMN: str(year)}),
        year=year,
        source_id=source.id,
        year_column=YEAR_COLUMN,
        programme_column=PROGRAMME_FIELD,
        amount_columns=AMOUNTS,
        part_column=PART_FIELD,
        title_column="code_titre",
        category_column="categorie",
        programme_label_column="libelle_programme",
        mission_code_column="code_mission",
        mission_label_column="mission",
        row_name="record",
    )


def non_empty_cells(path: Path, source: Source) -> pd.DataFrame:
    """List the non-empty bill amounts of the records, one row for each, with the part and credit.

    Args:
        path: The `records.json` file.
        source: The manifest entry.

    Returns:
        A frame with the columns `budget_part` and `credit_type`.
    """
    records = _read(path, source)
    parts = records[PART_FIELD].map(budget_part_of_value)
    return non_empty_amount_cells(
        records.astype(dict.fromkeys(AMOUNTS, "string")),
        parts,
        [(field, credit) for field, (_, credit) in AMOUNTS.items()],
    )
