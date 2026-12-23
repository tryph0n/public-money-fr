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

The file stores the key, and the dataset card reads it from there: the row of the table in
the section Tables says one row for each combination of the key columns, in the order of the
key, as for a shared table. A project table whose file gives no key makes `build_card` raise
`CardError` that names the table; build the table again with `uv run python -m core build`.
