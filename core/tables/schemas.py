"""One pandera schema for each shared table (version 1).

The columns, types and allowed values come from the "Shared tables" section of the
architecture plan. Every column has a description, and an amount column states its unit
there. A schema is strict: a column that the table does not define is an error. Codes are
strings kept as published, never numbers, and `year` is `int16`. The module also holds the
schema of the label frame that the State budget parsers return, which is not published.
"""

from collections.abc import Callable
from typing import Any

import pandas as pd
import pandera.pandas as pa
from pandera.engines import pandas_engine

#: The four budget parts. Every table with a budget part allows these only.
BUDGET_PARTS = ("BG", "BA", "CAS", "CCF")
UNITS = ("eur", "pct_gdp", "pct")
#: The sectors of `macro_fr`: general government (ESA 2010 code S13), central government, local
#: government, social security funds, and the State and the ODAC (organismes divers
#: d'administration centrale) alone, which have no ESA 2010 code.
SECTORS = ("S13", "S1311", "S1313", "S1314", "state", "odac")
#: The stages that each table with a budget part allows.
BUDGET_STAGES = (
    "bill",
    "amendments",
    "voted",
    "amending_laws",
    "carried_over",
    "regulatory_moves",
    "funds_attached",
    "asymmetric_fungibility",
    "opened",
    "executed",
)
REVENUE_STAGES = ("voted", "amending_laws", "collected", "collected_gross")
EMPLOYMENT_STAGES = ("bill", "amendments", "voted", "executed")


def text(
    description: str,
    *,
    nullable: bool = False,
    allowed: tuple[str, ...] = (),
    pattern: str | None = None,
) -> pa.Column:
    checks = []
    if allowed:
        checks.append(pa.Check.isin(list(allowed)))
    if pattern is not None:
        checks.append(pa.Check.str_matches(rf"^{pattern}\Z"))
    return pa.Column("string", checks or None, nullable=nullable, description=description)


def _year(description: str = "Year.") -> pa.Column:
    return pa.Column("int16", description=description)


def _small_int(description: str, *, nullable: bool = False, low: int, high: int) -> pa.Column:
    dtype = "Int8" if nullable else "int8"
    return pa.Column(
        dtype,
        pa.Check.in_range(low, high),
        nullable=nullable,
        description=description,
    )


def _amount(description: str, *, nullable: bool = False) -> pa.Column:
    return pa.Column("float64", nullable=nullable, description=description)


def euros_amount(description: str, *, nullable: bool = False) -> pa.Column:
    return pa.Column(pandas_engine.Decimal(18, 2), nullable=nullable, description=description)


def _source_id() -> pa.Column:
    return text("Manifest id of the source file of the row.")


#: Key of the pandera metadata of a column that `value_source` built: the columns it covers.
_COVERS = "covers"


def value_source(description: str, covers: tuple[str, ...], *, nullable: bool = False) -> pa.Column:
    """Build a column that names the source of some columns of the row, not of the whole row.

    Args:
        description: What the column names; the covered columns are added to it.
        covers: The columns whose value comes from the source that this column names.
        nullable: Whether a row can name no source, because the value is null or comes from no
            source of the manifest.

    Returns:
        The column, of manifest ids. `source_columns` reads what it covers.
    """
    column = text(f"{description} Covers: {', '.join(covers)}.", nullable=nullable)
    column.metadata = {_COVERS: covers}
    return column


def source_columns(schema: pa.DataFrameSchema) -> dict[str, tuple[str, ...]]:
    """Return the columns of a table that name a source, each with the columns that it covers.

    Args:
        schema: The schema of the table.

    Returns:
        A mapping from each source column to the columns that it covers. `value_source` declares
        them; `source_id`, which names the source of the row, covers each column that no other
        source column covers. Empty for a table that names no source.
    """
    declared = {
        name: tuple(column.metadata[_COVERS])
        for name, column in schema.columns.items()
        if column.metadata and _COVERS in column.metadata
    }
    if "source_id" not in schema.columns:
        return declared
    apart = {"source_id", *declared, *(name for covers in declared.values() for name in covers)}
    return {"source_id": tuple(name for name in schema.columns if name not in apart)} | declared


