import pandas as pd
import pandera.pandas as pa

from core.publish.hub import repo_id
from core.tables.build import Builder, load_builders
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
    sections = {part.split("\n", 1)[0]: part for part in page.split("\n## ")}
    assert "string[pyarrow]" not in page
    for name, schema in SCHEMAS.items():
        assert f"## {name}" in page
        key_line = "Key (one row for each combination of values): " + ", ".join(
            f"` {column} `" for column in KEYS[name]
        )
        assert key_line + "." in sections[name]
        assert all(f"| ` {column} ` |" in page for column in schema.columns)
        assert all(f"` {check.name} `" in page for check in schema.checks)


def test_a_description_is_escaped_and_on_one_line() -> None:
    schema = pa.DataFrameSchema(
        {"amount": pa.Column("float64", description="Sum of *a_b*\n| c")}, name="small"
    )
    page = render_dictionary({"small": schema}, {"small": ("amount",)})
    assert r"Sum of \*a\_b\* \| c" in page


def _build(files, sources):  # noqa: ANN001, ANN202
    return pd.DataFrame()


def _project_builder(
    table: str, dataset: str, schema: pa.DataFrameSchema, key: tuple[str, ...]
) -> Builder:
    return Builder(table, dataset, (), _build, schema=schema, key=key)


def test_every_project_table_of_a_registered_builder_has_its_section_columns_and_key() -> None:
    project = [builder for builder in load_builders() if builder.schema is not None]
    assert any(builder.table == "budget_growth_forecasts" for builder in project)
    page = dictionary_page()
    for builder in project:
        assert builder.schema is not None and builder.key
        section = page.split(f"## {builder.dataset}: {builder.table}\n", 1)[1].split("\n## ")[0]
        assert repo_id(builder.dataset) in section
        assert all(f"| ` {column} ` |" in section for column in builder.schema.columns)
        key = ", ".join(f"` {column} `" for column in builder.key)
        assert f"Key (one row for each combination of values): {key}." in section


def test_one_table_name_in_two_datasets_gives_two_distinct_headings() -> None:
    first = pa.DataFrameSchema({"year": pa.Column("int16"), "alpha": pa.Column("float64")})
    second = pa.DataFrameSchema({"year": pa.Column("int16"), "beta": pa.Column("float64")})
    page = render_dictionary(
        {},
        {},
        [
            _project_builder("mart", "finance", first, ("year",)),
            _project_builder("mart", "security", second, ("year",)),
        ],
    )
    headings = [line for line in page.splitlines() if line.startswith("## ")]
    assert headings == ["## finance: mart", "## security: mart"]
    finance, security = page.split("## security: mart")[0], page.split("## security: mart")[1]
    assert "` alpha `" in finance and "` beta `" not in finance
    assert "` beta `" in security and "` alpha `" not in security


def test_a_shared_builder_without_schema_adds_no_section() -> None:
    shared = Builder("macro_fr", "core", (), _build)
    page = render_dictionary({}, {}, [shared])
    assert [line for line in page.splitlines() if line.startswith("## ")] == []
