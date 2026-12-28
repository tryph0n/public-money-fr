from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from core.cli import main
from core.tables.nomenclature import Nomenclature
from core.tables.nomenclature_changes import UnexplainedGapError, nomenclature_changes_page

LISTS = {
    "filled_labels": "year programme_code programme_label from_year source_id",
    "bill_labels": "year programme_code mission_label source_id",
    "label_differences": "year programme_code source_id column label kept",
    "law_labels": "year programme_code programme_label reference source_id",
    "longer_labels": "year programme_code column source_id label",
    "dataset_codes": "year programme_code mission_code source_id",
    "codes_left_null": "year programme_code reason mission_label dataset_label",
    "frames_without_rows": "year programme_code source_id",
    "bill_only": "year programme_code source_id",
}
COLUMNS = "year programme_code budget_part programme_label mission_code mission_label family"


def frame(columns: str, *rows: tuple[Any, ...]) -> pd.DataFrame:
    result = pd.DataFrame(list(rows), columns=columns.split(), dtype="string")
    return result.astype({"year": "int16"}) if "year" in result else result


def nomenclature(*table: tuple[Any, ...], **lists: list[tuple[Any, ...]]) -> Nomenclature:
    """Give a `Nomenclature` of the table rows, with the given lists and no row in the others."""
    rows = frame(COLUMNS, *table).rename(columns={"family": "mission_family"})
    return Nomenclature(
        table=rows,
        **{name: frame(columns, *lists.get(name, [])) for name, columns in LISTS.items()},
    )


def row(year: int, code: str, part: str = "BG", mission: str | None = "M", family: str = "F"):
    return (year, code, part, "P", "AA", mission, family)


def year_lines(page: str, year: int) -> list[str]:
    section = page.split(f"### {year}\n", 1)[1].split("\n###", 1)[0].split("\n## ", 1)[0]
    return [line for line in section.splitlines() if line]


TWO_YEARS = nomenclature(
    row(2011, "101"),
    row(2011, "102"),
    row(2011, "103", mission="Mission C"),
    row(2011, "104", mission="Mission D"),
    row(2011, "105", family="F1"),
    row(2011, "106"),
    row(2012, "101"),
    row(2012, "103", mission="Mission C2"),
    row(2012, "104", mission="MISSION  d"),
    row(2012, "105", family="F2"),
    row(2012, "106", part="CAS"),
    row(2012, "107"),
    row(2013, "101"),
    row(2013, "103", mission="Mission C2"),
    row(2013, "104", mission="MISSION  d"),
    row(2013, "105", family="F2"),
    row(2013, "106", part="CAS"),
    row(2013, "107"),
)


@pytest.mark.parametrize(
    ("year", "expected"),
    [
        (2012, "- Appear (1): 107"),
        (2012, "- Disappear (1): 102"),
        (2012, '- Change mission label (1): "Mission C" to "Mission C2": 103'),
        (2012, '- Change mission family (1): "F1" to "F2": 105'),
        (2012, '- Change budget part (1): "BG" to "CAS": 106'),
        (2013, "- Appear (0): none"),
        (2013, "- Disappear (0): none"),
        (2013, "- Change mission label (0): none"),
        (2013, "- Change mission family (0): none"),
        (2013, "- Change budget part (0): none"),
    ],
)
def test_each_change_of_a_year_gives_its_line_and_a_year_with_none_says_so(
    year: int, expected: str
) -> None:
    assert expected in year_lines(nomenclature_changes_page(TWO_YEARS), year)


def test_a_change_of_case_or_spaces_only_in_a_mission_label_gives_no_line() -> None:
    assert "104" not in "".join(year_lines(nomenclature_changes_page(TWO_YEARS), 2012))


def test_a_programme_with_no_mission_label_in_one_year_is_not_a_label_change() -> None:
    table = nomenclature(row(2010, "101", mission=None), row(2011, "101", mission="Mission A"))
    assert "- Change mission label (0): none" in year_lines(nomenclature_changes_page(table), 2011)