def check_allowed_values(check: pa.Check) -> list[Any] | None:
    """Return the values of an `isin` check, or None for any other check."""
    values = (check.statistics or {}).get("allowed_values")
    return None if values is None else list(values)


def frame_check(
    name: str, columns: tuple[str, ...], rule: Callable[[pd.DataFrame], Any]
) -> pa.Check:
    """Build a rule of the whole frame and record the columns that it reads.

    Args:
        name: Name of the rule; the error message shows it.
        columns: The columns that the rule reads.
        rule: Function of the frame that gives a boolean or a boolean series.

    Returns:
        The rule, to pass in the `checks` of a pandera schema. The columns stay on the rule,
        so two schemas can use one rule name without sharing columns.
    """
    check = pa.Check(rule, name=name)
    check.columns = columns  # type: ignore[attr-defined]
    return check


def frame_check_columns(check: pa.Check) -> tuple[str, ...] | None:
    """Return the columns that a rule built by `frame_check` reads, or None for another rule."""
    columns: tuple[str, ...] | None = getattr(check, "columns", None)
    return columns


def _null_together(value: str, source: str) -> pa.Check:
    """Build the rule that a value and the column that names its source are null together."""
    return frame_check(
        f"{source}_null_only_when_{value}_is_null",
        (value, source),
        lambda frame: frame[value].isna() == frame[source].isna(),
    )


def _schema(
    name: str,
    columns: dict[str, pa.Column],
    *,
    strict: bool = True,
    checks: list[pa.Check] | None = None,
) -> pa.DataFrameSchema:
    return pa.DataFrameSchema(columns, checks=checks, strict=strict, name=name)


_BUDGET_PART = "Budget part: BG, BA, CAS or CCF."
_PROGRAMME = "Programme code, three digits, kept as published."
PROGRAMME_CODE_PATTERN = r"[0-9]{3}"
MISSION_CODE_PATTERN = r"[A-Z]{2}"
LINE_CODE_PATTERN = r"[0-9]+"
_EUROS = "Amount in euros (not thousands or billions); may be negative."

STATE_BUDGET_LINES = _schema(
    "state_budget_lines",
    {
        "year": _year(),
        "budget_part": text(_BUDGET_PART, allowed=BUDGET_PARTS),
        "programme_code": text(_PROGRAMME, pattern=PROGRAMME_CODE_PATTERN),
        "title_group": text(
            "Title group: T2 (title 2, staff), other (titles 1 and 3 to 7), or unsplit.",
            allowed=("T2", "other", "unsplit"),
        ),
        "stage": text(
            "Budget stage of the amount.",
            allowed=BUDGET_STAGES,
        ),
        "credit_type": text(
            "Credit type: AE (autorisations d'engagement) or CP (credits de paiement).",
            allowed=("AE", "CP"),
        ),
        "basis": text(
            "Basis of the figure: budget or pdf_extraction.",
            allowed=("budget", "pdf_extraction"),
        ),
        "amount_eur": euros_amount(_EUROS),
        "source_id": _source_id(),
    },
    checks=[
        frame_check(
            "one_basis_for_each_year_and_stage",
            ("year", "stage", "basis"),
            lambda frame: frame.groupby(["year", "stage"])["basis"].nunique().le(1).all(),
        )
    ],
)

NOMENCLATURE = _schema(
    "nomenclature",
    {
        "year": _year(),
        "programme_code": text(_PROGRAMME, pattern=PROGRAMME_CODE_PATTERN),
        "budget_part": text(_BUDGET_PART, allowed=BUDGET_PARTS),
        "programme_label": text(
            "Programme label as published that year. In 2010 and 2015, whose voted amounts "
            "come from the files of the next year, a programme that no file of the year labels "
            "takes the label of a file of the next year, if one gives it."
        ),
        "mission_code": text(
            "Mission code, two letters as published; "
            "from the files of the year, or from the nomenclature datasets for "
            "2011, 2012, 2024 and 2025; "
            "null where neither gives it, or where the dataset gives a code but the table has "
            "no mission label or a different one.",
            nullable=True,
            pattern=MISSION_CODE_PATTERN,
        ),
        "mission_label": text(
            "Mission label as published that year; null where the source gives no mission.",
            nullable=True,
        ),
        "mission_family": text("Stable mission grouping, from the two reviewed family files."),
        "source_id": text(
            "Manifest id of the source of the row: the file whose budget rows give the programme "
            "and its budget part that year (an execution file first, a bill last)."
        ),
        "programme_label_source_id": value_source(
            "Manifest id of the source of the programme label.", ("programme_label",)
        ),
        "mission_label_source_id": value_source(
            "Manifest id of the source of the mission label, from which the project sets the "
            "family; null where the mission label is null: the family then comes from the "
            "settlement law that a reviewed file of the project names.",
            ("mission_label", "mission_family"),
            nullable=True,
        ),
        "mission_code_source_id": value_source(
            "Manifest id of the source of the mission code; null where the code is null.",
            ("mission_code",),
            nullable=True,
        ),
    },
    checks=[
        _null_together("mission_label", "mission_label_source_id"),
        _null_together("mission_code", "mission_code_source_id"),
    ],
)

