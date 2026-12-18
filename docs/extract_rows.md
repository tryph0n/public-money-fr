# Extract the rows of a manual source

The section [Committed rows of manual sources](develop.md#committed-rows-of-manual-sources) of
the Pipeline reference says what these rows are, their format and how `build` reads them.

Put the raw file in `data/manual/`, then run `uv run python -m core extract [table ...]`
(`--manual-dir`, `--rows-dir`); two runs on the same file give the same bytes. The run writes each file that a builder
declares for the source: the rows of the table, and the label frame (`label_frame.jsonl`) that
the nomenclature reads. Extract again
when the parser changes, and commit the diff.
