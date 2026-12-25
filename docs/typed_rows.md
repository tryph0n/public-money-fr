# Type the rows of a pinned document

Some values exist only in a document (a PDF, a law) and must be typed by hand. This page says how
to add them to a table, so that each value can be found in a file that cannot change. To write the
rows of a manual source with a parser instead, see
[Extract the rows of a manual source](extract_rows.md); the format of the committed rows is in
[Committed rows of manual sources](develop.md#committed-rows-of-manual-sources).

1. Register the document as a source of kind `manual`, as in [Add a source](add_source.md): its
   entry pins the file by its `sha256`, and gives the licence and `last_update`. The document must
   be of kind `manual`, because only a `manual` entry has a `sha256`.
2. Create `core/sources/typed/<source id>/<frame>.csv`, where `<frame>` is the name of the frame that
   you declare in step 3: the table, or another name when the builder computes the table from the
   frame. The first line is
   `# sha256: <the sha256 of the manifest entry>`, the checksum of the file that you read. The next
   line holds the columns of the frame, in any order, and each other line one row. An empty cell
   is a null; a boolean is `true` or `false`; a cell with a comma is in double quotes. One column
   holds the page or the article where the document prints the value (for example `reference`),
   and it is never empty; a numeric place column is allowed, but a French PDF prints `-3,3`,
   which you type `-3.3`. A date is `2016-12-31`, a decimal has a point, a number has no
   thousands separator, and a `source_id` cell, if the frame has one, is the id of the document.
3. Declare the file in the `manual_frames` of the builder, with
   `core.tables.manual.typed_frame(source_id, frame, place_column, schema=..., key=...)`, and add
   the source id to the `source_ids` of the builder. The builder reads the committed rows with
   `read_rows`, as for any manual source.
4. Run `uv run python -m core extract <table>`, with the name of the table: it writes
   `core/sources/rows/<source id>/<frame>.jsonl` for each frame of the table, from the typed file,
   with no copy of the document on the machine. Commit both files. `extract <table>` runs every frame of the table, so a table
   that also reads a parsed manual source needs that raw file in `data/manual/`.

What stops the work:

- A typed row with an empty page or article stops `extract` with an error that names the typed
  file and the line. `build` refuses the committed file in the same way, because its header names
  the column.
- When the `sha256` of the manifest entry changes, `extract` and `build` stop with an error that
  names the source and both checksums. The values were read from the old file: read them again in
  the new file, change the first line of the typed file to the new checksum, and run `extract`
  again.
- `tests/test_typed_rows.py` checks that the committed rows of each typed file are its extraction,
  so a change of the typed file with no new `extract` fails in CI.

The dataset card lists the document as an input of the table, with its licence, as for any source
that a builder reads.