#: Labels that a State budget parser returns next to its rows (docs page "State budget
#: model", rule 1). It is not a published table, so it is not in `SCHEMAS`: the nomenclature
#: builder merges the frames of a year into `nomenclature` (issue #27, Nomenclature table and
#: mission families). Check a frame with
#: `validate_table(frame, "label_frame", schema=LABEL_FRAME, key=LABEL_FRAME_KEY)`.
LABEL_FRAME = _schema(
    "label_frame",
    {
        "year": _year("Year of the amounts, as in the budget rows."),
        "budget_part": text(_BUDGET_PART, allowed=BUDGET_PARTS),
        "programme_code": text(_PROGRAMME, pattern=PROGRAMME_CODE_PATTERN),
        "programme_label": text(
            "Programme label as published, spaces around it removed; null where the file "
            "gives no programme label.",
            nullable=True,
            pattern=r"\S(?:[\s\S]*\S)?",
        ),
        "mission_code": text(
            "Mission code, two letters as published; null where the file gives none. "
            "Never read from a label.",
            nullable=True,
            pattern=MISSION_CODE_PATTERN,
        ),
        "mission_label": text(
            "Mission label as published; null where the file gives no mission.", nullable=True
        ),
        "source_id": _source_id(),
    },
)
#: One row per year, programme and source file.
LABEL_FRAME_KEY = ("year", "programme_code", "source_id")

STATE_REVENUE_LINES = _schema(
    "state_revenue_lines",
    {
        "year": _year(),
        "budget_part": text(_BUDGET_PART, allowed=BUDGET_PARTS),
        "hierarchy_level": _small_int(
            "Hierarchy level of the line as published; null where the file has no level.",
            nullable=True,
            low=0,
            high=127,
        ),
        "line_label": text("Label of the line, surrounding spaces removed."),
        "line_code": text(
            "Digits before the first ' - ' of the label; null when the label has none.",
            nullable=True,
            pattern=LINE_CODE_PATTERN,
        ),
        "category": text("Category as published."),
        "stage": text(
            "Revenue stage of the amount: voted, amending_laws, collected (same concept as the "
            "voted line, net of refunds and tax reliefs) or collected_gross (collected before "
            "the refunds and tax reliefs of the State are deducted).",
            allowed=REVENUE_STAGES,
        ),
        "amount_eur": euros_amount(_EUROS),
        "source_id": _source_id(),
    },
)

STATE_EMPLOYMENT = _schema(
    "state_employment",
    {
        "year": _year(),
        "budget_part": text(_BUDGET_PART, allowed=BUDGET_PARTS),
        "programme_code": text(_PROGRAMME, pattern=PROGRAMME_CODE_PATTERN),
        "stage": text("Stage of the figure.", allowed=EMPLOYMENT_STAGES),
        "fte": _amount("ETPT, full-time equivalent worked over the year."),
        "source_id": _source_id(),
    },
)

STATE_MONTHLY = _schema(
    "state_monthly",
    {
        "year": _year(),
        "month": _small_int("Month, 1 to 12.", low=1, high=12),
        "hierarchy_level": _small_int(
            "Hierarchy level as published (0 to 4, from the first level column); a sum uses one "
            "level only.",
            low=0,
            high=127,
        ),
        "category": text("Category as published, with the extra spaces removed."),
        "sub_category": text(
            "Sub-category as published, with the extra spaces removed.", nullable=True
        ),
        "line_label": text("Line label as published, with the extra spaces removed."),
        "amount_eur": euros_amount(
            "Amount in euros (not thousands or billions), cumulative from January: the amount "
            "of December is the total of the year; may be negative."
        ),
        "source_id": _source_id(),
    },
)

