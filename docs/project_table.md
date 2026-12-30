# Write a project table

The section [Write a shared table](develop.md#write-a-shared-table) of the Pipeline reference
gives the rules of `core.tables.writer.write_table`.

A project writes its own table (a mart) with the same function: build a pandera schema
(rules of the whole frame come from `core.tables.schemas.frame_check`, which records the
columns that the error names) and pass it with the key of the table:
`write_table(frame, "my_mart", path, source_ids, schema=SCHEMA, key=("year", "code"))`.
The key needs at least one column, and a `source_id` column, or a column built with
`core.tables.schemas.value_source`, may hold only ids of `source_ids`, because the dataset card
takes the sources of the table from them; else `TableError` names the table. The name must not be that of a shared table, and every column type must be one of int8,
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
table needs no docs edit there. Record a new table in the version of its dataset: [Versions of a dataset](develop.md#versions-of-a-dataset).

`Builder.max_rows` is the most rows that the table may have; `build` refuses a table above it. Set it
for a mart that a page of the site reads (section "Size limit of a mart" of the
[Pipeline reference](develop.md)).

## Read a table of the same build

A mart reads a shared table through the frame that `build` gives it, not through the raw files
again: two parsers of one file could disagree. The builder names the tables that it reads in
`Builder.reads`, each as `TableRef(dataset, table)`, and its function gets their frames as the
last argument, by `TableRef`:

```python
from core.tables.build import Builder, TableRef

MACRO = TableRef("core", "macro_fr")


def build_forecast_gaps(files, sources, tables):
    macro = tables[MACRO]
    return compute_gaps(macro, files["my-forecast-source"][0])


BUILDER = Builder(
    "forecast_gaps",
    "finance",
    ("my-forecast-source",),
    build_forecast_gaps,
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
- The metadata of the table lists its own source ids and those of each table that it reads (less
  the sources that a declaration leaves out, see below), and the change notes of those tables,
  because the card and the page "Coverage and quality" credit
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

### Declare the sources that the mart uses

A table that is read lists all its sources, and a mart that reads it credits all of them, also
those of rows that it does not use: the block "Sources et méthode", the first lines of the CSV
files and the card then name producers that gave nothing. When the mart uses only some of them,
declare these in `Builder.uses_sources`, for each such table:

```python
BUILDER = Builder(
    "forecast_gaps",
    "finance",
    ("my-forecast-source",),
    build_forecast_gaps,
    schema=SCHEMA,
    key=("year", "code"),
    reads=(MACRO,),
    uses_sources={MACRO: ("ameco-gdp",)},
)
```

- The metadata of the mart then lists its own source ids, the declared ones, and all those of the
  other tables that it reads, with the change notes of those only. A mart that reads a mart with a
  declaration gets its short list. A table with no declaration keeps its full list (the safe
  side). The list is written in the code, so that the page "Coverage and quality" shows the same
  list as the metadata (`table_sources`).
- `check_builders` refuses a declaration for a table that the builder does not read, or an id that
  is not a source of that table, with a message that names the mart, the table and the id. Each
  command that registers the builders (`build`, `validate`, `extract`, `publish`, `coverage`) and
  the docs build stop before any work, and so does the pin report.
- A source that gives a value and is not declared stops `build`, before the file is written.
  `build_tables` runs the builder a second time on fresh copies of the frames, without what the
  undeclared sources gave, and compares the two results. A difference, or an error of the builder
  on those frames, stops the build with a message that names the mart, the table that is read and
  the ids to declare (the ones that change the result alone, else all the undeclared ones), and
  the error of the builder if it failed.
- The check sees a source through the source columns of the table that is read
  (`source_columns` of `core/tables/schemas.py`). It removes the rows whose `source_id` is an
  undeclared source. Where a column built with `value_source` names one, it empties the cells that
  this column covers, and keeps the rest of the row. So for `nomenclature`, declare the sources of
  the programmes, the labels, the mission codes and the mission families that the mart uses, and
  not those of a label that it does not use. A table with no source column cannot have a
  declaration.
- A listed source that no source column names must be declared, or the build stops, because the
  rows cannot show if the mart uses it (for example `ameco-gdp`: the rows of
  `budget_growth_forecasts` name the 27 documents, its growth comes from `macro_fr`). The builder
  of the table that is read lifts this rule with `Builder.names_every_source=True`: it states that
  the source columns name the source of every value, so a source that they do not name gave
  nothing. `nomenclature` sets it, because its build writes a source next to each value. Do not set
  it for a table that takes a value from a source and names another one.
- Limits: the check cannot see the second source of a value that is made from two sources and names
  one only. Of two sources that give the same value, it accepts a declaration of either one.
  A declared source that gives no value is not refused. The mission family of the 30 rows of
  `nomenclature` with no mission label names no source, because a settlement law that is not in
  the manifest gives it; the change note of the table names these laws.
- A changed source of `core` still blocks each mart that reads `core`, also when the mart does not
  declare it: `core/tables/blocked.py` and `core/fetch/pins.py` read `Builder.reads` and
  `source_ids` only.
