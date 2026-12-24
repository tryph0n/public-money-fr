import ast
from pathlib import Path

import pytest

from core.sources import periods
from core.sources.periods import FORMS, PeriodFormError

FORM = FORMS["smb_month_columns"]
LABELS = ["Niveau", "Niveau ligne", "Catégorie", "Sous-catégorie", "Ligne"]


def build(
    months: list[str],
    rows: list[list[str]],
    *,
    empty_last: bool = False,
    empty_lines: int = 0,
) -> bytes:
    header = [*LABELS, *months, *([""] if empty_last else [])]
    lines = [header, *rows, *([[""] * len(header)] * empty_lines)]
    text = "\r\n".join(";".join(line) for line in lines) + "\r\n"
    return b"\xff\xfe" + text.encode("utf-16-le")


def row(name: str, values: list[str]) -> list[str]:
    return [f"n-{name}", "1", f"c-{name}", "s", f"l-{name}", *values]


MONTHS = ["31/01/2024", "24/04/2024", "31/10/2026"]
ROWS = [row("a", ["1,5", "2,5", "3,5"]), row("b", ["10", "20", "30"])]
BASE = build(MONTHS, ROWS)


def test_a_later_month_changes_neither_the_checksum_nor_the_values() -> None:
    longer = build([*MONTHS, "30/11/2026"], [[*r, "99"] for r in ROWS], empty_last=False)
    assert FORM.checksum(longer, "2026-10") == FORM.checksum(BASE, "2026-10")
    assert FORM.read(longer, "2026-10") == FORM.read(BASE, "2026-10")
    assert FORM.checksum(longer, "2026-10") != FORM.checksum(longer, "2024-04")


def test_the_column_named_24_04_2024_reads_as_april_2024() -> None:
    assert FORM.read(BASE, "2026-10").periods == ("2024-01", "2024-04", "2026-10")
    assert FORM.read(BASE, "2024-04").rows[0].values == ("1,5", "2,5")


def test_a_changed_amount_or_label_changes_the_checksum() -> None:
    reference = FORM.checksum(BASE, "2026-10")
    amount = build(MONTHS, [row("a", ["1,5", "2,5", "3,6"]), ROWS[1]])
    label = build(MONTHS, [[*ROWS[0][:4], "other", *ROWS[0][5:]], ROWS[1]])
    assert FORM.checksum(amount, "2026-10") != reference
    assert FORM.checksum(label, "2026-10") != reference


def test_a_changed_amount_after_through_is_not_a_change() -> None:
    changed = build(MONTHS, [row("a", ["1,5", "2,5", "9"]), ROWS[1]])
    assert FORM.checksum(changed, "2024-04") == FORM.checksum(BASE, "2024-04")


def test_an_empty_last_column_and_empty_lines_are_left_out() -> None:
    closed = build(MONTHS, [[*r, ""] for r in ROWS], empty_last=True, empty_lines=10)
    assert FORM.read(closed, "2026-10") == FORM.read(BASE, "2026-10")
    assert FORM.checksum(closed, "2026-10") == FORM.checksum(BASE, "2026-10")


def test_the_order_of_the_lines_is_not_a_change() -> None:
    swapped = build(MONTHS, ROWS[::-1])
    assert FORM.checksum(swapped, "2026-10") == FORM.checksum(BASE, "2026-10")


def test_a_month_is_a_period_and_a_quarter_or_a_year_is_not() -> None:
    FORM.check_period("2026-10")
    for text in ("2026-Q3", "2026", "2026-13", "10/2026"):
        with pytest.raises(PeriodFormError, match="not a month"):
            FORM.check_period(text)


def broken_cases() -> list[tuple[bytes, str, str]]:
    ok_rows = [row("a", ["1", "2", "3"])]
    return [
        (b"\xff\xfe" + "a;b".encode("utf-16-le")[:-1], "2026-10", "does not decode"),
        (b"a;b\n", "2026-10", "not UTF-16"),
        (build(MONTHS, [[*ok_rows[0], "9"]]), "2026-10", "has 9 cells, the header has 8"),
        (build(["31/01/2024", "total", "31/10/2026"], ok_rows), "2026-10", "not a date"),
        (build(["31/02/2024"], [row("a", ["1"])]), "2024-02", "not a date"),
        (build(MONTHS, [[*ok_rows[0], "5"]], empty_last=True), "2026-10", "cell of its column"),
        (build(["31/01/2024", "", "31/10/2026"], ok_rows), "2026-10", "is empty"),
        (build(["31/01/2024", "15/01/2024"], [row("a", ["1", "2"])]), "2024-01", "two headers"),
        (build(MONTHS, ok_rows), "2026-11", "no column is of the month 2026-11"),
        (build(MONTHS, ok_rows), "2026-Q3", "not a month"),
    ]


@pytest.mark.parametrize(
    ("data", "through", "reason"),
    broken_cases(),
    ids=[
        "odd bytes",
        "no byte-order mark",
        "line too long",
        "header not a date",
        "impossible date",
        "empty last header with a cell",
        "empty header inside",
        "two headers of a month",
        "through with no column",
        "through not a month",
    ],
)
def test_a_file_the_form_cannot_read_raises_its_error_with_the_reason(
    data: bytes, through: str, reason: str
) -> None:
    with pytest.raises(PeriodFormError, match=reason):
        FORM.checksum(data, through)


def test_the_module_imports_nothing_of_the_project() -> None:
    tree = ast.parse(Path(periods.__file__).read_text())
    imported = {
        name
        for node in ast.walk(tree)
        for name in (
            [alias.name for alias in node.names]
            if isinstance(node, ast.Import)
            else [node.module or ""]
            if isinstance(node, ast.ImportFrom)
            else []
        )
    }
    assert not {name for name in imported if name.split(".")[0] in {"core", "projects", "tests"}}
