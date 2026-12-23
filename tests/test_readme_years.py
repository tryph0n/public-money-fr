import csv
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
README = ROOT / "README.md"
ROWS_BY_STAGE = ROOT / "docs" / "coverage" / "rows_by_stage.csv"
HEADER = "| Table | One row | Years, and years of each stage |"
YEAR_RANGE = re.compile(r"(\d{4})(?: to (\d{4}))?")


def parse_years(text: str) -> set[int]:
    """Read the years of a README phrase such as "2011 to 2014, 2016 and 2021 to 2023"."""
    years: set[int] = set()
    for first, last in YEAR_RANGE.findall(text):
        years.update(range(int(first), int(last or first) + 1))
    return years


def parse_readme_years(readme: str) -> dict[str, tuple[set[int], dict[str, set[int]]]]:
    """Map each table of the README years table to its years and the years of each stage."""
    lines = readme.splitlines()
    start = lines.index(HEADER) + 2
    tables = {}
    for line in lines[start:]:
        if not line.startswith("|"):
            break
        name, _, cell = (part.strip() for part in line.strip("|").split("|", 2))
        table = name.strip("`")
        head, _, rest = cell.partition(":")
        stages: dict[str, set[int]] = {}
        for segment in rest.split(";"):
            years = parse_years(re.sub(r"\([^)]*\)|`[^`]*`", " ", segment))
            for stage in re.findall(r"`([^`]+)`", segment):
                stages[stage] = years
        tables[table] = (parse_years(head), stages)
    return tables


def csv_years(text: str) -> dict[str, dict[str, set[int]]]:
    """Map each table and stage of the coverage file to its years with a row in any budget part."""
    result: dict[str, dict[str, set[int]]] = {}
    for row in csv.DictReader(text.splitlines()):
        years = {int(key) for key, value in row.items() if key.isdigit() and int(value) > 0}
        result.setdefault(row["table"], {}).setdefault(row["stage"], set()).update(years)
    return result


def compare(readme: str, coverage: str) -> list[str]:
    """List each difference between the README years table and the coverage file."""
    documented = parse_readme_years(readme)
    problems = []
    for table, stages in csv_years(coverage).items():
        if table not in documented:
            problems.append(f"{table}: in the coverage file, not in the README years table")
            continue
        table_years, readme_stages = documented[table]
        for stage, years in stages.items():
            if stage not in readme_stages:
                problems.append(f"{table}, {stage}: the README does not name this stage")
            elif readme_stages[stage] != years:
                problems.append(
                    f"{table}, {stage}: README gives {sorted(readme_stages[stage])}, "
                    f"coverage file gives {sorted(years)}"
                )
        for stage in readme_stages.keys() - stages.keys():
            problems.append(
                f"{table}, {stage}: the README names a stage that the coverage file lacks"
            )
        union = set().union(*stages.values())
        if table_years != union:
            problems.append(
                f"{table}: README gives the years {sorted(table_years)}, "
                f"the stages of the coverage file give {sorted(union)}"
            )
    return problems


COVERAGE = """\
table,stage,budget_part,2010,2011,2012
lines,bill,BG,0,1,1
lines,bill,BA,0,0,2
lines,voted,BG,3,3,0
"""


def readme(cell: str) -> str:
    return (
        f"{HEADER}\n| --- | --- | --- |\n| `lines` | one | {cell} |\n"
        "| `nomenclature` | one | 2010: `bill` 2010 | with a pipe |\n"
    )


def test_years_parse_ranges_and_lists_alike():
    assert (
        parse_years("2011 to 2014, 2016, 2017 and 2021 to 2022")
        == parse_years("2011 to 2014, 2016 and 2017, 2021 and 2022")
        == {2011, 2012, 2013, 2014, 2016, 2017, 2021, 2022}
    )


def test_matching_readme_gives_no_problem():
    cell = "2010 to 2012: `voted` 2010 and 2011; `bill` 2011 to 2012"
    assert compare(readme(cell), COVERAGE) == []


def test_two_stages_in_one_segment_each_get_the_years():
    cell = "2010 to 2012: `voted` and `bill` 2011 to 2012"
    problems = compare(readme(cell), COVERAGE)
    assert problems == ["lines, voted: README gives [2011, 2012], coverage file gives [2010, 2011]"]


@pytest.mark.parametrize(
    ("cell", "expected"),
    [
        (
            "2010 to 2012: `voted` 2010 and 2011; `bill` 2011",
            "lines, bill: README gives [2011], coverage file gives [2011, 2012]",
        ),
        (
            "2011 to 2012: `voted` 2010 and 2011; `bill` 2011 to 2012",
            "lines: README gives the years [2011, 2012], the stages of the coverage file "
            "give [2010, 2011, 2012]",
        ),
        (
            "2010 to 2012: `voted` 2010 and 2011",
            "lines, bill: the README does not name this stage",
        ),
        (
            "2010 to 2012: `voted` 2010 and 2011; `bill` 2011 to 2012; `opened` 2012",
            "lines, opened: the README names a stage that the coverage file lacks",
        ),
    ],
    ids=["stage-years", "table-years", "stage-missing-in-readme", "stage-missing-in-csv"],
)
def test_difference_is_reported_with_table_stage_and_years(cell, expected):
    assert compare(readme(cell), COVERAGE) == [expected]


def test_readme_years_table_matches_committed_coverage_file():
    coverage = ROWS_BY_STAGE.read_text(encoding="utf-8")
    problems = compare(README.read_text(encoding="utf-8"), coverage)
    assert not problems, "\n".join(problems)
