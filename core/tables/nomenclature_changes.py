"""Write the docs page of the programme and mission changes from the table `nomenclature`.

The page compares each year with the year before and lists the labels and mission codes that the
build of `nomenclature` filled, took from a finance law or left null. A gap of a source names the
producer and the files; a gap that a rule of the project causes says so.
"""

from typing import cast

import pandas as pd

from core.tables.nomenclature import Nomenclature, normalise_label

TITLE = "# Programme and mission changes"
#: Why the files of a year give no mission code, for each year where none does.
NO_CODE_YEARS = {
    2010: "the execution datasets `execution-2010-*` and the voted datasets `voted-2011-*` (the "
    "columns of 2010) of the Direction du budget on data.economie.gouv.fr give a mission label "
    "or a ministry, and no mission code",
    2013: "the execution file `execution-2013` and the voted datasets `voted-2013-*` of the "
    "Direction du budget on data.economie.gouv.fr give a mission label and no code",
    2014: "the execution file `execution-2014` and the voted datasets `voted-2014-*` of the "
    "Direction du budget on data.economie.gouv.fr give a mission label and no code",
    2015: "the execution files `plr-2015-execution` (Ministères économiques et financiers, on "
    "data.gouv.fr only), the voted files `voted-2016` of the Direction du budget (the columns "
    "of 2015) and the bill files `plf-2015-bill` give a mission label and no code",
    2016: "the execution files `execution-2016` and the voted files `voted-2016` of the Direction "
    "du budget give a mission label and no code",
}
#: Why a programme of a year that has mission codes has none.
PARTIAL_YEARS = {
    2017: "the execution files `execution-2017` (Direction du budget, on data.gouv.fr) give a code "
    "for the programmes that they list; the programmes below are not in them, and the voted "
    "files `voted-2017` of the Direction du budget give a mission label and no code",
    2023: "the voted records `voted-2023-credits` (Direction du budget, on data.economie.gouv.fr) "
    "give a code for the programmes that they list; the programmes below are not in them, and "
    "the annex files `execution-2023` of the DGFiP give a mission label and no code",
}
NO_MISSION_NOTE = (
    "The only files of the year that list these programmes give a ministry, not a mission (the "
    "execution datasets `execution-2010-*` and `execution-2011-cas-ae` of the Direction du budget "
    "on data.economie.gouv.fr), so the mission label stays null; the family comes from "
    "`programme_families.csv`."
)
RULE_REASONS = {
    "no mission label": "the table has no mission label for the programme",
    "mission labels differ": "the mission label of the table and the one of the dataset differ",
}


class UnexplainedGapError(ValueError):
    """A gap of mission codes that no note of this module explains."""


def _codes(codes: pd.Series) -> str:
    return ", ".join(sorted(codes)) if len(codes) else "none"


def _moves(kept: pd.DataFrame, column: str, changed: pd.Series) -> str:
    """List the programmes of each change of a column, as `"before" to "after": 1, 2; ...`."""
    frame = kept[changed].reset_index()
    groups = frame.groupby([f"{column}_before", f"{column}_after"])["programme_code"]
    moves = []
    for names, codes in groups.apply(list).items():
        old, new = cast(tuple[str, str], names)
        moves.append(f'"{old}" to "{new}": {_codes(codes)}')
    return "; ".join(moves)


def _year_lines(table: pd.DataFrame, year: int) -> list[str]:
    """Give the lines of the programme changes between the year before and a year."""
    before = table[table["year"] == year - 1].set_index("programme_code")
    after = table[table["year"] == year].set_index("programme_code")
    kept = before.add_suffix("_before").join(after.add_suffix("_after"), how="inner")
    labels = kept[["mission_label_before", "mission_label_after"]]
    compared = labels.dropna().apply(lambda column: column.map(normalise_label))
    renamed = (compared["mission_label_before"] != compared["mission_label_after"]).reindex(
        kept.index, fill_value=False
    )
    changes = {
        "Change mission label": ("mission_label", renamed),
        "Change mission family": (
            "mission_family",
            kept["mission_family_before"] != kept["mission_family_after"],
        ),
        "Change budget part": (
            "budget_part",
            kept["budget_part_before"] != kept["budget_part_after"],
        ),
    }
    appear = after.index.difference(before.index).to_series()
    disappear = before.index.difference(after.index).to_series()
    lines = [f"- Appear ({len(appear)}): {_codes(appear)}"]
    lines += [f"- Disappear ({len(disappear)}): {_codes(disappear)}"]
    for kind, (column, changed) in changes.items():
        text = _moves(kept, column, changed) if changed.any() else "none"
        lines.append(f"- {kind} ({changed.sum()}): {text}")
    return lines


def _table(header: list[str], rows: list[list[str]]) -> list[str]:
    lines = ["| " + " | ".join(header) + " |", "| " + " | ".join("---" for _ in header) + " |"]
    return lines + ["| " + " | ".join(row) + " |" for row in rows] + [""]