LEGISLATIVE_TEXTS = _schema(
    "legislative_texts",
    {
        "year": _year("Year of the budget."),
        "legislative_text": text(
            "Text as published: LFI (the initial finance law of the year), Dernière LFR/LFG (the "
            "last amending finance law or end-of-year finance law of the year, which gives only 8 "
            "lines) or Exécution (the execution of the year, which is not a text).",
            allowed=("LFI", "Dernière LFR/LFG", "Exécution"),
        ),
        "hierarchy_level": _small_int(
            "Hierarchy level as published (0 to 4, from the first level column). The level of a "
            "line can differ from one text to another and from state_monthly, so a sum adds "
            "lines of one text and one level only.",
            low=0,
            high=127,
        ),
        "category": text("Category as published, with the extra spaces removed."),
        "sub_category": text("Sub-category as published, with the extra spaces removed."),
        "line_label": text("Line label as published, with the extra spaces removed."),
        "amount_eur": euros_amount(
            "Amount in euros (not thousands or billions) for the whole year, as published and "
            "rounded to the cent; may be negative. A line with no value for a text and a year "
            "has no row."
        ),
        "source_id": _source_id(),
    },
)

STATE_BALANCE_SHEET = _schema(
    "state_balance_sheet",
    {
        "year": _year(),
        "statement": text(
            "Statement: balance_sheet or income_statement.",
            allowed=("balance_sheet", "income_statement"),
        ),
        "section": text(
            "Part of the statement that the line belongs to: assets, liabilities or "
            "net_position for the balance sheet; for the income statement, the label of the "
            "group of the line, null for a line that the producer gives with no group.",
            nullable=True,
        ),
        "line_label": text("Line label as published, with the extra spaces removed."),
        "amount_eur": euros_amount(_EUROS),
        "source_id": _source_id(),
    },
)

PERFORMANCE_INDICATORS = _schema(
    "performance_indicators",
    {
        "year": _year("Year of the target and the result."),
        "mission_label": text("Mission label as published."),
        "programme_code": text(
            "Programme code, three digits; null for indicators with no programme code.",
            nullable=True,
            pattern=PROGRAMME_CODE_PATTERN,
        ),
        "indicator_code": text("Indicator code as published."),
        "indicator_label": text("Indicator label as published."),
        "sub_indicator_code": text("Sub-indicator code as published.", nullable=True),
        "sub_indicator_label": text("Sub-indicator label as published.", nullable=True),
        "unit": text("Unit of the indicator as published (%, per mille, ...)."),
        "target_kind": text(
            "Kind of target: numeric, qualitative or none.",
            allowed=("numeric", "qualitative", "none"),
        ),
        "target_value": _amount(
            "Target, in the unit of the `unit` column; filled when target_kind is numeric.",
            nullable=True,
        ),
        "target_text": text(
            "Published text of the target when target_kind is qualitative.", nullable=True
        ),
        "result_value": _amount(
            "Result, in the unit of the `unit` column; null when the result is not a number.",
            nullable=True,
        ),
        "reported_attainment": text(
            "Attainment of the target as published, never recomputed.", nullable=True
        ),
        "source_id": _source_id(),
    },
    checks=[
        frame_check(
            "target_value_filled_when_target_kind_is_numeric",
            ("target_kind", "target_value"),
            lambda frame: (frame["target_kind"] != "numeric") | frame["target_value"].notna(),
        ),
        frame_check(
            "target_value_null_when_target_kind_is_none",
            ("target_kind", "target_value"),
            lambda frame: (frame["target_kind"] != "none") | frame["target_value"].isna(),
        ),
        frame_check(
            "target_text_filled_when_target_kind_is_qualitative",
            ("target_kind", "target_text"),
            lambda frame: (frame["target_kind"] != "qualitative") | frame["target_text"].notna(),
        ),
    ],
)

