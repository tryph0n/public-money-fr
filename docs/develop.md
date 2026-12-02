# Develop

The reference for a developer. The [README](https://github.com/tryph0n/public-money-fr#readme)
gives the quick start and the checks that CI runs.

## Fetch the sources

The command line is `uv run python -m core COMMAND` (`core/cli.py`); the page [Commands](_generated/cli.md) of the
docs gives the help of each command, generated from the parser. Five commands, run in the order
of the list below. On a clean clone, start with `uv run python -m core fetch --skip-manual`:
plain `fetch` exits 1 until each source of kind `manual` has its file in `data/manual/`.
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
  `data/build/<dataset>/<table>.parquet` (`--build-dir`). A project registers builders through the
  entry point group `public_money_fr.builders`; with none registered, the command does nothing
  and exits 0.
- `validate [dataset ...]` reads the files of the build folders back and checks them against the
  schemas, the builders and the manifest; each problem is one line that names the file.
- `publish`: see Publishing below.

The exit codes of each command are listed on the API page of {py:mod}`core.cli`.

## Publishing

`uv run python -m core publish [DATASET ...] [--dry-run]` uploads the built tables
of each named dataset (core, finance, security or election; all four if none is named), read
from `data/build/<dataset>/*.parquet` (`--build-dir`), in one commit for each dataset, with a card generated from the manifest (`core/publish/publisher.py`,
`core/publish/card.py`). A publish never deletes a file. If the dataset holds a table file
(`data/*.parquet`) that the publish does not hold, it stops before any upload with exit code 2
and names the file, so a publish gives every table of the dataset; other files, for example one
added by hand, stay and do not block. The card lists the tables, the inputs, producers,
licences, build date, and for each input the date of its last update that the producer states
(manifest field `last_update`); it refuses an input without that date. For a CC BY 4.0 input it
links the material and prints the change notes that the table builder stores with
`write_table(..., changes=...)`, and refuses the input without them. For an input with no
declared licence it gives the basis of reuse from the manifest, the source page and the date of
its last update. A second publish of the same content creates no commit, unless a file of the upload is missing
from the dataset (for example deleted by hand): that file is uploaded again, even when the content
did not change. A file changed by hand but still present is not detected. `--dry-run` prints the
files and the card and makes no network call; it does not read the dataset, so it shows neither
a refusal nor an unchanged hash. A network or Hub error ends the command with the error of the
library and a non-zero exit code. A real run reads the token from the `HF_TOKEN` environment
variable only; it is a GitHub Actions secret. A dataset with no registered builder is skipped
with a notice, so the command goes on. There is no filter by table: a publish gives every table
of the dataset.

A publish, the dry run included, also reads the lockfile (`--lock`, `sources.lock.json` by
default) and stops with exit code 2 when a pinned file of an input changed after its date of
last update was read: the manifest field `last_update.files` holds the SHA-256 of each file that
the date was read for, and the publish compares it with the lockfile (with the manifest
`sha256` for a manual file) in `core/publish/freshness.py`. Nothing is uploaded. The error names
the source, the files and `last_update.url`. After such a stop, read the date again at
`last_update.url`, update `last_update` in the manifest (`date`, `where`, `read_on`, `files`),
and commit it with the new lockfile in one pull request; the next run publishes.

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
entry, the run publishes nothing and fails with the source and the file. To go on: read the
date of last update again at the page named in the error (if the source has no `last_update`,
the error says to fill it), then update the manifest (`last_update`) and `sources.lock.json` in a
pull request; the next run publishes.

A failed step opens the issue "Data refresh failed", which names the step, the host and the
error line. While that issue is open, a later failure adds a comment to it. A manual run with
the input `force_failure` forces a failure to test this. The workflow and `hf-publish-check.yml`
share the concurrency group `hf-publish`, so two runs never write to the datasets together.

GitHub disables scheduled workflows of a public repository after 60 days with no activity in
the repository ([documentation](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows)).
A run that does not start opens no issue. To turn the schedule on again, open the Actions tab,
choose "data-refresh" and click "Enable workflow" (or run
`gh workflow enable data-refresh.yml`).

## Committed rows of manual sources

The runner has no copy of a file of kind `manual`, and raw files are never committed. So the
project parser of such a file runs on the machine of the owner, and its rows are committed in
`core/sources/rows/<source id>/<table>.jsonl`: a header line (source id, table, SHA-256 of the
raw file) and one JSON line for each row. A parser is registered in `Builder.manual_parsers`.
Put the raw file in `data/manual/`, then run `uv run python -m core extract [table ...]`
(`--manual-dir`, `--rows-dir`); two runs on the same file give the same bytes. Extract again
when the parser changes, and commit the diff.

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

A project writes its own table (a mart) with the same function: build a pandera schema
(rules of the whole frame come from `core.tables.schemas.frame_check`, which records the
columns that the error names) and pass it with the key of the table:
`write_table(frame, "my_mart", path, source_ids, schema=SCHEMA, key=("year", "code"))`.
The name must not be that of a shared table, and every column type must be one of int8,
Int8, int16, float64, bool, date, string or the exact euro amount (pandera `Decimal(18, 2)`
on a column of `Decimal` values, stored as Parquet `decimal128(18, 2)`); else `TableError` names the table, and the
column and the type. `core.publish` takes the file like a shared table and puts it in
`data/<table>.parquet` of the dataset of the project.

## Import boundary

A project under `projects/` imports `core` and never another project, and `core` imports no
project. A project can then move to its own repository later, by moving its folder and its
dataset.

The test `tests/test_import_boundaries.py` enforces the rule in CI. It reads every `.py` and
`.pyi` file under `core/` and under each folder of `projects/`, so a new project is covered with
no change to the test. It is a static scan: an import built at run time (from a computed string
or through `getattr`) is out of its reach, as the docstring of the test says.

## Docstring style

Docstrings in `core` use the [Google style](https://google.github.io/styleguide/pyguide.html#38-comments-and-docstrings).
Sphinx renders the `Args`, `Returns` and `Raises` sections as a parameter list on the API
reference page (`sphinx.ext.napoleon`). Ruff checks the style (`D` rules, Google convention);
it does not require a docstring on every object.

Write types in the function signature, not in the docstring. Mypy checks the annotations, a
copy in the docstring can drift from them, and a docstring type such as `int, optional`
breaks the docs build (`nitpicky` mode).

```python
def share(part: float, total: float) -> float:
    """Return a part as a share of a total.

    Args:
        part: Amount of the part, in euros.
        total: Amount of the total, in euros.

    Returns:
        The share, between 0 and 1.

    Raises:
        ValueError: If `total` is zero.
    """
```

Build the docs as CI does:
`uv run --locked --group docs sphinx-build -W --keep-going -b html docs docs/_build/html`.

## Pull requests

Each pull request answers the side-effects checklist of `.github/pull_request_template.md`:
for the README, the docs, the CI, the data pipeline and the other shared files, it updates each
one that the change affects in the same pull request, or says why no update is needed.

The web form and an interactive `gh pr create` offer the template. A body given with `--body`,
`--body-file` or to the REST API does not get it. So a pull request created from a terminal or with the REST API
takes a copy of the template as its body and answers each line: copy the file, answer each
line, then run `gh pr create --title "..." --body-file <file>`.