def nomenclature_changes_page(nomenclature: Nomenclature) -> str:
    """Give the Markdown text of the page of the programme and mission changes.

    Args:
        nomenclature: The table and the lists of `build_nomenclature`.

    Returns:
        The page. For each year after the first it lists the programme codes that appear, that
        disappear, that change mission label (compared as the build compares them; a programme
        with no mission label in one of the two years is not compared), that change
        `mission_family` and that change budget part. Then it lists the labels and codes that the
        build filled, took from a finance law or left null, with the source of each gap.

    Raises:
        UnexplainedGapError: If a year has a gap of mission codes that the notes of this module
            do not explain, because a guess would put a wrong statement on the page.
    """
    table = nomenclature.table
    years = sorted(table["year"].unique())
    out = [
        TITLE,
        "",
        "Written by `uv run python -m core nomenclature-page` from the table `nomenclature` and "
        "the lists of its build ([State budget model](state_budget_model.md), rule 1). Each year "
        "is compared with the year before. Mission labels are compared with case, spaces and "
        "apostrophes made uniform; a programme with no mission label in one of the two years is "
        "not compared. A programme that moves to another budget part is a change too.",
        "",
        "## Changes between two years",
        "",
    ]
    for year in years[1:]:
        out += [f"### {year}", "", *_year_lines(table, year), ""]
    out += _bill_only_section(nomenclature)
    out += ["## Programme labels", ""]
    filled = nomenclature.filled_labels.groupby(["year", "from_year"], as_index=False)
    out += [
        "Filled from a later year (the voted amounts of 2010 and 2015 use the programmes of the "
        "next year):",
        "",
        *_table(
            ["Year", "Year that gave the label", "Programmes"],
            [[str(y), str(f), _codes(g["programme_code"])] for (y, f), g in filled],
        ),
    ]
    from_laws = nomenclature.law_labels.groupby(["year", "source_id", "reference"], as_index=False)
    out += [
        "Taken from the finance law of the year, because no file of the year gives them (nor a "
        "file of 2016 for 2015); the place is the état and the page of the text adopted:",
        "",
        *_table(
            ["Year", "Programmes", "Law", "Place"],
            [
                [str(y), _codes(g["programme_code"]), f"`{s}`", str(place)]
                for (y, s, place), g in from_laws
            ],
        ),
        "Kept in full where a file cuts a label (the longer label wins):",
        "",
        *_table(
            ["Year", "Programme", "Column", "File"],
            [
                [str(r.year), str(r.programme_code), str(r.column), str(r.source_id)]
                for r in nomenclature.longer_labels.itertuples()
            ],
        ),
    ]
    out += _mission_sections(nomenclature)
    return "\n".join(out)


def _bill_only_section(nomenclature: Nomenclature) -> list[str]:
    only = nomenclature.bill_only.groupby(["year", "source_id"], as_index=False)
    return [
        "## Programmes that only a bill gives",
        "",
        "No file of the finance law or of the execution of the year has these programmes: the "
        "bill of the year gives them, with their labels and mission code, so a reader should "
        "not take them for programmes of the law. A bill changes no label, code or budget part "
        "of another programme.",
        "",
        *_table(
            ["Year", "Programmes", "Bill"],
            [[str(y), _codes(g["programme_code"]), f"`{s}`"] for (y, s), g in only],
        ),
    ]


def _mission_sections(nomenclature: Nomenclature) -> list[str]:
    table = nomenclature.table
    bills = nomenclature.bill_labels.groupby(["year", "source_id"], as_index=False)
    out = [
        "## Mission labels",
        "",
        "The mission labels of 2010 are those of the columns of 2010 of the voted 2011 files, "
        "because the execution datasets of 2010 give a ministry, not a mission.",
        "",
        "Taken from a bill, where no file of the year gives them:",
        "",
        *_table(
            ["Year", "Programmes", "Bill"],
            [[str(y), _codes(g["programme_code"]), f"`{s}`"] for (y, s), g in bills],
        ),
    ]
    no_label = table[table["mission_label"].isna()].groupby("year")["programme_code"].apply(_codes)
    out += ["Programmes with no mission label:", ""]
    out += [f"- {year}: {codes}" for year, codes in no_label.items()]
    out += ["", NO_MISSION_NOTE, "", "## Mission codes", ""]
    datasets = nomenclature.dataset_codes.groupby("year")["source_id"].agg(lambda s: s.iloc[0])
    out += [
        f"The mission codes of {', '.join(map(str, datasets.index))} come from the nomenclature "
        "datasets of the Direction du budget on data.economie.gouv.fr (the lists of the finance "
        "laws of 2011 and 2012, and the bills of 2024 and 2025): "
        + ", ".join(f"{year} from `{source}`" for year, source in datasets.items())
        + ". The project takes a code only where the mission label of the dataset equals the "
        "mission label of the table.",
        "",
    ]
    empty = table.groupby("year")["mission_code"].apply(lambda s: s.isna().all())
    out += ["Years with no mission code:", ""]
    for year in empty[empty].index:
        if year not in NO_CODE_YEARS:
            codes = _codes(table.loc[table["year"] == year, "programme_code"])
            raise UnexplainedGapError(f"no note explains that {year} has no mission code: {codes}")
        out += [f"- {year}: {NO_CODE_YEARS[year]}."]
    partial = table[table["mission_code"].isna() & ~table["year"].isin(empty[empty].index)]
    partial = partial[~partial["year"].isin(datasets.index)]
    out += ["", "Programmes with no mission code in a year that has codes:", ""]
    for year, codes in partial.groupby("year")["programme_code"].apply(_codes).items():
        if year not in PARTIAL_YEARS:
            raise UnexplainedGapError(f"no note explains the null mission codes of {year}: {codes}")
        out += [f"- {year}: {codes}. Gap of the source: {PARTIAL_YEARS[year]}."]
    left = nomenclature.codes_left_null
    out += ["", "Programmes of a year that a dataset covers, left with no mission code:", ""]
    for (year, reason), group in left.groupby(["year", "reason"]):
        if reason == "not in the dataset":
            why = f"gap of the source: `{datasets[cast(int, year)]}` does not give the programme"
        else:
            if reason not in RULE_REASONS:
                raise UnexplainedGapError(
                    f"no note explains the reason {reason!r} of {year}: "
                    f"{_codes(group['programme_code'])}"
                )
            why = f"rule of the project: {RULE_REASONS[str(reason)]}, so the code is not taken"
        out += [f"- {year}: {_codes(group['programme_code'])}; {why}."]
    return [*out, ""]
