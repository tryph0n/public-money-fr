import pandera.pandas as pa

from core.tables.dictionary import dictionary_page, render_dictionary
from core.tables.schemas import KEYS, SCHEMAS, frame_check

SMALL = pa.DataFrameSchema(
    {
        "kind": pa.Column("string", pa.Check.isin(["a", "b"]), description="Kind of row."),
        "code": pa.Column("string", pa.Check.str_matches(r"^[0-9]{3}\Z"), nullable=True),
        "month": pa.Column("int8", pa.Check.in_range(1, 12), description="Month."),
        "amount": pa.Column("float64", description="Amount in euros."),
    },
    checks=[frame_check("one_kind_for_each_month", ("kind", "month"), lambda frame: True)],
    name="small",
)


def test_section_gives_each_column_check_key_and_rule() -> None:
    page = render_dictionary({"small": SMALL}, {"small": ("kind", "month")})
    for text in (
        "## small",
        "` data/small.parquet `",
        "allowed values: ` a `, ` b `",
        "pattern: ` ^[0-9]{3}\\Z `",
        "range: >= ` 1 ` and <= ` 12 `",
        "may be empty",
        "never empty",
        "Kind of row.",
        "` string `",
        "Key (one row for each combination of values): ` kind `, ` month `.",
        "` one_kind_for_each_month ` (reads ` kind `, ` month `)",
    ):
        assert text in page


def test_table_with_no_key_or_rule_says_so() -> None:
    schema = pa.DataFrameSchema({"x": pa.Column("int16")}, name="plain", strict=False)
    page = render_dictionary({"plain": schema}, {})
    assert "Key: none." in page
    assert "Rules on the whole table: none." in page
    assert "may hold columns that this list does not define" in page


def test_page_of_the_shared_tables_has_every_table_column_and_key() -> None:
    page = dictionary_page()
    assert "string[pyarrow]" not in page
    for name, schema in SCHEMAS.items():
        assert f"## {name}" in page
        assert all(f"| ` {column} ` |" in page for column in schema.columns)
        assert all(f"` {check.name} `" in page for check in schema.checks)
    assert all(f"` {column} `" in page for column in KEYS["state_budget_lines"])


def test_a_description_is_escaped_and_on_one_line() -> None:
    schema = pa.DataFrameSchema(
        {"amount": pa.Column("float64", description="Sum of *a_b*\n| c")}, name="small"
    )
    page = render_dictionary({"small": schema}, {"small": ("amount",)})
    assert r"Sum of \*a\_b\* \| c" in page
