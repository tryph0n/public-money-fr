# Write a project table

The section [Write a shared table](develop.md#write-a-shared-table) of the Pipeline reference
gives the rules of `core.tables.writer.write_table`.

A project writes its own table (a mart) with the same function: build a pandera schema
(rules of the whole frame come from `core.tables.schemas.frame_check`, which records the
columns that the error names) and pass it with the key of the table:
`write_table(frame, "my_mart", path, source_ids, schema=SCHEMA, key=("year", "code"))`.
The key needs at least one column, and a `source_id` column may hold only ids of `source_ids`,
because the dataset card takes the sources of the table from them; else `TableError` names the
table. The name must not be that of a shared table, and every column type must be one of int8,
Int8, int16, float64, bool, date, string or the exact euro amount (pandera `Decimal(18, 2)`
on a column of `Decimal` values, stored as Parquet `decimal128(18, 2)`); else `TableError`
names the table, and the column and the type. `core.publish` takes the file like a shared table
and puts it in `data/<table>.parquet` of the dataset of the project.

The name of the table has two more rules, which `check_builders` checks on the builders. It is
made of lowercase letters, digits and underscores, and starts with a letter (`mart_2`, not
`mart-2`, `Mart` or `2020_mart`): the page "Coverage and quality" builds its anchors from the
dataset, the table and the source id with hyphens, and Sphinx folds them to lower case, so a hyphen
or a capital letter in a table name could give two sections one anchor. It is also not the name of
a dataset, because `build` takes table names and dataset names in one list, and such a name would
pick the builders of both. A name outside these rules stops each command that checks the
builders (exit code 2) and the docs build.

The file stores the key, and the dataset card reads it from there: the row of the table in
the section Tables says one row for each combination of the key columns, in the order of the
key, as for a shared table. A project table whose file gives no key makes `build_card` raise
`CardError` that names the table; build the table again with `uv run python -m core build`.

The page [Data dictionary](_generated/data_dictionary.md) shows the project table in a section
titled with its dataset and its table, made from the schema and the key of its builder, so the new
table needs no docs edit there.

## Read a table of the same build

A mart reads a shared table through the frame that `build` gives it, not through the raw files
again: two parsers of one file could disagree. The builder names the tables that it reads in
`Builder.reads`, each as `TableRef(dataset, table)`, and its function gets their frames as the
last argument, by `TableRef`:

```python
from core.tables.build import Builder, TableRef

MACRO = TableRef("core", "macro_fr")


def build_forecast_errors(files, sources, tables):
    macro = tables[MACRO]
    return compute_errors(macro, files["my-forecast-source"][0])


BUILDER = Builder(
    "forecast_errors",
    "finance",
    ("my-forecast-source",),
    build_forecast_errors,
    schema=SCHEMA,
    key=("year", "code"),
    reads=(MACRO,),
)
```

- A builder cannot set both `reads` and `lists_folder`; `check_builders` refuses it.
- `source_ids` lists the sources that the builder reads from raw files. It gets no raw file for
  the sources of a table that it reads.
- `build` runs a table that is read before each reader, whatever the order of the builders. When
  it runs the reader alone (`build finance`), it builds the tables that the reader reads too,
  before it, so that no file from an earlier build is read.
- The frame is read back from the file that the build wrote, and each reader gets a copy: a
  change in one reader changes nothing for the next.
- The metadata of the table lists its own source ids and those of each table that it reads, and
  the change notes of those tables, because the card and the page "Coverage and quality" credit
  every source of the rows. The builder can add a note for such a source. The metadata keeps the
  note of the builder with no label, and each note of a table that it reads as
  `From the table <dataset>/<table>: <note>`, so that a note does not read as a statement on
  the new table. When one source has several notes, the texts are joined by a space: the note
  of the builder first, then those of the tables that it reads, in the order of `reads`; a text
  that repeats another is kept once, with the label of the first. The page "Coverage and
  quality" lists the same source ids and notes from the code (`table_sources`,
  `core/tables/build.py`, which the build and the page both call). The rows may carry a
  `source_id` of a table that is read.
- When the pin report blocks the dataset of a table that the builder reads, the dataset of the
  builder is skipped too, in the same run, by `build`, `validate`, `publish` and
  `coverage --check` (`with_readers`, `core/tables/blocked.py`): a changed or unavailable source
  of any table of `core` keeps each mart that reads a table of `core` unpublished until the pin
  is updated, or, for an unavailable source, until a run where its host answers.
- A builder that reads a table that no builder makes, or tables that read each other, stop each
  command before any work (exit 2), with a message that names the tables.