@pytest.mark.parametrize(
    ("lists", "expected"),
    [
        (
            {"filled_labels": [(2010, "102", "Label", 2011, "voted-2011-bg")]},
            "| 2010 | 2011 | 102 |",
        ),
        (
            {
                "law_labels": [
                    (2012, "611", "Label", "état C, p. 217", "finance-law-2012"),
                    (2012, "612", "L", "état C, p. 217", "finance-law-2012"),
                ]
            },
            "| 2012 | 611, 612 | `finance-law-2012` | état C, p. 217 |",
        ),
        (
            {"longer_labels": [(2023, "379", "programme_label", "voted-2023-credits", "Long")]},
            "| 2023 | 379 | programme_label | voted-2023-credits |",
        ),
        (
            {"bill_labels": [(2024, "612", "Mission", "plf-2024-bill")]},
            "| 2024 | 612 | `plf-2024-bill` |",
        ),
        (
            {
                "bill_only": [
                    (2019, "792", "plf-2019-bill"),
                    (2019, "791", "plf-2019-bill"),
                ]
            },
            "| 2019 | 791, 792 | `plf-2019-bill` |",
        ),
    ],
)
def test_the_lists_of_the_build_are_on_the_page(
    lists: dict[str, list[tuple[Any, ...]]], expected: str
) -> None:
    page = nomenclature_changes_page(nomenclature(row(2011, "101"), row(2012, "101"), **lists))
    assert expected in page.splitlines()


GAPS = nomenclature(
    row(2011, "101"),
    (2013, "101", "BG", "P", None, "M", "F"),
    (2017, "101", "BG", "P", "AA", "M", "F"),
    (2017, "102", "BG", "P", None, "M", "F"),
    (2024, "103", "BG", "P", "AA", "M", "F"),
    (2024, "101", "BG", "P", None, "M", "F"),
    (2024, "102", "BG", "P", None, "M", "F"),
    dataset_codes=[(2024, "103", "AA", "plf-2024-bill")],
    codes_left_null=[
        (2024, "101", "not in the dataset", "M", None),
        (2024, "102", "mission labels differ", "M", "Other"),
    ],
)


@pytest.mark.parametrize(
    "expected",
    [
        "- 2013: the execution file `execution-2013`",
        "- 2017: 102. Gap of the source: the execution files `execution-2017`",
        "- 2024: 101; gap of the source: `plf-2024-bill`",
        "- 2024: 102; rule of the project: the mission label of the table and the one of the",
    ],
)
def test_each_gap_of_mission_codes_says_whether_it_comes_from_the_source_or_from_a_rule(
    expected: str,
) -> None:
    lines = nomenclature_changes_page(GAPS).splitlines()
    assert any(line.startswith(expected) for line in lines)


UNEXPLAINED = [
    pytest.param(
        nomenclature(row(2011, "101"), (2030, "101", "BG", "P", None, "M", "F")),
        "2030 has no mission code: 101",
        id="year with no code",
    ),
    pytest.param(
        nomenclature(
            row(2011, "101"),
            (2030, "101", "BG", "P", "AA", "M", "F"),
            (2030, "102", "BG", "P", None, "M", "F"),
        ),
        "null mission codes of 2030: 102",
        id="year with some codes",
    ),
    pytest.param(
        nomenclature(
            row(2011, "101"),
            (2024, "101", "BG", "P", None, "M", "F"),
            (2024, "102", "BG", "P", "AA", "M", "F"),
            dataset_codes=[(2024, "102", "AA", "plf-2024-bill")],
            codes_left_null=[(2024, "101", "other reason", "M", "N")],
        ),
        "reason 'other reason' of 2024: 101",
        id="reason of a left code",
    ),
]


@pytest.mark.parametrize(("table", "message"), UNEXPLAINED)
def test_a_gap_that_no_note_explains_is_refused_with_the_year_and_the_programmes(
    table: Nomenclature, message: str
) -> None:
    with pytest.raises(UnexplainedGapError, match=message):
        nomenclature_changes_page(table)


def test_command_writes_the_page_from_the_lists_folder_and_refuses_a_missing_file(
    tmp_path: Path,
) -> None:
    lists, output = tmp_path / "lists", tmp_path / "page.md"
    GAPS.to_folder(lists)
    assert main(["nomenclature-page", "--lists-dir", str(lists), "--output", str(output)]) == 0
    assert output.read_text(encoding="utf-8") == nomenclature_changes_page(GAPS)
    (lists / "bill_labels.parquet").unlink()
    assert main(["nomenclature-page", "--lists-dir", str(lists), "--output", str(output)]) == 2


def test_command_exits_2_with_the_message_on_a_gap_that_no_note_explains(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    lists, output = tmp_path / "lists", tmp_path / "page.md"
    UNEXPLAINED[0].values[0].to_folder(lists)
    assert main(["nomenclature-page", "--lists-dir", str(lists), "--output", str(output)]) == 2
    assert "2030 has no mission code: 101" in caplog.text
    assert not output.exists()
