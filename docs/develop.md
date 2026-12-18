# Pipeline reference

The reference for a developer. The page [Getting started](getting_started.md)
gives the quick start, and the
[contributing guide](https://github.com/tryph0n/public-money-fr/blob/main/CONTRIBUTING.md)
gives the checks that CI runs, the docstring style and the rules for pull requests.

## Fetch the sources

The command line is `uv run python -m core COMMAND` (`core/cli.py`); the page [Commands](_generated/cli.md) of the
docs gives the help of each command, generated from the parser. Five commands, run in the order
of the list below; a sixth, `nomenclature-page`, writes the page
[Programme and mission changes](nomenclature_changes.md) from the lists of the nomenclature build
([State budget model](state_budget_model.md), rule 1). On a clean clone, start with `fetch --skip-manual`, as in
[Getting started](getting_started.md): plain `fetch` exits 1 until each source of kind `manual`
has its file in `data/manual/`.
`extract` runs only after a parser of a file of kind `manual` is registered or changed, or after
a change of that file, on a machine that has the file, and before `build`: `build` reads the
committed rows, not the raw file. If `extract` does not run, `build` stops when the table has no
committed rows yet (it says to run `extract`), refuses rows made from another file than the one
that the manifest pins (it names both checksums), and after a change of the parser alone it
builds from the old rows.

- `fetch [source id ...]` fetches the sources of the manifest
  (`core/sources/`) into `data/raw/<source id>/` (git-ignored) and pins each file in
  `sources.lock.json` (size and SHA-256), which is committed. A file that the lockfile lists and
  whose bytes still match is not fetched again. `--offline` uses the cache only; `--force` fetches
  again. Resets and server errors are retried with backoff. A refusal (HTTP 401, 403 or 429, or a
  web page where data was asked for) stops the run with an error that names the host, with no
  retry. A source of kind `manual` is never downloaded: put the file in `data/manual/` (or in
  `data/raw/<source id>/`); it is copied and checked against the SHA-256 of the manifest.
- `extract [table ...]` writes the committed rows of manual sources; see "Committed rows of
  manual sources" below.
- `build [table or dataset ...]` runs the registered table builders on the raw cache and writes
  `data/build/<dataset>/<table>.parquet` (`--build-dir`); for the table `nomenclature` it also
  writes the lists of the build to `data/build/nomenclature/`, which `nomenclature-page` reads. A project registers builders through the
  entry point group `public_money_fr.builders`; with none registered, the command does nothing
  and exits 0.
- `validate [dataset ...]` reads the files of the build folders back and checks them against the
  schemas, the builders and the manifest; each problem is one line that names the file.
- `publish`: see Publishing below.

The exit codes of each command are listed on the page [Commands](_generated/cli.md#exit-codes).

## Publishing

- `uv run python -m core publish [DATASET ...] [--dry-run]` uploads the built tables of each
  named dataset (core, finance, security or election; all four if none is named), read from
  `data/build/<dataset>/*.parquet` (`--build-dir`), in one commit for each dataset, with a card
  generated from the manifest (`core/publish/publisher.py`, `core/publish/card.py`).
- A publish never deletes a file.
- If the dataset holds a table file (`data/*.parquet`) that the publish does not hold, it stops
  before any upload with exit code 2 and names the file, so a publish gives every table of the
  dataset; other files, for example one added by hand, stay and do not block.
- The card has, in this order: the YAML metadata, the title with the summary of the dataset,
  `## Tables`, `## Licence`, the extra statements of the dataset (each under its own heading, if
  it has any), `## Inputs`, `## Inputs under CC BY 4.0` (only if an input is under it),
  `## Inputs with no declared licence` (only if an input has none) and
  `## Changes made by this project`.
  - The summary and the extra statements of a dataset are in `core/publish/dataset_text.py`
    (`DATASET_TEXTS`); a summary is two to four sentences with no year range and no count. A
    dataset with no summary makes the publish stop with exit code 2, and a test over the
    registered builders fails when the dataset of a builder has none, so the pull request that
    adds the first table of a dataset adds its text. An extra statement is a heading and a
    text, for example about personal data.
  - Tables: file, build date and, for a table in `KEYS` (`core/tables/schemas.py`), what one row
    is (one row for each combination of its key columns); a table that is not in `KEYS` has no
    sentence on its rows. The section links the data dictionary page.
  - Licence: the tables are under the Licence Ouverte 2.0 (Etalab); a reuser names the dataset
    and the build date of the table; the column "Licence of the input" gives the licence of
    each input, not of the tables; the card is not an official publication of the producers.
  - Inputs: title with its link, producer, years, licence with its link, and the date of last
    update that the producer states (manifest field `last_update`) with its link; it refuses an
    input without that date.
  - For a CC BY 4.0 input, one block: credit, the notice of the licensor (manifest field
    `licence.notice`, printed as given, when the entry has it), the material, the licence and
    the tables that modify it. The notice is the text read on `licence.read_on`; read the page
    of the licensor again when you change it.
  - For inputs with no declared licence, each distinct basis of reuse (spaces and line breaks
    joined) once, then one line for each input with its id, the date of its last update and
    where it is stated.
  - Changes: one heading for each table that declares notes (`Builder.changes`, by source id),
    then each distinct note of the table once, on a line of its own, with the ids of the inputs
    that it applies to. A note is printed escaped, so that the Hub shows the text as the code
    gives it. A CC BY 4.0 input that a table reads with no note for it makes the publish stop.
    A note is static text of the code, not computed from the rows of a build, because the
    documentation build has no built table and lists the notes from the code. A fact of the
    rows goes to a summary of the quality report or to a test. A count measured once on the
    pinned file and typed into a note is allowed: a changed file fails the check of the pinned
    files before any publish. `build` refuses a note for a source id that is not in the
    `source_ids` of the builder, and an empty note, with an error that names the table and the
    source id.
- A second publish of the same content creates no commit, unless a file of the upload is missing
  from the dataset (for example deleted by hand): that file is uploaded again, even when the
  content did not change. A file changed by hand but still present is not detected.
- `--dry-run` prints the files and the card and makes no network call; it does not read the
  dataset, so it shows neither a refusal nor an unchanged hash.
- A network or Hub error ends the command with the error of the library and a non-zero exit code.
- A real run reads the token from the `HF_TOKEN` environment variable only; it is a GitHub
  Actions secret.
- A dataset with no registered builder is skipped with a notice, so the command goes on.
- There is no filter by table: a publish gives every table of the dataset.
- A publish, the dry run included, also reads the lockfile (`--lock`, `sources.lock.json` by
  default) and stops with exit code 2 when a pinned file of an input changed after its date of
  last update was read: the manifest field `last_update.files` holds the SHA-256 of each file
  that the date was read for, and the publish compares it with the lockfile (with the manifest
  `sha256` for a manual file) in `core/publish/freshness.py`. Nothing is uploaded. The error
  names the source, the files and `last_update.url`. What to do after such a stop:
  [After a "Data refresh failed" issue](refresh_failed.md#step-publish).

## Monthly refresh

The workflow `.github/workflows/data-refresh.yml` is set to run on the first day of each month
and by hand ("Run workflow"). Its state (enabled or disabled) is a repository setting, not a
file: read it on its [page in the Actions
tab](https://github.com/tryph0n/public-money-fr/actions/workflows/data-refresh.yml). It runs `fetch --skip-manual`, a check of the pinned files, `build`,
`validate` and `publish` for all four datasets, with the runtime dependencies only. The
runner has no copy of a file downloaded by hand, so the fetch skips each source of kind `manual`
with a notice that names it; its rows come from the committed rows. The workflow only reads the
repository (`contents: read`, `issues: write`); it never commits. A green run means every
remote source was fetched, no pinned file changed, the tables were built and validated, and
`publish` gave each dataset its tables; a dataset with no registered builder is skipped with a
notice.

The check compares the lockfile that the fetch wrote with the committed one
(`python -m core.fetch.pins`). When a pinned file changed upstream, or a source has no committed
entry, the run publishes nothing and fails with the source and the file. What to do then:
[After a "Data refresh failed" issue](refresh_failed.md#step-pins).

A failed step opens the issue "Data refresh failed", which names the step, the host and the
error line. While that issue is open, a later failure adds a comment to it. A manual run with
the input `force_failure` forces a failure to test this. The workflow and `hf-publish-check.yml`
share the concurrency group `hf-publish`, so two runs never write to the datasets together.

GitHub disables scheduled workflows of a public repository after 60 days with no activity in
the repository ([documentation](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows)).
A run that does not start opens no issue. How to turn the schedule on again:
[Turn the monthly schedule on again](enable_schedule.md).

## Committed rows of manual sources

The runner has no copy of a file of kind `manual`, and raw files are never committed. So the
project parser of such a file runs on the machine of the owner, and its rows are committed in
`core/sources/rows/<source id>/<table>.jsonl`: a header line (source id, table, SHA-256 of the
raw file) and one JSON line for each row. A parser is registered in `Builder.manual_parsers`.
How to write the committed rows: [Extract the rows of a manual source](extract_rows.md).

`build` gives the builder this file in place of the raw file, also on a machine that has the raw
file, and the builder reads it with `core.tables.manual.read_rows` (types checked against the
schema of the table). `build` refuses a file whose SHA-256 is not the `sha256` of the manifest,
and names the source and both checksums. `uv run pytest tests/test_manual_rows.py` compares the
rows of each registered parser with the committed file when the raw file is in `data/manual/`,
and skips otherwise.

## Write a shared table

`core.tables.schemas.SCHEMAS` holds one pandera schema for each shared table (column types,
allowed values, and the unit of each amount column in its description). `core.tables.writer.write_table`
checks a frame against the schema of its table and against the key of that table (a null counts as
one key value), then writes Parquet with the source ids, the build date and the git commit in the
file metadata. `read_metadata` reads them back. A frame that breaks a schema raises `TableError`,
which names the column, and no file is written. The `amount_eur` columns hold exact euro
amounts with 2 decimals: build them with `core.parse.numbers.to_euros`, which refuses an amount
with more than 2 decimals and rounds nothing. The other amount columns are `float64`.

The page [Data dictionary](_generated/data_dictionary.md) lists the columns, checks, key and rules of each
table; the docs build writes it from `SCHEMAS` and `KEYS`, so a change of a schema needs no docs edit.

How a project writes its own table with the same function:
[Write a project table](project_table.md).