MACRO_FR = _schema(
    "macro_fr",
    {
        "year": _year(),
        "month": _small_int(
            "Month, 1 to 12 for monthly series; null for yearly series.",
            nullable=True,
            low=1,
            high=12,
        ),
        "indicator": text("Project name of the series."),
        "sector": text(
            "Sector: S13 and its ESA 2010 sub-sectors, state, odac (organismes divers "
            "d'administration centrale), or null for a series of no sector.",
            nullable=True,
            allowed=SECTORS,
        ),
        "value": _amount("Value, in the unit of the `unit` column."),
        "unit": text(
            "Unit of value: eur (euros, not billions), pct_gdp (per cent of GDP), pct (per cent).",
            allowed=UNITS,
        ),
        "is_forecast": pa.Column("bool", description="True for years after the last closed year."),
        "source_id": _source_id(),
    },
)

FISCAL_COMMITMENTS = _schema(
    "fiscal_commitments",
    {
        "commitment_type": text(
            "Type of commitment: stability_programme, programming_law, medium_term_plan "
            "(a medium-term fiscal-structural plan of the EU framework of 2024 and its annual "
            "progress reports, which replace the stability programmes and are not stability "
            "programmes), or finance_law (an initial finance law, which votes the balance of "
            "the year in its article liminaire; it is the voted budget, not a plan of several "
            "years).",
            allowed=(
                "stability_programme",
                "programming_law",
                "medium_term_plan",
                "finance_law",
            ),
        ),
        "document": text(
            "Title of the document or law as published; for the rows of a file that gives no "
            "title for each programme, one text that names the file and its producer, the same "
            "on every row of the file."
        ),
        "document_date": pa.Column(
            pa.Date,
            description="Date of the document or law; first day of the month if only a month.",
        ),
        "reference": text(
            "Article of the law, or page of the PDF file (counted from 1, not the printed "
            "number) and table of the document, for a hand-entered value; null for rows read "
            "from a file.",
            nullable=True,
        ),
        "entry_method": text("How the row was entered: file or hand.", allowed=("file", "hand")),
        "target_year": _year("Target year."),
        "indicator": text("Variable name of the indicator."),
        "value": _amount("Value, in the unit of the `unit` column (billions stored as euros)."),
        "unit": text("Unit of value: eur, pct_gdp or pct.", allowed=UNITS),
        "source_id": _source_id(),
    },
    checks=[
        frame_check(
            "reference_filled_when_entry_method_is_hand",
            ("entry_method", "reference"),
            lambda frame: (frame["entry_method"] != "hand") | frame["reference"].notna(),
        ),
        frame_check(
            "reference_null_when_entry_method_is_file",
            ("entry_method", "reference"),
            lambda frame: (frame["entry_method"] != "file") | frame["reference"].isna(),
        ),
    ],
)

#: For each table, the columns of its key. A null counts as one key value.
KEYS: dict[str, tuple[str, ...]] = {
    "state_budget_lines": (
        "year",
        "budget_part",
        "programme_code",
        "title_group",
        "stage",
        "credit_type",
    ),
    "nomenclature": ("year", "programme_code"),
    "state_revenue_lines": ("year", "budget_part", "hierarchy_level", "line_label", "stage"),
    "state_employment": ("year", "programme_code", "stage"),
    "state_monthly": ("year", "month", "category", "sub_category", "line_label"),
    "legislative_texts": ("year", "legislative_text", "line_label"),
    "state_balance_sheet": ("year", "statement", "section", "line_label"),
    "performance_indicators": (
        "year",
        "programme_code",
        "indicator_code",
        "sub_indicator_code",
    ),
    "macro_fr": ("year", "month", "indicator", "sector", "unit", "source_id"),
    "fiscal_commitments": ("document", "document_date", "target_year", "indicator"),
}

SCHEMAS: dict[str, pa.DataFrameSchema] = {
    schema.name: schema
    for schema in (
        STATE_BUDGET_LINES,
        NOMENCLATURE,
        STATE_REVENUE_LINES,
        STATE_EMPLOYMENT,
        STATE_MONTHLY,
        LEGISLATIVE_TEXTS,
        STATE_BALANCE_SHEET,
        PERFORMANCE_INDICATORS,
        MACRO_FR,
        FISCAL_COMMITMENTS,
    )
    if schema.name is not None
}
