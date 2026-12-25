# Extract the rows of a manual source

For values typed by hand from a document, see [Type the rows of a pinned document](typed_rows.md).

The section [Committed rows of manual sources](develop.md#committed-rows-of-manual-sources) of
the Pipeline reference says what these rows are, their format and how `build` reads them.

Put the raw file in `data/manual/` (a subfolder is searched too) under its expected name: the
`filename` parameter of the `download_url` of the source manifest, else the last part of the URL
path (`16267` for `https://www.budget.gouv.fr/documentation/file-download/16267`). A browser can
save the file under another name (`RAP_synthese_2021.xls`): rename it, or link it, under the
expected name; the notes of the manifest of each manual source name it, and the errors of `extract`
and of `fetch` name it too, also for a link whose target is gone: both stop with one error line that names
the path, and the step is to put the file there or fix the link. Then run `uv run python -m core extract [table ...]`
(`--manual-dir`, `--rows-dir`); two runs on the same file give the same bytes. The run writes each file that a builder
declares for the source: the rows of the table, and the label frame (`label_frame.jsonl`) that
the nomenclature reads. Extract again
when the parser changes, and commit the diff. A raw file with another layout than the parser reads stops `extract` with exit 1 and one error line that names the file, the sheet or column, and the cell or row; a new parser raises an error that extends `core.parse.errors.ParserLayoutError` for the same result.
