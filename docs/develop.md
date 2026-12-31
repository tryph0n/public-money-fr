# Pipeline reference

The reference for a developer. The page [Getting started](getting_started.md)
gives the quick start, and the
[contributing guide](https://github.com/tryph0n/public-money-fr/blob/main/CONTRIBUTING.md)
gives the checks that CI runs, the docstring style and the rules for pull requests.

## Fetch the sources

The command line is `uv run python -m core COMMAND` (`core/cli.py`); the page [Commands](_generated/cli.md) of the
docs gives the help of each command, generated from the parser. Six commands, run in the order
of the list below (`coverage` after a `build`); a seventh, `nomenclature-page`, writes the page
[Programme and mission changes](nomenclature_changes.md) from the lists of the nomenclature build
([State budget model](state_budget_model.md), rule 1). A change of the nomenclature rows needs
this page written again (`build nomenclature`, then `nomenclature-page`, then commit the page);
`uv run pytest tests/test_nomenclature_builder.py` compares it with a build when the fetched
sources are present and pinned (see the paragraph on the skipped tests below), and skips
otherwise. An eighth command, `version`, records a change of the published tables
([Versions of a dataset](#versions-of-a-dataset)). On a clean clone, start with `fetch --skip-manual`, as in
[Getting started](getting_started.md): plain `fetch` exits 1 until each source of kind `manual`
has its file in `data/manual/`, under the name that the manifest gives (the `filename` parameter
of the download URL, else the last part of its path, decoded); rename or link a file that the browser
saved under another name. That name must be a plain file name: a name with a folder part, an
absolute name, `..` or an empty name stops the load of the manifest with an error that names the
YAML file and the name, and `fetch` refuses it with an error that names the source.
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
  again. Resets and server errors are retried with backoff. A host that gives up after its tries
  (timeout, connection error or HTTP 5xx at each try), or when their time budget runs out
  ([Monthly refresh](#monthly-refresh)), is not asked again in that run: each source
  that needs a file of it is unavailable, the fetch goes on with the other sources and logs one
  error line for each, and `fetch` exits 3 (0 when every source was fetched, 4 on a refusal, 1 on any
  other fetch error). A host that answers HTTP 429 limits the rate of requests
  ([RFC 6585, section 4](https://www.rfc-editor.org/rfc/rfc6585.html#section-4)). When its header
  `Retry-After` says how long to wait, in seconds or as a date ([RFC 9110, section
  10.2.3](https://www.rfc-editor.org/rfc/rfc9110.html#section-10.2.3)), and that wait ends inside
  the time left for the host (571 seconds, less the waits that it already asked for in the run), the
  fetch waits and tries again, and this try counts as one of the 8. Else the host is unavailable
  too: no wait and no other request. The same holds for HTTP 503 with a readable `Retry-After`; HTTP
  503 with none, or with one that is not readable, is retried as any 5xx. The log gives the status
  and the value of `Retry-After`, or says that there is none. `--unavailable PATH` writes
  `{"unavailable": [{"host", "source", "url", "limit"}]}`, sorted by source, on exit 0 (empty list)
  and 3; `limit` is null for a host that did not answer, and `{"status", "retry_after"}` for one
  that limits the rate of requests or asks to wait (`retry_after` is null with no header). The next
  run tries the host again. In the value of `Retry-After`, which comes from the host, each character
  that is not a letter, a digit, a space or one of `,:.+-` shows as `?`, and a text over 80
  characters is cut (`core/fetch/host_limit.py`). A refusal (HTTP 401 or 403, or a web page where
  data was asked for) stops the run with an error that names the host, with no retry, and `fetch`
  exits 4: a new run gets the same refusal. A source of kind `manual` is never downloaded: put the
  file in `data/manual/` (or in `data/raw/<source id>/`). A file of `data/manual/` is checked (not
  empty, SHA-256 of the manifest) before it is copied, so a file that fails the check leaves no
  copy. A file of `data/manual/` that passes the check replaces a copy in `data/raw/<source id>/`
  that fails it; a copy that passes is used with no search of `data/manual/`.
- `extract [table ...]` writes the committed rows of manual sources; see "Committed rows of
  manual sources" below.
- `build [table or dataset ...]` runs the registered table builders on the raw cache and writes
  `data/build/<dataset>/<table>.parquet` (`--build-dir`); for the table `nomenclature` it also
  writes the lists of the build to `data/build/nomenclature/`, which `nomenclature-page` reads. A project registers builders through the
  entry point group `public_money_fr.builders`; with none registered, the command does nothing
  and exits 0. A table that a chosen builder reads (`Builder.reads`) is built too, before it; see
  [Write a project table](project_table.md#read-a-table-of-the-same-build).
- `validate [dataset ...]` reads the files of the build folders back and checks them against the
  schemas, the builders and the manifest, and the sources of the rows against the source ids of
  the file; each problem is one line that names the file.
- `publish`: see Publishing below.
- `coverage [--check]` counts the rows of the built tables `state_budget_lines`,
  `state_revenue_lines` and `state_employment` (read from `--build-dir`) and writes two committed
  summaries to `docs/coverage/` (`--coverage-dir`), each with one column for each year from 2010
  to 2025 and the row count in each cell, 0 where there is no row:
  `rows_by_stage.csv` (one row for each table, stage and budget part) and `rows_by_source.csv`
  (one row for each table and source id that the registered builder of the table reads, so a
  source that gives no row shows as a line of 0). The summaries are committed because the
  documentation build has no built table; run `coverage` after a `build` that changes the row
  counts and commit them, and update the years table of `docs/tables.md` to match
  `rows_by_stage.csv`: `tests/test_tables_page_years.py` fails when the years of a table or of a
  stage on that page differ from the file. With `--check`, nothing is written: the command
  exits 1 and names each
  row that is on one side only, and each cell (table, stage and budget part or source id, year)
  where a committed summary differs from the built tables; a committed file that cannot be read
  back (missing, empty, other columns, a cell that is not a count, a duplicate row) also gives
  exit 1, with the file named, and the other file is still checked. Exit 2 means that the built
  tables cannot be counted: a table file is missing or is not Parquet (the file is named), a
  table has no registered builder in its dataset (the message names both), two counted tables
  have one name (the summaries and the notes key a table by its name, so the counted tables need
  distinct names; the message names the table and both datasets, and the command writes no file),
  or a row has a year outside `YEARS`, a stage or budget part
  that the schema does not list, or a source id that is not a source of its table. A table is
  added to the summaries with one line in `COVERAGE_TABLES` (`core/tables/coverage.py`); a year
  after 2025 is added in `YEARS`, with the source that brings it, because the command stops on
  such a row.
  The page [Coverage and quality](_generated/coverage.md) shows the two summaries, with the notes
  on their cells: see "Notes on the coverage page" below.

A changed pin, or a source whose host was unavailable, blocks only the datasets that read its source,
and the datasets that read a table of those (see below). `python -m core.fetch.pins COMMITTED
CURRENT --report PATH` writes, each time it has read the manifest, both lockfiles, the builders and
the list of `--unavailable` (also when it exits 1), a JSON file: `changed` lists each changed pin
([Changed pins and the series checksum](#changed-pins-and-the-series-checksum)), with its source,
the page of the date of last update and the `datasets` that the run does not publish because of it:
those of the registered builders that read the source, and those that read a table of them (empty
when none does). With `--unavailable LIST`, where LIST is the file of `fetch --unavailable`, the
report also has the key `unavailable`: for each listed source, sorted by source, its `host`,
`source`, `url` and `limit` as LIST gives them, and its `datasets`, found in the same way. `blocked` is the sorted union of the datasets
of the builders that read those sources, without the datasets that only read a table of them: the
commands find those themselves (below), so that the skip line names the table that blocks them. A
source that no builder reads blocks nothing. Without the option, the report has no key
`unavailable`. The check logs each changed pin as a `WARNING` line and exits 0 when that is all it
finds. A file with no committed entry is an `ERROR` line, is not in the report and exits 1 (the
changed pins of that run are still logged and written to the report). A run first removes an old
file at PATH. A lockfile that is missing, an invalid manifest, invalid builders, and a list of
`--unavailable` that is missing, is not JSON or does not have the form that `fetch` writes exit 2
and write no report, because the check cannot tell which datasets to block. `build`, `validate`,
`publish` and `coverage --check` take `--blocked REPORT`, read its key `blocked` only, and skip each
blocked dataset with one line, also when the command line names it or one of its tables; when every
dataset is blocked they do nothing and exit 0 (a fault of the code, such as invalid builders or two
counted tables of one name, still exits 2). A dataset that holds a table that reads a table of a
blocked dataset (`Builder.reads`, also through another reader) is blocked too, in the same run, from
the registered builders and not from the report: the line names the table that blocks it (`finance:
skipped, it reads the table core/macro_fr of the blocked dataset core`), the tables are matched by
dataset and name, and `build` of the reader alone builds no table of the blocked dataset. `coverage
--check` leaves out the tables of a blocked dataset, and `coverage --blocked` without `--check`
exits 2. A file that is missing, is not JSON, has no key `blocked`, has a value that is not a list
of strings or names an unknown dataset exits 2, naming the file, before any work.

The exit codes of each command are listed on the page [Commands](_generated/cli.md#exit-codes).

## Notes on the coverage page

The docs build writes the page [Coverage and quality](_generated/coverage.md)
(`core/tables/coverage_page.py`, called from `docs/conf.py`) from four inputs: the committed
summaries of `coverage`, the notes on their cells, the registered builders with their change notes,
and the source manifest with its traps.

A note on a cell says why the cell is empty, or where its rows come from when a reader could be
misled. It is written by hand in `docs/coverage/cell_notes.yaml`, because a count does not say its
cause and a source id can stand for several files. Each entry has an id and these fields:

- `table`, `stages`, `budget_parts` and `years` (`first`, `last`): the note applies to each cell of
  this block. A cell can have several notes.
- `has_rows`: `true` if the cells have rows, `false` if they are 0.
- `text`: plain text; Markdown markup shows as written.
- The origin, one of the two: `source_gap` (`producer`, and `looked_in`: the files or datasets where
  the data was looked for) or `project_choice` (`reason`). Write `reason` as a sentence with its
  full stop, and `looked_in` without one: the page adds it.

In a change note, a sentence on a limit of the source starts with one label, then the producer and
the file, dataset or site in parentheses: `Source gap` when something is missing (a row, a column, a
label, a value), `Source limit` when the data is there but its form or its figure restricts its
use, `Source error` when a value is wrong. A choice of the project is outside this sentence, and
starts with `Project choice`. `tests/test_change_note_labels.py` checks the form of each label.

Type a dataset id as the word right after `dataset` or `datasets`: `tests/test_change_note_dataset_ids.py` checks that each such id is the dataset id of a manifest entry, or one of the datasets that the project does not fetch, listed in the test.

After a change of the summaries, read the notes again. The docs build stops, and names the note and
the cell, when a note is on a cell that is not in the summary or its `has_rows` is no longer true;
a test (`tests/test_coverage_notes.py`) fails when a cell of 0 has no note. The build also stops
when no builder is registered, when a change note is empty or names a source that is neither a
source of its builder nor of a table that it reads (less the sources that a declaration leaves
out), when a source has no entry in the manifest,
or when a counted table or source is not one of a registered builder. It also stops on the builders that the commands refuse (`check_builders`): a builder of an unknown dataset, two builders of one table of one dataset, and a table name outside the rules (lowercase letters, digits and underscores, a letter first, not a dataset name). It also stops on a table of
the summaries that is not a counted table (`COVERAGE_TABLES`), because the page cannot know its
dataset, and on two counted tables of one name, as the command `coverage` does. The page names each
table `<dataset>/<table>` in its heading and in the list of the intro, and builds the anchors of a
section from the dataset too (`coverage-table-<dataset>-<table>`,
`coverage-source-<dataset>-<table>-<source id>`). A registered builder whose table has the name of a
counted table of another dataset gets its own section, without the counts.

## Notes on the licences page

The docs build writes the page [Licences and attributions](_generated/licences.md)
(`core/publish/licences_page.py`, called from `docs/conf.py`) from the source manifest, the records
of duties (`DUTIES`) and the registered builders. It includes the section "Licence" of the README
between the markers `docs/licences.md includes from here` and `... up to here`, so the licence of
each part of the project is written once; a link of that part must be absolute, because the docs
have no document `LICENSE`. Under each licence of the manifest it says what a person who takes an
input does (`REUSER_ASKS` in `core/publish/licence_duties.py`, next to `DUTIES`, with the section of
the licence text and its link; a licence name with no row stops the build), where the ready credit
text is on the cards, and the sources, each with a link to its catalogue page; the sources with no
declared licence come last. For an input whose licence asks for a change note it names each table
that reads it (`table_sources`) and links the block of the source on the page "Coverage and
quality" (`source_target`). The duties come from the functions of the dataset card (`duties_of`),
and the page adds no rule: a change of what the card must show is made in `DUTIES`, and of what a
reuser must do in `REUSER_ASKS`; change both when a licence changes. Licence names with the same
duties and the same row of `REUSER_ASKS` share one section.
A source that a builder reads under a licence with no record in `DUTIES` stops the build and names
the licence; a source that no builder reads, such as `rbde-2015-check`, is listed with the
statement that no table publishes it.

## Publishing

- `uv run python -m core publish [DATASET ...] [--dry-run]` uploads the built tables of each
  named dataset (core, finance, security or election; all four if none is named), read from
  `data/build/<dataset>/*.parquet` (`--build-dir`), in one commit for each dataset, with a card
  generated from the manifest (`core/publish/publisher.py`, `core/publish/card.py`).
- A publish never deletes a file.
- Before the first upload, a publish (the dry run too) runs the check of `validate`
  (`validate_build`, `core/tables/build.py`) on each dataset that it would send: the datasets of
  the command that the pin report does not block and that have a registered builder. A table file
  that `validate` refuses (the full list of problems is in
  [After a "Data refresh failed" issue](refresh_failed.md#step-publish)) stops the whole publish
  with exit code 2: the command logs an `ERROR` line that says that nothing was uploaded for any
  dataset, then one `ERROR` line for each problem, and uploads nothing, also for the datasets
  whose files pass, because a dataset can read the tables of another one. The step `validate` of
  the workflow stays, so that the issue of a failed run names the step that failed.
- If the dataset holds a table file (`data/*.parquet`) that the publish does not hold, it stops
  before any upload with exit code 2 and names the file, so a publish gives every table of the
  dataset; other files, for example one added by hand, stay and do not block.
- The card has, in this order: the YAML metadata, the title with the summary of the dataset and a
  line `Version: <version>`, `## Links`, `## Tables`, `## Licence`, `## Use the data`,
  `## Versions` (the rule of the numbers, then one entry for each version, the last first, with
  what changed; none for a dataset with no table, see
  [Versions of a dataset](#versions-of-a-dataset)), the extra statements of the dataset
  (each under its own heading, if it has any), `## Inputs`, `## Inputs under CC BY 4.0` (only if an input is under
  it), `## Inputs with no declared licence` (only if an input has none),
  `## Changes made by this project` (with the disclaimers of the licences), `## Glossary` (only if the dataset has entries) and
  `## Contact`.
  - `## Use the data` gives a DuckDB block and a pandas block on the default table of the
    dataset, each with the `hf://datasets/<repo id>/<file>` path of the file that the publish
    uploads (`core/publish/hub.py` builds it), then sentences on Polars, the `datasets`
    library, the tag of a version (`@v<version>`, with the `hf://` path from `hub.hf_path`, and a
    link to `## Versions`) and the pin of a commit. A dataset text may give an example query (`example_query`,
    the query and the sentence that says why it filters, with no path, year or result figure);
    with none, the DuckDB block reads the first rows of the default table.
  - The display name, the summary, the default table, the example query, the glossary and the
    extra statements of a dataset are in `core/publish/dataset_text.py` (`DATASET_TEXTS`). The
    versions are in `core/publish/versions/<dataset>.json`; the publish reads them when it
    builds the card, and stops with exit code 2 and the name of the file when it cannot read it
    or finds no version. A dataset with no
    summary or no display name makes the publish stop with exit code 2, and a test over the
    registered builders fails when the dataset of a builder has no text, no display name, or a
    default table that its builders do not write, so the pull request that adds the first table
    of a dataset adds its text. A summary is two to four sentences, or an opening and one line for
    each table, with no year range and no count. An extra statement is a heading and a text, for
    example about personal data.
  - Display name: English, not the slug, with no wording that suggests an official publication,
    because the Licence Ouverte 2.0 forbids a credit that gives the reuse an official character.
    The card prints it as the YAML key `pretty_name` and as its title.
  - Default table: the table that the viewer of the Hub shows first. Its entry in `configs` gets
    `default: true` and no other entry has it. A default table that is not a table of the
    dataset makes the publish stop with exit code 2.
  - Links: the repository, the documentation and the data catalogue, the same for every
    dataset, so a new dataset adds nothing there. The pull request that adds the first table of a
    dataset adds its link to the section Links of `README.md`, to `docs/index.md` and to the page
    « À propos des données » of the site (`web/pages/a_propos_des_donnees.py`), because the page of
    a dataset with no table shows only a placeholder card. `tests/test_dataset_links.py` fails when
    a dataset of a registered builder misses one of these links. A test fails when a
    docs URL of the card or of a change note names a page with no source file in `docs/`.
  - Glossary: a term and its meaning for each entry of the dataset text, after the change
    notes, which use the terms; no entries, no heading. A meaning that `docs/state_budget_model.md`
    defines says the same as that page.
  - Contact: the "Data error" form and the issues page, the same for every dataset. A test
    fails when the form file of the link is not in `.github/ISSUE_TEMPLATE/`.
  - Tables: file, build date and, for a table with a key, what one row is (one
    row for each combination of its key columns). A shared table takes its key from `KEYS`
    (`core/tables/schemas.py`) and has no sentence if it is not in `KEYS`; a project table takes
    the key that its file stores, and the card refuses a project table with no key.
    The section links the data dictionary page.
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
  - The duties of the licence of each input on the card are recorded once for each licence
    name in `core/publish/licence_duties.py` (`DUTIES`), not in each manifest entry, and the
    card names no licence for them. A duty is a change note (each table that uses the input
    gives one, else the publish stops) or a disclaimer (printed with the changes whenever the
    input is on the card). An empty record says that the licence asks nothing; a licence name
    with no record, an unknown duty or a blank disclaimer makes the publish stop. A second
    input under a recorded licence gets its duties with no new record.
  - Changes: one heading for each table whose metadata has notes (`Builder.changes`, and for a table
    built from other tables the notes of those tables, `table_sources`), then each distinct note of
    the table once, on a line of its own, with the ids of the inputs that it applies to. A note is
    printed escaped, so that the Hub shows the text as the code gives it, except its URLs (`http://`
    or `https://` in any case, or `www.`, up to the next space, `<` or `>`), which stay as written
    so that the Hub makes links of them; the same holds for a glossary entry and the notice of an
    input. A `<` or `>` right after a URL is written as an entity and a `|` inside a URL as `%7C`. A
    character glued to the end of a URL is not handled: write a space after a URL, or end the note
    with it (`escape`, `core/markdown.py`, which the generated pages of the docs use too). Right under
    the heading, before the notes of the tables, the card prints the disclaimer of each licence
    that asks for one (the Eurostat licence), once, with the ids of the inputs that it covers, as `Disclaimer for <ids>: <text>`,
    also when the build keeps the values. An input under a licence that asks for change notes
    (CC BY 4.0, the Eurostat licence) that a table reads with no note for it makes the publish
    stop. A note is static text
    of the code, not computed from the rows of a build, because the documentation build has no built
    table and lists the notes from the code. A fact of the rows goes to a summary of the quality
    report or to a test. A count measured once on the pinned file and typed into a note is allowed:
    a changed pin blocks the publish of the datasets that read its source until a pull request pins
    it, and that pull request reads the note again. `build` refuses a note for a source id that is
    not in the `source_ids` of the builder or of a table that it reads (`Builder.reads`; a source
    that a declaration leaves out is not one), and an empty note, with an error that names the table and the source id. For a table that it reads, a
    builder can declare the sources that it uses (`Builder.uses_sources`): the card then prints the
    notes of those only, and `build` stops when a source that is left out gives a value
    (`docs/project_table.md`, "Declare the sources that the mart uses").
- After the upload, the publish tags the commit of the upload `v<version>`, with the version that
  the card gives (`DatasetText.version`, read from the file of versions), unless the dataset
  already has that tag. It never moves, creates again or deletes a tag, also when the data
  changed. It reads the tags and creates the missing one also when the content did not change, so
  a tag that failed once comes with the next run, on the last commit of the dataset, which holds
  the same version. A dataset with no version gets no tag. If the Hub refuses the tag or its tags
  cannot be read, the data stays published: the command logs an `ERROR` line that names the
  dataset and the tag, goes on with the next dataset, and exits with code 1 ([After a "Data
  refresh failed" issue](refresh_failed.md#step-publish)). A failed tag is not a `PublishStop`,
  because it comes after the upload. If the data changes before the next run, the tag goes on the
  second upload of the version, which has the same tables and columns. The publish tags only the
  version of the card: a tag of an older version that was never created stays missing, and a
  person can create it on the commit of the first upload of that version.
- A second publish of the same content creates no commit, unless a file of the upload is missing
  from the dataset (for example deleted by hand): that file is uploaded again, even when the
  content did not change. A file changed by hand but still present is not detected.
- Before any write call, a real run sends the exact text of the `README.md` of the upload to
  the YAML check of the Hub (`core/publish/card_check.py`; it sends no token). If the Hub
  rejects the YAML (HTTP 400), the publish of that dataset stops with exit code 2 and logs an
  `ERROR` line that names the dataset and holds the message of the Hub, the command goes on
  with the next dataset, and, after a fix of the card in a pull request, a run started by hand or
  the next scheduled run publishes it
  ([After a "Data refresh failed" issue](refresh_failed.md#step-publish)). The check reads the
  YAML only, not the body, and a value outside the Hub lists gives a warning that does not stop
  the publish. A timeout, a network error or another HTTP error of the check is not caught and
  no write call is made.
- `--dry-run` prints the files, the version and the card and makes no network call, so it makes no
  check; it does not read the dataset, so it shows neither a refusal, an unchanged hash nor a
  missing tag, and it does not show a rejection of the Hub.
- A network or Hub error ends the command with the error of the library and a non-zero exit code,
  except an error of the tag after the upload (above).
- A real run reads the token from the `HF_TOKEN` environment variable only; it is a GitHub
  Actions secret.
- A dataset with no registered builder is skipped with a notice, so the command goes on.
- There is no filter by table: a publish gives every table of the dataset.
- A publish, the dry run included, also reads the lockfile (`--lock`, `sources.lock.json` by
  default) and stops with exit code 2 when the pinned checksums of an input do not match its date
  of last update: the manifest field `last_update.files` holds the SHA-256 of each file that the
  date was read for, and the publish compares it with the lockfile (with the manifest `sha256`
  for a manual file) in `core/publish/freshness.py`. A file that `last_update.series_sha256`
  names is compared by its series checksum instead
  ([Changed pins and the series checksum](#changed-pins-and-the-series-checksum)). Nothing is
  uploaded. The error names the source, the files, the cause for each file and the advice for it
  (run the fetch again when the lockfile has no series checksum for a file that the date records
  one for; for any other cause, read the date again at `last_update.url`). What to do after such a
  stop: [After a "Data refresh failed" issue](refresh_failed.md#step-publish).

## Versions of a dataset

Each dataset that has tables has one version, `MAJOR.MINOR.PATCH`, from
[Semantic Versioning 2.0.0](https://semver.org/spec/v2.0.0.html), where the public API is the
tables and their columns. A dataset with no table has none. The first version of each dataset is
0.9.0, also when it gets its first tables later. The version of a dataset is the one of the last
entry of `core/publish/versions/<dataset>.json`, which holds for each version the text of what changed for
a reader and the shape of the tables at that version: for each table its key, and for each column
its type in the Parquet file (`core.tables.writer.arrow_type`, so `Int8` and `int8` are both
`int8`), whether it accepts empty cells and its allowed values. The code reads the version from
there (`core/publish/versions.py`, `core/tables/shape.py`).

| Change | Number, from 1.0.0 on | Number, before 1.0.0 |
| --- | --- | --- |
| A table, its file or a column is removed or renamed; the type, the unit or the meaning of a column changes; a column starts to accept empty cells; an allowed value is removed or renamed; the key of a table changes | major | minor |
| A table, a column or an allowed value is added; a column no longer accepts empty cells | minor | patch |
| The project corrects what its own processing made wrong (a value, a row that is missing, a row that must not be there), with the same tables, columns and allowed values | patch | patch |
| Rows that a source adds, corrects or removes, a new source, rows that the project left out by choice and now loads, new texts of the card | none | none |

Before 1.0.0, the tables and columns can still change: *"Major version zero (0.y.z) is for initial
development. Anything MAY change at any time."* (Semantic Versioning 2.0.0, item 4). Such a change
still gets a new version, so that a reader sees it: 0.9.0 goes to 0.10.0 when the change can break
the code of a reader, and to 0.9.1 for each other change. An addition does not raise the second
number, so that a rise of it always tells a reader to look at their code
([Cargo](https://doc.rust-lang.org/cargo/reference/semver.html) reads the versions before 1.0.0 in
the same way).

Version 1.0.0 of a dataset comes after the review of its data, and it needs no change of the
tables. Run `uv run python -m core version <dataset> --note "..."` with a sentence that says what
1.0.0 means for a reader, then write `1.0.0` in `version` of the new entry, because the command
gives the smallest number.

When a pull request changes a table, a key, a column, its type, its empty cells or its allowed
values, ask: does the card of the dataset on Hugging Face give the version of the last entry? (The tag
`v<version>` of the dataset also shows it, but a version is published when the card gives it, also
when its tag is missing, see [Publishing](#publishing).) If it does, the version is published: add an entry (1 and 2 below). If it does not, the version is not
published yet: complete that entry (3, then 2).

1. Run `uv run python -m core version <dataset>`. It compares the tables of the code with the last
   entry and adds an entry with the smallest number that the change needs, with one line for each
   change. A table that the pull request adds to a dataset with no version gives it version 0.9.0.
2. Write in the entry, in `core/publish/versions/<dataset>.json`, what changed for a reader. For a
   renamed column, give the old and the new name (`--note`, or by hand): the command sees a
   removal and an addition, which needs a major version (before 1.0.0, a minor one). A change of
   the unit or of the meaning of a column that keeps its name and its type, and a correction of values, are not seen: run
   `uv run python -m core version <dataset> --note "..."`, which gives a patch version, and for a
   change of unit or meaning that needs a larger number edit `version` of the new entry by hand.
3. Add `--update-last` to the command: `uv run python -m core version <dataset> --update-last`. It
   completes the last entry and adds no other. It compares the tables with the version before
   that entry, the only one that a reader saw, so a line that the new shape makes false goes, a
   line that you wrote stays, and a new change adds its line; the first version keeps its lines and
   takes the new shape. Its number rises only if the change needs it, as compared with the version
   before it, and never falls: after a change that is undone, lower `version` by hand. When the
   tables equal the version before again and no line is left, the command removes the entry. Read
   the lines again after each run: a generated line that you edited by hand can hide a later change.
   The command works offline and does not read the tags of the Hub, so it cannot know that the
   version is published: on a published one the change would be
   rewritten in the history, and only the diff of the pull request shows it.

`tests/test_versions.py` (`test_the_versions_of_each_dataset_match_the_tables_of_the_code`) fails in
the CI when the tables of the code differ from the last entry, when a number is too small for the
change that its entry records (a larger number passes), when the first version is not 0.9.0, when a
version does not rise, when an entry says nothing of what changed, or when a dataset with tables
has no entry. The message names the dataset, the table and the column, the smallest number and the
file to edit. An allowed list that appears or disappears counts as minor, and the check does not
see a value dropped at the moment a column gets its first list, or when a list is removed in one
version and comes back shorter in a later one. The check does not see a change of the meaning or of the unit of a column, a
correction of values, a change of the path of a file, or an entry of a published version that a
person rewrites in place of adding one; the review sees the last in the diff.

## Changed pins and the series checksum

A changed pin is a file whose SHA-256 differs between the committed lockfile and the lockfile that
a fetch wrote, unless both entries hold the same series checksum (`core/fetch/pins.py`).

A source of kind `archive` reads the series of `access.series` in a file that holds other rows
too, so a change of those rows changes the SHA-256 of the file and not the lines that the project
reads. Its files get a series checksum:

- The value is the SHA-256 of the first line of the file (the header) and of each line whose first
  field (the bytes before the first `;`) is one of `access.series`, in the order of the file, each
  without its line end (`\r\n` or `\n`) and followed by `\n` (`core/fetch/series.py`). The file is
  not decoded. The header counts because a value is read by the position of its column, and the
  header gives the year of each column.
- The fetch writes it as `series_sha256` in the lockfile entry of each file of a source of kind
  `archive`, also for a file that it takes from the cache. When the file has no line for a listed
  series, the fetch writes no value and logs a warning that names the source, the file and the
  missing series.
- The pin check: a file whose SHA-256 differs but whose two entries hold the same series checksum
  gives one `INFO` line and is left out of the report of the pin check, so the issue "Pinned
  source changed upstream" does not list it; the publish check below still applies. When either
  entry has no series checksum, the SHA-256 alone decides.
- The publish (`core/publish/freshness.py`): for a file that `last_update.series_sha256` names, it
  compares that value with `series_sha256` of the lockfile entry, not `last_update.files` with the
  SHA-256, and a lockfile entry with no value does not match. A mismatch stops the publish, and the
  error gives the cause and the advice for each file
  ([After a "Data refresh failed" issue](refresh_failed.md#step-publish)).
- A builder of a source of kind `archive` reads only the header and the lines of `access.series`,
  because a change of the other lines can pass both checks: a builder that read them could publish
  data whose date nobody read again.

### A file read by periods

A file that holds one value for each period (a month, a quarter or a year) gets a new period at
each update, so its SHA-256 changes while the periods that a person read do not. A source of kind
`attachments` or `url_file` names the form of such a file, and the last period that a person
read, for each file key:

- `access.periods` maps a file key to the name of a form of `core/sources/periods.py` (for
  example `smb_month_columns`, the State budget files of the monthly situation, and
  `smb_year_columns`, the files of the totals by legislative text of the same dataset); an
  unknown name stops the load. `last_update.through` maps the same key to the last period read,
  and the form of the file checks that it is a period of that form (`2026-10` for a month,
  `'2025'` for a year, in quotes because YAML reads `2025` as a number and the load wants a
  text); whether the file has that period is known at the fetch, which then warns. The load
  refuses a `through` for a file that names no form. A file of the same entry that names no form
  is checked by its SHA-256, as before.
- The other forms are `insee_sdmx_periods` (an Insee SDMX-ML answer, by month `2026-10` or by
  quarter `2026-Q3`) and `eurostat_sdmx_csv_periods` (a Eurostat SDMX-CSV answer, by month). A
  form keeps every attribute or column of the answer and leaves out only the fields that move at
  each update with no change of a value (`LAST_UPDATE` and `OBS_REV` of Insee, `LAST UPDATE` of
  Eurostat; the `left_out` field of the form gives each with its reason). So a changed unit or a
  changed status of a period read is a change. An observation column of a Eurostat answer that
  the form does not know (it knows `OBS_FLAG`, `CONF_STATUS` and `OBS_STATUS`) reads as a label
  of the series: when it appears, the checksum changes and the pin check blocks, and a value that
  differs from one period to another splits the series. A series with no observation for a
  period that another series has reads as no value for it, and a series with no observation up
  to `through` is left out (it holds no data read for the pinned periods; a later change still
  shows, because the series appears or goes).
- The URL of such a file asks for all periods or for a fixed `startPeriod`, never
  `lastNObservations`, whose window moves at each update.
- The checksum is the SHA-256 of the labels and of the periods up to `through` (and, for an SDMX
  answer, of the attributes kept of each observation), as text and in a fixed order (by line,
  then by period), so another order of the same values is not a change.
  The fetch writes it as `series_sha256` in the lockfile entry, also for a file taken from the
  cache, and `last_update.series_sha256` holds the value that a person read. The pin check and
  the publish compare it as they compare a series checksum, and their messages name the form and
  `through` instead of `access.series`.
- A later period changes the SHA-256 of the file but not this value, so it blocks nothing. A
  changed value of a period up to `through` changes it and blocks, because the date of last
  update that a person read no longer holds for it.
- Fail closed: when `through` is not set, the form cannot read the file, or the file has no
  period `through`, the fetch writes no value and logs a warning that names the source, the file
  and the reason. The pin check then compares the SHA-256 alone, and the publish stops while
  `last_update.series_sha256` names the file.
- A builder of such a file reads its periods through the form (`PeriodForm.read`), with the same
  `through`, and no period after it, because nobody read the date of last update of a later one.

## Monthly refresh

The diagram gives the path of one run when no step breaks. Its question is asked for each dataset. A
dataset is also skipped when it reads a table of a skipped dataset: `finance` reads tables of
`core`, so a source that blocks `core` blocks both. A changed source or an unavailable host opens its
issue and turns the run red, also when no dataset reads the source.

A step that breaks opens the issue "Data refresh failed" too:
[After a "Data refresh failed" issue](refresh_failed.md) gives the action for each step. When a step
before `publish` breaks, the run publishes nothing. The site is built again after each run on
`main`, red or green. The rules and the edge cases are in the text below the diagram.

<!-- docs/diagrams.md includes from here -->
```mermaid
%%{init: {"flowchart": {"nodeSpacing": 20}}}%%
flowchart TB
    accTitle: One run of the monthly refresh
    accDescr: The job test fetches the files, checks the pins and runs the tests. Then the job refresh fetches and checks again. A dataset whose sources are unchanged and available is built, validated and published. Any other dataset is skipped and keeps its last published tables. A changed source opens the issue Pinned source changed upstream, and a person pins the new file in a pull request, then starts a run. An unavailable host opens the issue Data refresh failed, and a person starts a run later.
    start(["First day of the month,<br>or a person starts it"])
    test["Job test:<br>fetch, pin check, tests"]
    check["Job refresh:<br>fetch, pin check"]
    ask{"Dataset with<br>a source changed<br>or unavailable?"}
    publish["Same job:<br>build, validate,<br>publish"]
    done(["Tables on<br>Hugging Face"])
    skip["Dataset skipped:<br>it keeps its last<br>published tables"]
    changed[/"Issue:<br>Pinned source<br>changed upstream"/]
    failed[/"Issue:<br>Data refresh<br>failed"/]
    pin(["Pin the new file<br>in a pull request,<br>then start a run"])
    again(["Start a run<br>later"])
    start --> test --> check --> ask
    ask -->|"no"| publish --> done
    ask -->|"yes"| skip
    skip -->|"source<br>changed"| changed --> pin
    skip -->|"host<br>unavailable"| failed --> again
    classDef command fill:#1b2030,stroke:#7c8290,color:#ffffff
    classDef file fill:#f1f2f4,stroke:#7c8290,color:#1b2030
    classDef place fill:#c6ccd5,stroke:#474d5c,color:#1b2030
    class test,check,publish command
    class ask,skip,changed,failed file
    class start,done,pin,again place
```
<!-- docs/diagrams.md includes up to here -->

The workflow `.github/workflows/data-refresh.yml` is set to run on the first day of each month and
by hand ("Run workflow"). Its state (enabled or disabled) is a repository setting, not a file: read
it on its [page in the Actions
tab](https://github.com/tryph0n/public-money-fr/actions/workflows/data-refresh.yml). It has three
jobs: `test`, `refresh` and `upstream-change` (the last one runs only when a pin changed). The job
`test` has no secret: it installs the runtime dependencies only, fetches with `--skip-manual`,
checks the pinned files and saves `data/raw` in the Actions cache, under a key made of the run id
and the run attempt. Only then does it install the development dependencies and run
`pytest -m 'not browser'` on the files that it fetched (it installs no browser, so the tests that
start one are left out; the workflow `ci.yml` runs them): a cache cannot change after its save, so a
development tool cannot write into it. Before the tests, it puts the committed
`sources.lock.json` back, because the fetch rewrote it and a test compares the lockfile with the manifest. No job of this workflow or of
`hf-publish-check.yml` restores a cache of packages (`enable-cache: false` for `setup-uv`), because
CI shares that cache and runs the development tools. The job `refresh` runs only after `test`
passes: it restores that cache, then runs `fetch` and the pin check again, runs `build`, `validate`
and `publish` for all four datasets, then the coverage check, with the runtime dependencies only.
The pin check writes the report of the changed pins and of the unavailable sources (`--report
"$RUNNER_TEMP/pins.json"`), and `build`, `validate`, `publish` and the coverage check read it with
`--blocked`, so a changed pin or an unavailable host blocks only the datasets that read its
source, and the datasets that read a table of those (see the paragraph on an unavailable host, below). Each source is downloaded once per
run attempt: `fetch` keeps a restored file whose bytes match the lockfile and downloads a file that
is missing or differs, so a cache that is missing or not restored costs a download and never stops
the run. A re-run of only the job `refresh` finds no cache for its new attempt, so it downloads the
sources again. The key has no fallback key, so a run never reads the files of an earlier run: such
files would hide an upstream change from the pin check. The runner has no copy of a file downloaded
by hand, so the fetch skips each source of kind `manual` with a notice that names it; its rows come
from the committed rows, and the tests that read such a file are skipped. A test that reads a raw
file also skips when the SHA-256 of that file is not one of `last_update.files` of its source (the
file changed upstream and `last_update` does not record it yet), or when the file or the
`last_update` is missing; `pytest -rs` gives the source and the file. The workflow only reads the
repository (`contents: read`, `issues: write`); it never commits. A green run means every remote
source was fetched, no pin changed, the tests passed, the tables were built and validated, and
`publish` gave each dataset its tables, and the committed coverage summaries match the built tables;
a dataset with no registered builder is skipped with a notice. A changed pin does not turn the job
`refresh` red, but it turns the run red: see the step `upstream` below. The tests run on each run of
the workflow, not on each pull request, because CI has no raw cache.

The check compares the lockfile that the fetch wrote with the committed one (`python -m
core.fetch.pins`) and reports each changed pin
([Changed pins and the series checksum](#changed-pins-and-the-series-checksum)). A source with no
committed entry fails the step `pins`: the run publishes nothing and fails with the source and the
file. What to do then: [After a "Data refresh failed" issue](refresh_failed.md#step-pins). A
changed pin is not a failure of the step: see the next paragraphs.

The step `upstream` of the job `refresh` reads the report of the pin check. It
runs after the coverage check, also when `build`, `validate` or `publish` failed, because the
change upstream is true in any case, and not when `pins` failed or did not run. When the report
lists no changed file and nothing in `later_periods`, it does nothing; when it lists only files
in `later_periods`, it only adds their lines to the summary of the job (see the paragraph on a
file read by periods, below). Otherwise it writes the output `message` of the job
(the number of changed files and the blocked datasets), adds a table to the summary of the job
(one row for each changed file: source, file, blocked datasets, page of the date of last update),
and opens the issue "Pinned source changed upstream", with the label `upstream-update` (created
when missing), or comments on the open issue of that title. The body gives, for each file, the
old and the new SHA-256, the datasets that the run did not publish and the page where the date is
read; the steps for a person (read the date again, fetch the new file with `--force` and check it,
update `last_update` and the entry of `sources.lock.json` in one pull request, after the merge start
the workflow by hand to publish the blocked datasets at once, as the workflow has only the triggers
`schedule` and `workflow_dispatch`, else the next scheduled run publishes them unless a pinned file
that they read, the same or another, changed in between, then close the issue); and the link of the
run.
While the issue is open, each run adds a comment. The step fails (and a failure
opens "Data refresh failed") when the report is missing or invalid, or when a `gh` call fails.
The job "Pinned source changed upstream" (`upstream-change`) runs when that output is not empty,
also after a failed `refresh`, and fails on purpose with an error annotation that holds the
message, so that the run is red and the notice of a failed run is sent; the job `refresh` stays
green when nothing in it broke. The notice does not tell a changed pin from a broken step: the
name of the failed job and the issue that the run opened do. A cancelled run reports nothing, and
the next run reports the change again, because the committed lockfile did not change. When the
job `test` fails, `refresh` does not run, so the change is reported at the next run that passes
it. The report is made by `report-upstream-change.sh` (text: `core/fetch/upstream.py`) and the
issue is opened by `open-or-comment-issue.sh`, which "Report the failure" uses too.

A file read by periods ([Changed pins and the series
checksum](#changed-pins-and-the-series-checksum)) whose SHA-256 changed while its period checksum
did not gives no changed pin: the pin check logs an `INFO` line and lists the file in the key
`later_periods` of the report. The step `upstream` then adds one line to the summary of the job
(source, file, `through`), under "Pinned file changed after the periods read". Such a file sets no
output `message` and opens no issue, so when no other pin changed, the job `upstream-change` does
not run: nothing needs to be done at once. The line means that the file changed after `through` (a
later period) or in a field that its form leaves out of the checksum (such as `LAST_UPDATE`), so
that the tables of the file stop at `through` until a person pins later periods. To pin them, read
the date of last update at the page of the source and check the new periods, then follow the steps
of a changed pin of a file read by periods ([After a "Data refresh failed"
issue](refresh_failed.md#a-changed-pin-the-issue-pinned-source-changed-upstream)): a forced fetch of
the source, the new date and SHA-256 in `last_update`, the new `through`, a second fetch, and the
new `series_sha256`, in one pull request with the lockfile, when the data are worth the work. Until
then the run publishes as before. A file of a source of kind `archive` whose series checksum did not
change gives no line, because its builder reads all the lines that the checksum covers.

A host that did not answer or that limits the rate of requests (see `fetch` above) does not stop the
run, unless the step `fetch` passes its time limit (see below). Each fetch of the workflow writes
its list with `--unavailable "$RUNNER_TEMP/unavailable.json"`, and `allow-unavailable.sh` makes the
step `fetch` pass on exit 3 as on 0, and fail on any other exit code. In the job `test`, a test of a
file of an unavailable source skips, because the file is missing. In the job `refresh`, the pin
check reads the list (`--unavailable`) and blocks the datasets that read a listed source, so
`build`, `validate` and `publish` skip them and the datasets that read a table of them, and publish
the others. A blocked dataset keeps its last published version, if any, and the fetch leaves the
lockfile entries of an unavailable source as they are. The step `unavailable` (`python -m
core.fetch.unavailable`) runs after `upstream`, with the same condition: it logs one `ERROR` line
for each unavailable source of the report, with the host, the source, the blocked datasets ("none"
when no registered builder reads the source) and the answer of a host that limits the rate of
requests (these lines come first, because the issue shows the first line only), and fails when there
is one, so that the run is red and opens or comments on "Data refresh failed", which names the host
([After a "Data refresh failed" issue](refresh_failed.md#step-unavailable)). A report that is
missing or cannot be read fails the step too, because the step `pins` passed and wrote one. The
workflow writes nothing to the repository, so the next run asks the host again and publishes the
blocked datasets when the host gives the files and no pin changed. Each job fetches, so a host can
answer in one job and not in the other. When it answers only in the job `refresh`, its datasets are
published although the tests of its files skipped in the job `test`; the pin check of `refresh`
checks their files as in any run. When it answers only in the job `test`, the job `refresh` keeps
the file that `test` saved in the cache when its bytes match the lockfile, with no request; a file
that differs is asked again, and its source is then unavailable.

The step `coverage` of `refresh` runs `python -m core coverage --check` on the tables that the run
built, after `publish`: when a refresh changes a row count, the committed summaries of the [coverage
page](_generated/coverage.md) are stale, and the run fails at this step. The failure leaves the
publish as it is; the workflow writes no file, and a person commits the new summaries in a pull
request ([After a "Data refresh failed" issue](refresh_failed.md#step-coverage)). The check covers
the row counts, not the notes of the page.

A failed step of the job `test` or `refresh` opens the issue "Data refresh failed", which names the
step, the host and the error line. Each step that fetches, tests, builds, validates, publishes,
checks the coverage, reports a changed pin or lists the unavailable sources has its own time limit
(`timeout-minutes`), and the limits of a job add up to less than the limit of the job, so a step
that hangs fails as a step and opens the issue; a job that GitHub cancels at its own limit opens no
issue. The step `fetch` of each job has a limit of 25 minutes, so that it ends by itself, with its
list and exit code 3, when two hosts do not answer. `HttpClient` (`core/fetch/http.py`) gives the
tries of one URL a time budget: the time of 8 tries that each end at one timeout of 60 seconds, plus
91 seconds of waits between them, 571 seconds. Each address of a host gets 60 seconds or the time
left in the budget, whichever is shorter, and each later wait of a connection gets 60 seconds or the
time that was left when it connected. So a host that does not answer, or that accepts a connection
and sends nothing, costs at most 571 seconds plus the time of one name lookup, whatever its number
of addresses. The waits that one host asks for with `Retry-After` add up to at most 571 seconds in
one run, for all its files (`fetch` above), and they shorten the time budget of each later URL of
the host, down to one timeout of 60 seconds. So a host that asks for waits and then gives its files
costs at most 571 seconds of waits, and one that then stops answering costs at most 631 seconds in
all. A host that already asked for waits, or whose tries last longer than one timeout, can get fewer
than 8 tries: for example one with two addresses that do not answer before one that resets the
connection, or a file whose transfer lasts some minutes and breaks. Two hosts cost 1142 seconds, and the other sources about 3 minutes, so about 22 minutes in
all. A test runs `fetch` on two hosts with four addresses each that do not answer, and compares its
time with the limit of the step in the workflow. Another does the same for a host that asks for 571
seconds of waits and then stops answering, and a second one that does not answer: 1202 seconds, so
about 23 minutes with the other sources. The budget does not bound a host that sends its file
slowly, because the timeout covers each wait, not the whole transfer; and three or more hosts may
not answer: the step can then pass its limit, and the run publishes nothing. The issue of a step
that passed its limit says so, and gives the last line of its log; if the command fails in the
seconds after the limit, the issue gives its error line instead. While that issue is open, a later
failure adds a comment to it. A manual run with the input `force_failure` forces a failure to test
this. A manual run with the input `force_pin_change` sets the SHA-256 of the source
`plrg-2024-execution` to a value that no file has in the copy of the committed lockfile, so that the
run shows a changed pin (the dataset `core` is blocked) and opens or comments on "Pinned source
changed upstream", whose body names the forced source and says that the issue does not show whether
this source changed upstream (a run without the input shows it), while any other source in the list
really changed. The workflow and `hf-publish-check.yml` share the concurrency group `hf-publish`, so
two runs never write to the datasets together.

GitHub disables scheduled workflows of a public repository after 60 days with no activity in
the repository ([documentation](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows)).
A run that does not start opens no issue. How to turn the schedule on again:
[Turn the monthly schedule on again](enable_schedule.md).

## Site deploy

The workflow `.github/workflows/pages.yml` builds the static site (`python -m web.build`) and
deploys it on GitHub Pages, at <https://tryph0n.github.io/public-money-fr/>. It builds and deploys
the site after a run of `CI` that was a push on `main`, passed, and ran on the last commit of
`main`; after each run of `data-refresh` started by its schedule or by hand on `main`, whatever its
conclusion, because a run fails after the publish when a host was unavailable; and by hand on
`main`. A run of `CI` or `data-refresh` on another branch than `main` starts no run of it
(`branches: [main]`); after any other run on `main` (a failed `CI`, an older commit, a pull
request from a fork branch named `main`) its jobs are skipped. Its jobs `build` and `deploy` have
the same conditions, on the event, the branch, the repository and the commit of the run that
started it, because `workflow_run` also follows the runs of pull requests. The job `build` reads
the repository and installs the runtime dependencies only, with no package cache; the job `deploy`
runs no code of the repository. A failed build deploys nothing, so the last site stays online.

The job `report` opens the issue "Site build or deploy failed", or comments on the open one
(`.github/scripts/report-site-failure.sh`, which shares `open-or-comment-issue.sh` with
`data-refresh`), when `build` or `deploy` ends with `failure`, so that a Hub that does not answer
or a mart that cannot be read does not leave the site at its last build with no one told. It is
the only job with `issues: write`, it has the start checks of `build`, and it checks out the
default branch, not the commit that `build` built, because it holds that token. A step that passes
its own `timeout-minutes` fails and is reported; a job that passes its own limit is `cancelled`
and is not. So each step has a limit and the limits of a job add up to less than the limit of the
job, as in `data-refresh`. The limit of the build step (10 minutes) leaves room for the retries on
one file that does not answer (up to about 8 minutes), so that the loader ends with its own error,
which names the cause; a Hub that is slow on several files can pass the limit, and the step then
fails with no such error. `actions/deploy-pages` fails by itself after 10 minutes (its `timeout`
input). A `cancelled` job is not reported (a person stopped the run), nor a `skipped` one
(`deploy` after a failed build, which `build` already reported; `build` for a start that is not
allowed).

The build reads the marts that the pages name from Hugging Face (see [Marts of the
site](#marts-of-the-site)). `CI` also builds the site with the runtime dependencies only (job
`site`), so that a page that imports a dev-only package fails before the merge, and checks the
workflow files with actionlint (job `workflows`). `workflow_run` names a workflow by its `name`
(`CI`, `data-refresh`): a rename stops the deploys, and a test of `tests/test_pages_workflow.py`
fails first. The setting "Source: GitHub Actions" of Pages and the environment `github-pages`
(deploys from `main` only) are repository settings, not files. A run started by `workflow_run` runs
on `main` whatever the commit that it builds, so the rule of the environment does not check that
commit: the conditions of the jobs do. A `CI` run of a commit that is no longer the last of `main`
deploys nothing; the `CI` run of the newer commit deploys it once it passes. A re-run of an old run
of `pages` uses the commit of that run and deploys it again: to deploy the last commit of `main`,
run `pages` by hand.

## Pages, header and tabs of the site

`web/catalog.py` lists the pages and the header: the home page, then each entry of the header, a page
or a project. A project (`web.model.Project`) is a name and its pages in the order of its tabs; the
pages of « Finances publiques » are listed once, in `web/pages/projects.py`. The tabs, their
numbers, the header link and the browser title of a page come from that list. Each page of a
project names the colour of its folder in `Page.folder`, a key of `web.theme.FOLDERS` that no other
page of the project has; the build refuses a page with no question, no key, an unknown key or the
key of another page. The build writes the pages of this list and no other. To add a page to a
project, add its module in `web/pages/`, its entry in `web/pages/projects.py` (and a folder colour
in `web/theme.py`) and its URL in the list of `tests/site_support.py`. That list is typed by hand, so
that a page that leaves the catalogue by mistake fails a test. The title of a page is its name in
the tabs and in the links of the other pages; its heading, for a page of a project, is its
question, the `h1`. The browser title is the name of the page, then the name of the project, then
« Argent public ».

The head of each page holds what a social network or a chat shows for a link of the page
(`web/share.py`), in the tags of the [Open Graph protocol](https://ogp.me/): the type `website`, the
address of the page, the browser title, a description and [the image of the
site](#the-image-for-shared-links). The description is the question of the page. A page that has no
question sets `Page.description`: one sentence that stays true when the data change, so with no
figure. A page that shows no data yet sets it too, because its question alone promises data.

A page that shows no data yet says so with `under_construction` (`web/pages/construction.py`), and
its `Page.description` starts with the same words. Remove both when the page gets its first mart: a
test of `tests/test_site.py` fails when a page reads a mart and still says that it is in
construction, and one of `tests/test_share.py` when only one of the two says it.

A section with much of its own (names, drawing rule, table) has its own module beside the page, which
calls it: `web/pages/budget_flows.py` gives a section of « Recettes et solde budgétaire » (the chart
of the flows, then two folds: its table, and the words that it uses), its control and its downloads, and
`web/pages/depenses_effectifs.py` gives the section on the staff of « Dépenses ».

The home page shows the folder of each page of each project, one under the other, from the list of the
project and from the summary of each page ([The summary of a page](#the-summary-of-a-page)). Its own
module, `web/pages/home.py`, holds only its title and « Le reste du site ». It says that a page is
in construction until the page names a mart.

`README.md` (section Status) and `docs/index.md` say which projects show data and which do not yet.
Change the two texts in the pull request that gives a project its first data: no test checks them.

The pages « Cohérence du budget voté » and « Cohérence de l’exécution » show the same three rules, A, B
and C, each page in its own order ([Test 2: the voted budget](test_2_voted_budget.md), [Test 3: the
execution](test_3_execution.md)). Each rule has its own module in `web/pages/rules/`, with the marts
and a function `part(marts, test)` that both pages call with the test that they show. It returns a
`Part`: the section (a plain heading and its blocks), the folds, the caveats of the block « Avant de
comparer » and, for the first rule of the page that has one, the summary. A rule whose mart is not
published still gives its section and its fold, with the message of `NOT_PUBLISHED`, so that its
old address (`#regle-a-les-engagements`, `#regle-b-l-arithmetique-de-la-dette`,
`#regle-c-le-realisme-des-previsions`) opens a place on both pages. `web/pages/budget_tests.py` puts the
parts together: the sections, then « Avant de comparer », then the folds.

The header links the projects and the other pages as plain links, with no script. The tabs of a
project are an ordered list of links in a `nav` on each page of that project; the tab of the page has
`aria-current="page"`, and the list is never a `tablist`, because each tab is a link to another
page. The theme switch is in the footer. A row of tabs takes as many tabs as fit with their longest
word whole, then the next tab goes to a new row, so a ninth tab needs no change of the style sheet.
Each number and each name holds two hidden copies of itself (`data-text` in `page.html`), one in the
weight of the current tab and one in the weight of the others. A tab keeps the size of the wider one,
current or not, so the row has the same height on each page and the title does not move.

### The frame of a page

`page.html` gives a page one of three frames, from its place in the catalogue:

- A page of a project: `.folder`, a band in the colour of its tab as wide as the window, with the
  question, the contents and the first sheet (the opening), then `.parts`, the rest of the page on
  the desk.
- The home page: `.home`, its title on the desk, then the folders of the project, then `.parts`.
- Any other page: `.plain`, one sheet with the outline of a folder.

A chart, a table and a list of entries each lie on a `.sheet`, which `blocks.html` writes. Put no
control, no data colour and no second text straight on `.folder`: `tests/test_browser_frame.py`
fails on each page that does. The three elements are as wide as the window, and `--edge` is the
space at their two sides, so their contents line up. A child of a frame or of a section stops at the
length of a line of text; a part that needs the whole width sets `max-width: none` in its own rule.

The same test file reads each page of the catalogue, with its folds open, at the widths of the
design, with no script, with the browser font at 200 % and with the text spacing of WCAG 2.2, 1.4.12.
It fails on a page that scrolls sideways, on a text that leaves its box or covers another one, on a
control under 24 px, and on a focus ring that is cut. A new page is read with no new test. Give a
breakpoint in `em` and not in `px`, so that a larger browser font gives a page the layout of a
narrower screen.

The name of the site is `SITE_NAME` in `web/model.py`. The home page, the `<title>` of each page, the
name at the top of the page and the footer read it there.

### The summary of a page

Each page of a project ends with the folder of the next one, and the last page with the first
(`web/folders.py`). The home page shows all of them. A folder shows the question of its page, then
its `Content.summary`: the answer, the small drawings, and a link to each table that
has the values. A page writes its summary in its own `content`, and no shared file changes:

```python
paid = [(year, billions(amount)) for year, amount in executed]
Content(
    summary=Summary(
        f"En {last_year}, l’État a dépensé {number(last_amount, 1)} Md€.",
        drawings=(
            small_bars(paid, "spending", "Dépensé", unit="Md€", system=SYSTEM, broken=BREAK),
        ),
        exhibits=(spending_chart,),
    ),
    ...
)
```

- The answer repeats figures of the page, so take both from one computation: `last_amounts` in
  `web/pages/finances_publiques.py` gives the summary. It names the year and the
  accounting system, and gives each sign in words ([Wording rules](wording_rules.md)).
- `small_bars` and `small_lines` (`web/small_chart.py`) draw an SVG at the build. They write the
  notes under the drawing from the values: the unit, the years, the accounting system, the break, a
  forecast, a missing year, a gap of zero. A drawing holds no colour; `style.css` gives the one of its
  concept. Amounts that a reader compares take the same `ends`, so that they have one scale.
- `exhibits` holds the charts or the tables of the page that have the values of the drawings: one for
  all the drawings, or one for each. The folder links the table of each; of several links, each one
  starts with the name of its drawing (« Recettes nettes : voir le tableau de 2013 à 2025 »), for the
  number of a table means nothing on another page. The build stops when one is not on the page, or
  when a drawing has none.
- A folder shows the question alone when its page has no summary, and also when one mart of the page
  is not published: a page must not compute a summary from rows that it lacks, and the build drops
  the one that it gives.

## Marts of the site

A page module names each mart that it reads in `Page.marts`: the dataset, the table and the
columns. The build (`web/build.py`) reads them with the loader `core/publish/reader.py` and gives
them to the function of the page, which returns its content; no page calls the loader. The loader
downloads each file from the public datasets on Hugging Face, with no token. To build the site from
the tables of your working copy instead, give the folder that `build` writes:

```bash
PUBLIC_MONEY_MARTS_DIR=data/build uv run python -m web.build
```

The build then reads `<folder>/<dataset>/<table>.parquet` and never falls back to Hugging Face. The
tests use the same setting with a folder of fixture marts, and run with the network blocked (see
[The seam of the site](import_boundary.md#the-seam-of-the-site)).

What the build does when a mart is missing:

- The dataset does not hold the file yet, or the file lacks a column that the page reads: the build
  writes the page, each part that reads the mart says in French that its data are not published
  yet, and the log has a warning that names the page, the dataset, the file and the missing
  columns, if any. The reason: the site deploys on each merge, before the next run of
  `data-refresh` publishes the marts of a new page.
- Any other error (Hugging Face does not answer or refuses the access, the file cannot be read): the
  build writes no file and exits 1 with an error that names the dataset and the file. A site built
  then would replace the pages that show data with pages that show none. On a machine that already
  downloaded the file, the build uses that copy with no error when Hugging Face does not answer.

The function of a page takes the blocks of each part from `mart_blocks` (`web/marts.py`), which
returns the message in place of the part when one of its marts is not published yet. Each part gets
its own copy of the rows and can change them. A page that draws one chart for each mart may use
`NOT_PUBLISHED` (`web/marts.py`) directly in place of the chart, as « Patrimoine et dettes de
l’État » does; then the notes that speak of the chart or of its file go with the chart, so that a page
with no mart does not speak of a table that is not there.

A typing error in the name of a table or a column would look like a mart that is not published yet,
and the build would pass. So whoever adds a mart to a page also writes a small file of it, with
`write_table`, which checks the schema, in the support module of the page
(for example `tests/revenue_marts_support.py` for the page « Recettes et solde budgétaire »,
`tests/budget_flows_marts_support.py` for its chart of the flows,
`tests/voted_executed_support.py` for the page « Dépenses »,
`tests/general_government_support.py` for the page « Toutes les administrations publiques »,
`tests/state_stock_marts_support.py` for the page « Patrimoine et dettes de l’État », and
`tests/commitment_marts_support.py`, `tests/debt_arithmetic_marts_support.py` and
`tests/growth_forecasts_marts_support.py` for rules A, B and C of the pages of tests 2 and 3, and
`tests/highlights_marts_support.py` for the table `highlights`), which calls
`write_marts` of `tests/marts_support.py` and which `publish_site_marts` of
`tests/site_marts_support.py` calls. The tests of the site then build the page with rows.
`tests/test_page_marts.py` fails when a page names a table that no builder makes, a column that is
not in its schema, or a mart with no file in the fixture.

### Size limit of a mart

A page carries the rows of its marts, so a mart that grows makes a page heavier with no change of
its code. `Builder.max_rows` (`core/tables/build.py`) is the most rows that a mart may have. When
the mart has more, `build` writes no file and stops with an error that names the mart, its rows and
its limit, so the refresh publishes nothing and opens its issue with that line. Then:

1. Look at the rows that are new since the last published file. Rows that should not be there (a
   source that repeats its rows, a new category that the mart should leave out) are a fault to fix
   in the builder or the source, not a reason to raise the limit.
2. If the rows are right, count them again and set the new limit in the builder, in a pull request.

Each mart of the dataset `finance` has a limit; `tests/test_page_marts.py` fails for one with none.
`five_more_years(rows, per_year=...)` of `projects/public_finance/mart_limits.py` makes it from two
counts, and its module says why it adds five years. For a new mart, or a limit to raise, build the
mart from the real sources (`uv run python -m core build <table>`), then count its rows and the rows
of each of its last six years: `rows` is the first count, `per_year` the largest of the six.

`tests/marts_at_limits.py` writes each mart of the site with the rows of its limit, to build the
site with each mart at its limit. It repeats the fixture rows of a mart over earlier years, with
other amounts, so a new mart needs no code there. Give a mart its own function in `REAL_YEARS` when
it has hundreds of rows, or when its schema checks one row against another: its rows must weigh as
much as the real ones after gzip, and rows with a few repeated labels weigh less.

### Weight of a page

The weight of a page is what a first visit downloads: the page, its scripts, styles, icon, fonts and
images, and the data files that its charts load by URL. Texts count at their size after gzip, as
GitHub Pages sends them, and fonts at their full size. `web/page_weight.py` reads the built files,
prints the weight of each page, and exits 1 when a page is above the limit or loads a file that the
site does not hold (a file of another host, or one that the build did not write):

```bash
uv run python -m web.build data/site
uv run python -m web.page_weight data/site
```

A file that the page only links, and the data of a download, are not counted: a first visit does not
load them. The limit is `COMMON_LIMIT`, one for all the pages, with its reason next to it.

The job `site` of CI does this twice: on the published marts, and on each mart at its size limit
(`tests/marts_at_limits.py`), which gives the pages with each mart at its limit. A
page that is too heavy only in the second run shows a limit that is too high, before the mart grows
to it. A page whose real rows cite many documents can weigh a few KB more than here, because the fixture rows cite fewer. To run it on your machine, with no network:

```bash
export PUBLIC_MONEY_MARTS_DIR=data/marts-at-limits
uv run python -m tests.marts_at_limits "$PUBLIC_MONEY_MARTS_DIR"
uv run python -m web.build data/site-at-limits
uv run python -m web.page_weight data/site-at-limits
```

When a page is above the limit, make the page smaller first: draw or write fewer rows, or move a part
to another page. If the page needs its size, add a limit for this page next to `COMMON_LIMIT`, with
its reason, and name the page in the pull request; do not raise the limit of all the pages for one.
When a page loads a file that the site does not hold, put the file in `web/static/`.

### The block « Sources et méthode »

A page that names a published mart gets the block « Sources et méthode » at its end, with no line in
its module: the build (`web/build.py`) makes it from the marts of the page (`web/sources.py`), so
a page cannot forget the credit that a licence asks for. The facts of the sources are one value,
`SourcesNote`, with no HTML and no French sentence; the writer reads it (`web/templates/sources.html`).

- The source ids and the change notes come from the metadata of each mart, which the loader returns
  with its rows (`web/sources.py` opens no file), and not from the `core` tables. The producer, the
  title, the licence and the date come from the manifest. `web/sources.py` reuses `is_cc_by`,
  `source_page`, `group_changes` and `duties_of` of `core/publish/card.py`, so the block and the
  dataset card give one credit.
- The manifest is in English and the block is read by people who know nothing of the project.
  `web/source_names.py` gives the official French name of each producer (with the site that gives
  the file, when it is not the body's own), a French name and one page for each licence, and the ids
  of the sources whose title is English. A producer or a licence that is not there stops the build,
  and `tests/test_site_sources.py` fails on a producer or a licence of the manifest that has no
  entry, so a person who adds a source sees it in CI ([Add a source](add_source.md)).
- A page with two marts has one block, with each source once. A page with no published mart has no
  block; a page with one published mart and one that is not has the block of the published one.
- A source whose licence asks that changes be indicated (CC BY 4.0, Eurostat) shows the change notes
  of the marts, which are in English, and the disclaimer of the licence; a mart that declares no
  change note for such a source stops the build. A source with no declared licence shows the date
  of its last update after its id, linked to the page of the producer that states it. The block
  says in French which of its texts are in English (titles, licence names, notices, disclaimers,
  change notes), and they carry `lang="en"` (WCAG 2.2, success criterion 3.1.2).
- The block opens on a short register, one line for each producer: the titles with their links and
  their dates, or the number of files of a producer with many files. The licences, the credits, the
  ids, the notices and the change notes are in the fold under it, which prints open. In the fold,
  the sources that share the producer, the licence and the same notes are one entry, with their ids
  in a row; each entry links its licence.
- The block is the last entry of the contents of a page that has them.
- The block names the method page of the page: `Page.method`, a `MethodPage` of `web/model.py`. It
  has no default: the build refuses a page that names marts and no method page, so the page of a
  test cannot link the common rules by omission. A value of that list is a file of `docs/`, which
  `tests/test_site_sources.py` checks, so no link leads nowhere.
- A published mart with no source id, a source id that the manifest does not hold, a licence that
  `core/publish/licence_duties.py` does not record, a producer or a licence with no French name, or
  a source with no declared licence and no date of last update stops the build before it writes a
  file, with an error and a log entry that name the mart and the source id
  (`web.sources.SourceError`).

(download-of-the-rows)=
### The download of the rows of a page

A page that shows rows lists its files in `Content.downloads`, and the reader gets each one as a CSV
file. A page has as many downloads as it needs, each with its title, its rows and its filters, and a
page ticket changes only its own page module (in Python, with no change of a shared file). A page
with a chart that follows two controls and a second file with no filter writes this, and nothing
else:

```python
Content(
    blocks=(chart("depenses", "Les dépenses", spec, (YEAR, FAMILY), table),),
    downloads=(
        Download(
            "depenses",
            "Dépenses par programme",
            spending,
            (MART,),
            (
                Filter(YEAR, unfiltered=0, column="year"),
                Filter(FAMILY, unfiltered="tous", column="mission_family"),
            ),
        ),
        Download("recettes", "Recettes de chaque année", revenue, (OTHER_MART,)),
    ),
)
```

where `table = Table(..., rows=(Row("Défense, 2024", ..., keys={"year": 2024, "family": "Défense"}), ...))`.

- `Download.name` is the name of the file and is unique on the page. `title` is the label of the
  button and of the credit. `rows` is a DataFrame with the columns and the codes of the mart (next
  point). `marts` are the `MartRef` of the file: its credit names the sources of these marts, not
  of the whole page. Each `Filter` wraps the `Select` of a control. The column that it filters has
  its name in the mart: `Filter.column` when the filter gives one, else the name of the control
  (`Filter.column_name`). The settings of the page give the script each pair
  `{"control", "column"}`, with the French name of the column. The value of an option is the value
  that the file writes (except `unfiltered`), so the options of a mission are its French names, and
  the name of the file holds that name in lower-case ASCII letters with hyphens. `unfiltered` is
  the option that keeps every row (two downloads that use one control agree on it). The build
  stops, with an error that names the page and the file, for a column or a code with no French
  name, two columns with one French name, a filter whose column the rows lack, a control of a chart
  that no download declares, a filter that no chart shows, options of another kind than the column,
  an `unfiltered` that is not an option, two files of one name, a mart that the page does not
  declare, and an integer above 2**53 (the browser would round it).
- The reader of a file reads French, and a mart has English columns, so the build writes the French
  names (`web/file_columns.py`, the one place of these names). One thing has one name in the files
  of all the pages, so a reader joins two files. A new file: give the rows with the columns of the
  mart, build the site, and add each column that the error names. First look for the thing in
  `COLUMNS` and in the other tables, and take the name that it has there. A column that means the
  same thing in every mart goes in `COLUMNS`; a name that is too general in the mart (`voted`,
  `amount_eur`) goes in `COLUMNS_OF_TABLE`, under its mart. The name follows the words of the page
  ([Wording rules](wording_rules.md#names-of-the-columns-of-the-csv-files)), in lower-case ASCII
  letters with underscores, and ends with the unit (`_eur`, `_pct`, `_etpt`). `FileColumn.words`
  gives the words of each code of the project (`no_voted_row`, `gross_debt`), those of the page
  when the page shows the code. `tests/test_file_columns.py` compares them with the codes that the
  builder can write: add a case for a new column of codes, because a missing word would otherwise
  stop the build of the site only when the code first comes in the data. A boolean becomes `oui`
  or `non` by itself. The ids of the sources, the published codes (`BG`, a programme code, `S13`)
  and the labels of the sources stay as they are, except the three budgets of `TEXT_NAMES`, two of
  which are acronyms. The columns of the marts on Hugging Face do not change.
- A page that shows a chart or a table, has a block « Sources et méthode » and declares no download
  is refused. Declare a download only when its mart is published (`marts[ref]` is not `None`): a
  download whose marts are all unpublished is a build error. The rule modules of the pages of tests
  2 and 3 (`web/pages/rules/*.py`) each give their own `downloads(marts, test)`, and
  `rules_content` collects them.
- A table follows the choices through a key on each row: `Row(..., keys={"year": 2024})`, written
  on the `<tr>` as `data-keys`. The shared script hides the rows that the choices drop, at opening
  and at each `input` of a control, with the same test as the file (a key is the value of the
  control of that name), and reads no data file. The build refuses a key that no control of the
  page has, a key of another kind than the options, and a table where only some rows have keys.
  With JavaScript off the HTML shows the rows of the choices at opening, and the writer puts a
  sentence over the table that names these choices and links the data file, which holds every row
  (`opening_rows` in `web/writer.py`); the page writes nothing for it. When a page has a file of
  the chosen rows and a file of the same rows with no filter, the sentence and the list of files
  that replaces the buttons name the second only (`whole_file` in `web/download.py`): a title such
  as « année choisie » names a choice that this reader cannot make.
  A control can follow another: `Select(..., follows=leader)`, and
  `Option(..., of=(values of the leader,))` on each option; an option with no `of` always shows.
  List the leader before the follower. In a table that a chart shares, the name of each row that
  stands for one choice of the leader and every choice of the follower becomes a button that makes
  this choice (the total of a mission in « Dépenses »), and « Tout effacer » beside the lists brings
  back the choices at opening. A table of more rows than `Table.first` (`FIRST_ROWS`, 10)
  shows its first rows and a button « Afficher les n autres lignes », which `web/static/page.js`
  makes; a page gives `first=6` to a table that is tall (the staff table). `download.js` hides the
  rows that a choice drops (the attribute `hidden`) and sends `rows-set` to the box, and `page.js`
  puts the rest behind the button with the class `behind`, which only the screen hides, so paper
  prints those rows and not the ones that a choice dropped. `page.js` also writes a hidden status
  text after a choice (`Tableau 1, Agriculture, 2025 : 4 programmes`, with `Table.row_name`), one
  for each table that follows the control. A page writes no button or status itself. The name of the
  row, or a column, also gives its choices (`Défense, 2024`): else the same name comes back and
  nothing tells the rows apart.
- The rows are not in the HTML: the writer puts each file in `<page>.<name>.data.json` next to the
  page, and the script `download.js` reads that file, by a relative address, when the reader asks
  for it. A missing value is `null`; a date is an ISO text. The script reads the choices once, at
  the click, and uses them for the rows and for the name, so a change during the load gives no
  file whose name and rows differ.
- The file follows RFC 4180: commas, CRLF, doubled quotes, `text/csv; charset=utf-8`. A number has
  a point, no space and its full precision; a missing value is an empty field; a field that holds
  `#` is quoted, so a reader of comments does not cut the row. The first lines are the credit of
  the sources of this file, each one starting with `# ` (the comment prefix of W3C CSV on the Web,
  section 8), then the header. The credit comes from `SourcesNote`, so the file and the block say
  the same; for a file with filters, « Les lignes sont celles que la page affiche avec les choix
  du lecteur », else « Ce fichier ne dépend d’aucun choix de la page ». The name of the file is the
  `name` of the download and one word for each choice that is not `unfiltered`:
  `depenses-2024-defense.csv`.
- The file starts with a UTF-8 byte order mark: Excel on Windows opens a CSV as UTF-8 normally
  when it was saved with one (Microsoft, "Opening CSV UTF-8 files correctly in Excel",
  <https://support.microsoft.com/en-us/office/opening-csv-utf-8-files-correctly-in-excel-8a935af5-3416-4edd-ba7e-3dfd2bc4a032>);
  without it the page gives the Power Query and the Text Import Wizard. pandas reads the file with
  `pd.read_csv(path, comment="#")`; `encoding` needs no change. A French spreadsheet reads a comma
  as text, so the file opens in one column on a double click: use Data, From text/CSV, with the
  comma as delimiter, UTF-8, and the point as decimal sign.
- If a data file cannot be read, the sentence of that file in the block says so (`role="alert"`),
  no file comes, and the sentence goes away after a later success. The block always links the
  Hugging Face datasets; the buttons show only with JavaScript.

## Site typography

Page modules write plain spaces and the typographic apostrophe (’). The text of a template is not
passed through `web/typography.py`, and neither is the text of a script: a template writes `&nbsp;`
and a script `\u00a0` itself. A test of `tests/test_typography.py` fails on a plain space before
`: ; ? ! % »` or after `«` in one of them, and names the file and the line. The writer applies `web/typography.py` (’ in place of a straight apostrophe between two letters, narrow
no-break space before `?`, `!`, `;` and before a unit, no-break space around `:` and the guillemets,
and a pair of straight quotes, single or double, as guillemets with their spaces, and “ ” for a
group between guillemets inside another one) to each plain-text value of the templates, through the
`finalize` hook of the Jinja environment. The hook runs on every `{{ }}` output, so a template marks
each value that is not text (URL, path, id, `value`, `data-*`, code text, script content) with `|e`
or `|tojson`; a test of `tests/test_typography.py` fails on an unmarked output in a tag, a
`<script>` or a `<style>`. The two spaces and the minus sign are constants of `web/typography.py`,
which the number format of the charts reads (see [Add a chart to a page](#add-a-chart-to-a-page)).

## Site colours and fonts

The colours and the font stacks of the site live in `web/theme.py`, and nowhere else. The build
writes `tokens.css` and `favicon.svg` from it; `style.css` reads them only through `var(--...)`. A
change of colour is one edit in `web/theme.py` and the tables of `docs/site_design.md`.
`web/theme.py` holds the colours of the interface (`COLOURS`), the colour of each data concept
(`TONES`, with `FILLS` for the inside of a revenue bar) and the colour of each folder (`FOLDERS`),
which the pages and the charts both read; `tokens.css` writes them as `--spending`,
`--revenue-fill`, `--folder-overview` and so on. The spacing steps, the type sizes and the widths of
the layout are custom properties at the top of `web/static/style.css`.

`web/static/theme.js` is the one owner of the theme in force: the choice that the reader stored with
the switch, else the theme of the system. Under forced colours it is the theme of the system whatever
the choice, because the page then has the colours of the system: a tab, a folder and a sheet then
draw an edge in a system colour, and the current tab a thicker one, because its bar is a shadow that
the system colours remove. A printed page is light. The style
sheet follows a change by itself. A script that draws with the colours of a theme reads
`window.themeInForce()` (`"light"` or `"dark"`), and draws again on the event `themechange` of the
window, which comes only when the theme in force is another one. It never reads the stored choice or
a media query itself.

The inline script in the head of a page puts the class `js` on `<html>` before the first paint. An
element that only a script fills has the class `js-only`: without JavaScript it takes no place.

A sentence that speaks of a control, a button, a CSV file or a mark of a drawing goes in a
`JsOnly(...)` part of its paragraph (`web/model.py`), because none of them shows without JavaScript.
Put the space that joins it to the next text inside the part, and read the paragraph in both states.
`tests/test_site_script_off_text.py` reads the built pages without JavaScript and fails on a sentence
that names a control or a file. A sentence that is true in both states goes in its list
`TRUE_WITHOUT_SCRIPT`, with the reason.

The site serves two fonts, `Young Serif` (one weight, for the name of the site and the titles) and
`Rethink Sans` (weights 400 to 800, for the rest, charts included): Latin subsets under the SIL Open
Font License 1.1. The files are in `web/static/fonts/`: two `.woff2` files and, byte for byte as
Google Fonts publishes them, the two licences (`OFL-young-serif.txt`, `OFL-rethink-sans.txt`). They
are committed, because the Pages build installs the runtime dependencies only, and fontTools is a
dev dependency. To rebuild them, run:

```bash
uv run python scripts/build_fonts.py
```

The script downloads the four inputs from fixed commits of `google/fonts` (the fonts have no
release), checks the SHA-256 of each one (it stops with an error that names the file, before it
writes anything), subsets them, adds the narrow no-break space, and writes the four files, after it
has checked each built font. A second run writes the same bytes. To use another version, change the
URLs and hashes in the script, rebuild and review the diff.

Neither source holds the narrow no-break space (U+202F), which the site sets before `? ! ;` and
between a figure and its unit: without a glyph the browser takes the space from another font. The
script adds an empty glyph of a fixed advance (167 units for Young Serif, 177 for Rethink Sans, of
1,000) and drops the `HVAR` table of Rethink Sans, because a browser reads the advances there first
and a new glyph with no entry would take the variation of another glyph. The script checks the
advance at 400, 600 and 700, the weights that `web/static/charts.js` waits for.

`web/static/style.css` declares both fonts (`@font-face`, with the `unicode-range` of the script)
and `web/templates/page.html` preloads them; `tests/test_fonts.py` fails when they differ from
the script. The licences do not declare a Reserved Font Name, so the fonts keep their names;
`.gitattributes` marks the folder `-text` so that no line-ending conversion changes a licence file.
`tests/test_fonts.py` checks the name, the narrow space, the total size (below the 80.6 kB of the
fonts before them) and the hash of each licence file on the committed files.

Rethink Sans has no `tnum` or `lnum` feature: its figures are already tabular and lining. Its
digits are 0.60 em wide at weight 400, so a table of four years and the names of the flow chart
(`MEDIUM`, `WIDE` and `LIST_LETTERS` in `web/flow_chart.py`) are sized for that width.

## The image for shared links

`web/static/preview.png` is the image that a social network or a chat shows for a link of the site.
The build copies it to the root of the site, so its address is
`https://tryph0n.github.io/public-money-fr/preview.png`, which the head of each page declares. Never
change the name of the file: pages of other sites show the image by this address.

To make it again, run:

```bash
uv run python scripts/build_preview.py
```

The script reads the table of the page « Vue d’ensemble » (`state_budget_three_way`) as the build of
the site reads it, from Hugging Face or from the folder of `PUBLIC_MONEY_MARTS_DIR`, and draws each
year that has a voted and a spent budget. For a total that differs from the sum of its lines, it
draws that sum. Chromium draws it (`uv run
playwright install --only-shell chromium` the first time) with `web/static/style.css` and the
colours of `web/theme.py`. A second run on the
same table, with the same Chromium, writes the same bytes. The script writes nothing when it cannot
read the table or load the fonts.

Run it, look at the image at 1,200 and at 400 px wide, and commit the file:

- when the table gets the spent budget of a new year, or a published amount changes: neither the
  monthly refresh nor a test makes the image again or says that it is old;
- when the name of the site, a colour of the image, a font or the look of a folder changes.

When the image shows another thing, change also the text that describes it to a reader who does not
see it (`IMAGE_TEXT` in `web/share.py`).

The image has no part of a source document, only a drawing of the project and the fonts of the
site. Its rules are in [Site design](site_design.md#the-image-for-shared-links).

## Chart scripts

The charts are Vega-Lite specs written with Altair and drawn in the browser by vega-embed. The site
serves the three scripts itself, in `web/static/vendor/`, because a page may not load a file from
another host: `vega.min.js`, `vega-lite.min.js` and `vega-embed.min.js`, each with the licence
notices of the packages that its bundle holds (`LICENSES-<script>.txt`). They are committed, like the
fonts, and Altair is a dependency of the project (not of a group), because the Pages build installs
the runtime dependencies only.

`web/static/vendor/README.md` records the source tarball, the version and the SHA-256 of each file.
Vega-Lite is the exact version of `SCHEMA_VERSION` in the installed Altair; Vega and vega-embed are
the latest releases of the major versions `VEGA_VERSION` and `VEGAEMBED_VERSION`.
`tests/test_chart_scripts.py` fails when a file differs from its record or when Altair names another
Vega-Lite version, so the pull request of the monthly Dependabot update of Altair must also update
the scripts. The README of that folder gives the steps. The colour scan of
`tests/test_site.py` leaves this folder out: its files are releases, not code of the site.

### Add a chart to a page

The docstring of `web/charts.py` holds the rule on charts: which tool draws a chart, and when another
one may come. A page gives its values to a form, and puts the block that `chart` returns among its
blocks:

```python
spent = [(2022, 446.2), (2023, 455.7), (2024, 443.3), (2025, 449.1)]
chart(
    "depenses-nettes",
    "Dépenses nettes de l’État",
    year_bars(spent, "spending", unit="Md€", broken=BREAK),
    table=Table(
        "Année",
        (Column("Dépenses nettes (Md€)", 1),),
        tuple(Row(str(year), (value,)) for year, value in reversed(spent)),
    ),
    system=GENERAL_BUDGET,
    sources=SITUATION_SOURCES,
    readings=(since_break(spent, in_md, BREAK),),
    file="depenses",
)
```

`web/chart_forms.py` has one function for each form of the table of
[site design](site_design.md#charts):

| Data | Function |
|---|---|
| One amount by year | `year_bars`, with `stage="voted"` for outlines, `sums` for a second amount of some years |
| Voted and done | `stage_bars`, with `picked` for a year that the reader chooses beside the chart |
| A gap or a balance by year | `gap_bars`, with `forecast` |
| A level over more than 25 years, or two | `year_lines`, with one `Series` or two |
| A level by month over several years | `month_line` |
| The months of a chosen year, as a total before those of the other years or each month alone | `year_months`, with the control of the year and that of the view |

- A form takes pairs of a year and a value, in the unit of the chart, with `None` where the source has
  no value. It sets the axes, the labels and their places for each width and each size of the text.
- When the reader chooses what the chart draws, give one `Choice` for each choice, with its keys as
  for a reading, and the `controls`. The browser keeps the rows of the choice and computes no value.
- A `Reference` is a level to compare with and a `YearMark` is a year that the text explains. Give
  them to a form of gaps or lines.
- `top` or `ends` gives one scale to charts side by side: the highest value of them all, or the lowest
  and the highest.
- A break of the series is one `Break` (`BREAK` in `web/state_budget.py`). Give it to the form, and to
  `since_break` for the sentence. The table under the chart takes it from the drawing, and the build
  stops when the three differ. The line shows only when the years go over the break.
- The years with no value, and those at zero in a chart of one amount, are named under the drawing. In
  a chart with controls, put the sentences of `absent_years` or `absent_stages` in the reading of each
  choice. When the site computes the values from others, `computed=True` on the form, the small drawing
  and the reading writes « non calculable » in place of « pas de valeur ».
- `key=forecasts("balance")` says that an outline is a forecast, on a chart of bars that has some.

`tests/form_support.py` has a chart of each form, with the series that are hard to draw. After a change
of a form, `tests/test_browser_chart_forms.py` checks that no text is cut or lies on a text, a bar or a
line, from 240 to 1,200 px and with a font of 200 %.

- A chart reads alone, so it carries more than its drawing, and the build refuses a chart that lacks
  one of these parts, with the title of the chart in the message (`CHART_PARTS` in
  `web/exhibits.py`):
  - `table`: the drawing is hidden from screen readers and absent without JavaScript, so the table
    gives the values. With no caption, it stands under the chart: the title of the chart is its
    caption, hidden with `.visually-hidden`, and it has no number of its own, because it is a part of
    the exhibit « Graphique N ». With a caption, it is a table of the page, which several charts can
    share (see [Tables](#tables-and-citations)).
  - `system`: the accounting system of the amounts, or the name of a series that is in none. The
    constants of the pages of the State are in `web/state_budget.py`, those of the national accounts
    in `web/pages/rules/wording.py`.
  - `sources`: who publishes the values, for the line under the drawing.
  - `readings`: the last figure and the sentence (see [below](#the-figure-and-the-sentence-of-a-chart)).
- `file` is the name of the `Download` that holds the values, for the button « Télécharger (CSV) »
  under the chart. On a page with downloads, the build refuses a chart that names none of them.
- `key=stages("spending", "Budget voté", "Budget dépensé")` names the two stages of a chart that has
  no name beside its bars.
- The title is a heading (`h3`), so a chart stands in a section, after the `h2` of the page. The
  number, the system and the sources are in the line under the drawing, not in the title.
- `charts.js` makes the text and the height of a chart larger with the font of the browser.
  A chart whose names have no place for a larger text keeps its size: its spec declares the
  parameter `enlarged` (`ENLARGED` of `web/charts.py`, as the flow chart does);
  `docs/site_design.md` names these charts, and `tests/test_browser_chart_text.py` fails on another.
  A spec of the page that places a mark in px next to a text reads the growth of the text in the
  parameter `text_growth`.
- When the drawing alone would mislead (a mark that is not at its scale), give the chart a `note`:
  one sentence under the drawing, above its sentence. It is hidden with the drawing when no script
  runs, and when the drawing fails.
- A filter control is a `Select` (`web/model.py`), and the chart reads its value with `chosen`. The
  writer makes a `<select>` with its label in the HTML of the page, and the parameter of the chart
  binds to that element. So a table or a download of the page reads the same control: by the id
  `Select.element_id`, on the event `input`. The value of an HTML element is a text: compare it with
  a number only after a conversion, as `chosen` does.
- `Select(..., view=True)` is a choice of how one chart shows its values (« Depuis janvier » or
  « Chaque mois seul »). The writer sets its options as words side by side, with a hidden field that
  holds the value, so the chart and the shared scripts read it as they read a list. It chooses no
  row: the table and the file give the values of each view, no `Filter` declares it, and a row whose
  keys name it stops the build. The readings do name it, one for each view.
- To make one control filter several charts, give the same `Select` to each `chart`. The page shows
  it once, with the first of them. Two different controls with one name stop the build.
- Write the texts with plain spaces and the apostrophe ’, as in the rest of the page. `chart` sets
  the titles, and `web/static/charts.js` sets each value of the rows when the chart draws it (axis,
  legend, label), so the rows and the field names keep their characters. A text typed inside an
  expression (`labelExpr`) stays as it is: write it with the constants of `web/typography.py`.
- Give each field of a spec of the page a title. Without one, the chart shows the field name, and a field name with an
  apostrophe shows the backslash that Vega-Lite needs to read it.
- The numbers and the dates of a time axis are French: use the formats of d3 (`$,.0f` gives an amount
  in euros, `.1%` a rate). A date with a time unit outside an axis, or on a discrete axis
  (`yearmonthdate(jour):O`), keeps the American order without its own format: `%-d %b %Y` gives
  `7 janv. 2024`.
- A page names a concept and a stage, never a colour, a font, a text size, a line width or a dash.
  Functions of `web/charts.py` give the look of a mark: `look("debt", "forecast")` for a line or a
  rule, `fill("spending", "voted")` for a bar, an area or another filled mark (full for `outturn`,
  an outline for the other stages), `label()` for the text at the end of a line, `label("value")`
  for the figure of a bar (weight 700), `threshold()` for a level to compare with, and `trunk()` with
  `label("on-trunk")` for the trunk of the flow chart and its text. The concepts are `debt`,
  `balance`, `spending`, `revenue` and `comparison`, and in the colours of the text `rate` (an
  interest rate) and `growth`. Text is never in a data colour. A mark with
  none of them is in ink, a colour read from a field is a grey, and a text reads none.
- A look that the page writes itself stops the build, on a mark, an axis, a legend, a title or a
  channel, and so do a wrong name, a function that does not fit the mark, a page `config` and a
  tooltip. The message says what to write. `look_problems` in `web/chart_look.py` gives the exact
  rule. That module makes the two looks (light and dark) from `web/theme.py`, and the build writes
  them once as `chart-themes.js`. A colour of a chart goes in `TONES` of `web/theme.py` (and `FILLS`
  for the inside of a bar that is not its tone), with its contrast: `tests/test_theme.py` computes
  it in both themes.
- A chart has no tooltip: its table gives the values. A page gives no option of
  vega-embed; `web/charts.py` holds them all. The rows are in the page: `chart` refuses data given by
  a URL.
- Only a page with a chart loads the chart scripts and links their licences.
- Give a spec of the page its `height` in px when it is not close to 300 px (`.properties(height=480)`): the page
  keeps that place until the chart is drawn. A chart whose height comes from its rows (`alt.Step`), a
  facet and a `concat` have no height at the top of their spec, so the page keeps 300 px for them.
- A flow chart with one node comes from `flow_chart` (`web/flow_chart.py`), which takes the flows of
  each year, the text of the trunk, the titles of the lists, a sentence for each year with no flow,
  and the control. `web/flow_layout.py` computes the places at the build, in px, with no chart
  library: each side fills the trunk, so the two sides of a year must be equal before the call. A
  flow of a year is one row, with its place in each of the three forms: two lists of bars for a
  phone, and a trunk with short or long lines for its names. The chart takes the form that fits its
  width. The names are texts of the drawing that wrap in lines, so none is cut.
- The browser computes the points of the curves of the flow chart, with `sequence` and `flatten` of
  Vega-Lite. Do not write them at the build: they weighed about three times the whole chart.

### The figure and the sentence of a chart

`web/readings.py` makes the last figure of a chart and its visible sentence from the values, so a
refresh of the data changes them and a page types no year and no value. A function returns a
`Reading`, with the figure, what stands beside it, and the sentence:

- `reading(points, amount, subject=…, extremes=…, meaning=…, after=…)` reads a series: its first
  and last values with their dates, and its highest one. Give `extremes=BOTH` for a gap, and
  `NEITHER` when its years do not all compare. Give a `subject` when the chart draws several series,
  so the sentence says which one it speaks of. A value that the source lacks is never the last
  figure. Give it measured values only, and say in `after` that forecasts follow.
- `balance_reading(points, amount, subject=…, after=…)` reads a balance: the figure has « un
  déficit » or « un excédent » beside it. When no value is above zero, the sentence names the
  smallest and the largest deficit, because « valeur la plus haute » is then the smallest one.
- `since_break(values, amount, broken, subject)` reads a series whose measure changes in one year (a
  `Break`, such as `BREAK` of `web/state_budget.py`): the sentence starts there and says why.
- `ranking(when, total, highest, amount)` reads a chart of one date: its total,
  and its highest value with its name.

`amount` writes a value with its unit (`in_md` of `web/amounts.py`, `points` of
`web/pages/rules/wording.py`). A figure whose sign says something needs `meaning`, the words that
say what is below what: `by_sign(below, above, level)` of `web/amounts.py` makes it. Two values are
the same when their texts are the same, because the reader sees the texts. Read the sentences of a
page as a reader does after a change: a series can have one value, two equal ends, or its highest
value many times.

When a control changes what the chart draws, give one reading for each choice, with its `keys`:

```python
readings = tuple(
    replace(ranking(...), keys={"annee": year})
    for year in years  # dataclasses.replace
)
```

- The writer puts every reading in the page, and hides those of the choices not made. So the page of
  a reader with no JavaScript has the figure and the sentence of the choices at opening, and
  `download.js` shows those of a later choice with no value computed and no text written.
- A reading shows when each value of `keys` is the one chosen. This differs from the row of a table,
  which shows also under the choice that keeps every row: « Toutes les missions » has a sentence of
  its own, not the sentences of all the missions together.
- A control that is not in `keys` does not change the reading. Leave out each control that does not
  change what the reading says: each reading is HTML, and a page with 200 programmes has many.
- The build stops when a choice that a reader can make has no reading or has two, and when the chart
  has a control that no reading names (`web.download.DownloadError`). A choice that a list which
  follows another cannot give needs no reading.

### Tables and citations

`web/model.py` holds the blocks and `web/typography.py` the form of a number; a page writes no HTML
and no text for a number.

```python
Table(
    "Loi de programmation",
    (Column("Années"), Column("Crédits (Md€)", 1)),
    (
        Row("LPM 2024-2030", ("2024 à 2030", 413.3)),
        Row("LPM 2019-2025", ("2019 à 2025", None)),
        Row("Total", ("2019 à 2030", NOT_COMPUTABLE), total=True),
    ),
    caption="Les lois de programmation militaire",
)
Paragraph("Le ", Cite(table), " donne les crédits, le ", Cite(a_chart), " leur évolution.")
```

- A `Column` with `decimals` (0 to 6) holds numbers, shown with the same decimals in each row; a
  `Column` with none holds texts. A number is made by `web.typography.number`: decimal comma, U+202F
  between thousands and U+2212 as the minus sign, the form of the French locale of the charts. A page
  gives the number, not a text: an `int`, a `float`, a `Decimal` or a NumPy number. The names, the
  headers and the texts are not empty (a `pandas.NA` stops the build).
- A cell with no value shows words that everyone sees, in the secondary ink, never a dash or a
  hidden text. `None` shows « pas de valeur » (the source gives none) and `NOT_COMPUTABLE` shows
  « non calculable » (the result has no input). Zero is a number. `NaN` and infinity stop the build:
  `web.marts.none_if_missing` turns the missing value of a mart (`NaN`, `pd.NA`) into `None`.
  Reasons: `docs/wording_rules.md` forbids the dash, which does not say why and looks the same for
  both cases; no standard of statistics gives the dash for a missing value (Insee writes « … » for a
  datum that is not available and « /// » for an absence due to the nature of things, *Tableaux de
  l’économie française*, édition 2020, « Signes conventionnels utilisés »,
  <https://www.insee.fr/fr/statistiques/fichier/4318291/TEF2020.pdf>), and the statistical service
  of the United Kingdom does not recommend symbols, because they can be difficult to see
  (<https://gss.civilservice.gov.uk/policy-store/symbols-in-tables-definitions-and-help>). The
  table does not say who gives no value, in which file, or why a result cannot be computed: the page
  says it in a sentence under the exhibit.
- A table of the years of a series starts with the newest year, because the reader looks first for
  the latest data and the button of a long table hides the rows after the tenth. The data file keeps
  its own order. `web.model.years_in_order` gives this order to a table of more than `FIRST_ROWS`
  rows, as each series of the site has.
- A series that covers its own years takes one row with its years in a text column (`"2024 à
  2030"`), not a column for each year of the page, which would leave empty cells. A long series
  takes one row for each year, not one column: a table does not hold more columns than a sheet, and
  an A4 page in portrait holds 11 year columns of figures like `1 234,5` and 9 of figures like
  `123 456,7`, and Chromium already makes the page smaller for them (tried in Chromium, margins of 0
  and 1 cm, four lengths of row names).
- A table that stands alone needs a `caption` and is « Tableau N ». The writer numbers the charts and
  the tables of a page, each kind from 1, in reading order, and gives the anchors `#graphique-N` and
  `#tableau-N`. A page never writes the number or the anchor: it cites the exhibit with `Cite`, which
  may come before the exhibit. A `Cite` of an exhibit that is not on the page and an exhibit put
  twice stop the build.
- Several charts can share one table: give the table a `caption`, put it on the page once, where it
  reads best (also in a `Fold`), and give the same object as `table` of each chart. The link « Voir le
  tableau » of each chart then goes to it. The build stops when that table is not on the page.
- The headers are `th` with `scope`, the caption is a `caption`, the numbers are aligned to the right
  with tabular figures, and a table wider than its box scrolls in its own box, which the keyboard
  reaches and which the caption names. The caption wraps at the width of the box and the column of
  the row names stays in view while the box scrolls. A row with `total=True` sits under a double
  rule. The borders are not collapsed, because the sticky names painted over the shared rules and
  some were lost. A rule at the right of the names and a rule at the right of the box, always shown
  on the screen, show where a figure is cut; on paper the sticky names and the rule are off.
- Under 30rem a table of up to four columns of figures (the class `stacked` on its box) puts the
  name of the row on its own line over its figures, so that no word is cut and the last column
  shows with no scroll; the header of the names has its line over the years. The header and the rows
  share the columns of one grid, so that a header stands over its figures. Four figures take two
  lines of two when a header has a long word (« Administrations ») and on the narrowest phones. With
  a larger browser font, three figures take two lines too, then each figure has its own line, so
  that no header makes the table scroll up to a font of 200 % at 390 px. A column of phrases
  (`Column(phrase=True)`), or of dates, has its line under the figures. A wider table scrolls in its
  box and its names take 8rem and break only between words. The words of a cell with no value and
  the largest amount decide the width, so a page gives large amounts in Md€.
- On paper a caption and the head stay with the first row, the total stays with the row above it,
  and a row is not cut between two sheets.

### A list of findings and the links to the files

`Entries` is a list of items with a few figures each, such as the programmes far from their voted
budget. A `Table` does not fit: its cells hold no link, and a row with a long name and four figures
scrolls sideways on a phone.

```python
Entries(
    (
        Entry(
            period="2020 à 2022",
            title="Programme 203 : Infrastructures et services de transports",
            figures=(Fact("Voté en 2022", "3,9 Md€"), Fact("Dépensé en 2022", "8,8 Md€")),
            links=Paragraph("Fichiers : ", SourceLink("execution-2022"), "."),
        ),
    )
)
```

- An `Entry` is a heading (its years, then its title), its figures as a `dl` and one line of links.
  The figures wrap in columns of one width, so the same figure keeps its place from one entry to the
  next, and two columns fit a phone. The names of the figures are the same in each entry of a list.
  What is true of every entry goes above the list.
- The page holds every entry, so a reader with no script, and paper, get them all. `first` gives the
  number of entries that `web/static/entries.js` shows first (three on a phone); a button shows the
  others. The script also adds a search, and the choice of one list among the lists of the page.
  The search ignores accents, capitals and the kind of apostrophe. It reads the heading and the
  figures of an entry, not its links. A period names only its two ends, so give each
  year that it covers in `years`: a search for 2021 then finds « 2019 à 2022 ». `apart=True` marks a list outside the count and outside the
  choices, such as the anomalies of the sources.
- The figures of an `Entry` are texts: each one carries its unit and its sign, because the entries of
  one list may mix euros and points of GDP. Make them with `web/amounts.py` and `web/typography.py`.
- `SourceLink(source_id)` links the page that the files of a source come from. The writer takes the
  address from the block « Sources et méthode » of the page and the text from `file_name` of
  `web/source_names.py`, so a page types no address. A source that no mart of the page credits, or
  one whose id has no form in `FILE_NAMES`, stops the build before it writes a file
  (`web.sources.SourceError`).

### A line that opens a text

`Fold(line, blocks)` is a closed native `details`: the reader sees `line` and opens the blocks under
it, with no JavaScript. The page « À propos des données » uses it for its limits.
`line` is true alone, because it is all that a reader of the closed page sees. It is a title, so it
has no final period. On paper every fold is open, and so are the entries behind the button of a long
`Entries`. The rows of a table behind its button print too, and the rows that a choice left out do
not. A fold holds any block. A chart or a table in it has its number in the reading order of the page, and it keeps its
width and text size; only the sentences of the fold keep the width of a line of text. The fold opens
when a link goes to a block in it, on a click and when the page opens at the address: the browser
does it, with no script. A fold or a paragraph that takes the place of a section that is online
keeps the links to it: `Fold(line, blocks, id="ancienne-section")` and
`Paragraph(text, id="ancienne-section")`, with the id of that section. The build refuses an id that
the page already has. The folder of the next page has the id `pour-aller-plus-loin` on a page where
no section, fold or paragraph has it.

### The caveats before a comparison

`BeforeComparing(caveats)` is the block « Avant de comparer », once on a page that has a chart. It
stands where the page puts it: before the first section, at the end of a section or in
`Content.closing`. Its id is `avant-de-comparer`, so no section takes this heading. Each
`Caveat(question, answer)` is a question that the chart above makes a reader ask and the paragraphs
that answer it. The build refuses a second block, and a block with no question or with more than
three (`BEFORE_COMPARING_MOST`). A caveat that does not change how the chart reads, a long table or
a definition goes in a `Fold`.

### The question and the contents

A data page starts with its question, then its contents. The question is a field of its `Content`
(`Content.question`), not a block that a page puts where it likes: it comes directly under the
heading, so a reader sees what the page answers before the answers, and `Content` refuses a
`Question` in a block of the page. The place of the question and of the contents is a rule of the
layout (`web/layout.py`, `page.html` and `style.css`), the same on each data page.

```python
Content(
    question=Question("Comment la dette évolue-t-elle ?"),
    blocks=(debt_chart,),
    sections=(Section("Dépenses", ...), Section("Recettes", ...)),
)
```

- The contents are a `nav` named « Sur cette page » that the site makes from the headings of the
  sections, when the page is in a project and has at least two sections; a page never writes them.
  They are a `details` that is closed at 559 px and less, where the links would push the first chart
  down. On a wider screen the style sheet shows the links with no fold (`::details-content`), so no
  script is needed; a browser that does not know this selector keeps the fold. On paper they go,
  because a link of a printed page leads nowhere.
- Each section has an id made from its heading (`web.layout.section_id`: ASCII, accents removed). Two
  equal ids, or an id that an exhibit, one of its controls (`filtre-<name>`) or the layout
  (`contenu`, `sommaire`, `avant-de-comparer`) already has, stop the build. A paragraph links to a
  section with `SectionLink(text, section)`; a section that is not on the page stops the build. It
  links to a section of another page with the heading of that section,
  `PageLink(text, path, heading)`: import the heading from the module of that page, so that a new
  heading changes both. `tests/test_site.py` fails on a link to a section that the other page does
  not have.
- The order of the HTML is the question, the contents, then the blocks, so the first chart comes
  right after them (WCAG 2.2, 1.3.2 and 2.4.3).

### When a chart is drawn

`web/static/charts.js` draws a chart when its drawing is within one screen of the reader (the place of
the drawing, not the whole figure: the table below it may be long), so a page with many charts does
not draw them all in one long task when it opens. A chart that is already drawn is drawn again, in
the same place, when the theme in force changes, because its colours are in the drawing.
The new drawing keeps the choices in the controls, the open menu of the chart, its sideways scroll
and the focus. A chart far from the reader takes the new theme when they come near it.

- **The position of the reader.** Until a chart is drawn, the page keeps its place: the height of the
  spec, or 300 px, and the axis and the line of the actions. A chart that takes another height is drawn
  above the screen or below it, and
  [scroll anchoring](https://www.w3.org/TR/css-scroll-anchoring-1/) keeps what the reader sees in
  place. So a link to a chart (`#graphique-4`) lands on it and stays there. A browser without
  scroll anchoring (Safari before version 27) draws no chart above the screen: the link lands too, but
  a reader who scrolls up sees the text move once if a chart takes another height than its place. In
  every browser, a chart that is in view when it is drawn (the first screen, a link, the End key) and
  takes another height moves the text below it.
- **Print.** Before a print, or a "save as PDF", every chart of the page is drawn, in the light theme
  (event `beforeprint`). This works because a drawing waits for no task of the browser once the font
  is there: the rows are in the page. A page printed before the font has loaded prints the sentence
  « Ce graphique n’est pas encore affiché. » in place of its charts. A chart wider than the sheet is
  made smaller, and one as high as the sheet leaves room for its title, its figure, its controls, its
  note, its sentence and its source line. The menu of the drawing and the links under it do not print.
  A caption stays on the sheet of its figure or table (`break-after: avoid`), and a note on the sheet
  of its drawing.
- **Without JavaScript**, a chart leaves its title, its last figure, its sentence, its source line and
  its table: no control, no empty place, no download button and no sentence of failure.
- **Tests.** `wait_for_charts` in `tests/browser_support.py` scrolls to each chart, so a test sees
  them all drawn. `undrawn_charts` uses it: the test of the built pages checks each chart of each page.

## Committed rows of manual sources

The runner has no copy of a file of kind `manual`, and raw files are never committed. So the
project parser of such a file runs on the machine of the owner, and its rows are committed in
`core/sources/rows/<source id>/<name>.jsonl`: a header line (source id, name, SHA-256 of the
raw file, and for typed rows `place_column`, the column of the page or the article, which `build`
refuses empty) and one JSON line for each row. The name is the table, or `label_frame` for the
labels of the programmes, or `programme_labels` for the labels typed from a finance law (the
nomenclature reads both). A parser is registered in a
`ManualFrame` of `Builder.manual_frames`, and `build` gives a builder every file that any
builder declares for a source that it reads.
How to write the committed rows: [Extract the rows of a manual source](extract_rows.md). Values
that exist only in a document are typed by hand in a CSV file of the repository, and `extract` writes
their committed rows with no copy of the document: [Type the rows of a pinned document](typed_rows.md).

`build` gives the builder these files in place of the raw file, also on a machine that has the raw
file, and the builder reads it with `core.tables.manual.read_rows` (types checked against the
schema of the table). `build` refuses a file whose SHA-256 is not the `sha256` of the manifest,
and names the source and both checksums. `uv run pytest tests/test_manual_rows.py` compares the
rows of each registered parser with the committed file when the raw file is in `data/manual/`,
and skips otherwise.

## Write a shared table

`core.tables.schemas.SCHEMAS` holds one pandera schema for each shared table (column types,
allowed values, and the unit of each amount column in its description). `core.tables.writer.write_table`
checks a frame against the schema of its table and against the key of that table (a null counts as
one key value), then writes Parquet with the source ids, the change notes, the build date, the git
commit and the key of the table in the file metadata. `read_metadata` reads them back. A frame that breaks a schema raises `TableError`,
which names the column, and no file is written. So does a frame whose `source_id` column, or another
source column of its schema ({py:func}`core.tables.schemas.source_columns`), holds an id that is not
in the `source_ids` of the call, because the dataset card takes the sources of a table
from them and checks each one; and a project table with an empty key, because the key says what one
row is. The `amount_eur` columns hold exact euro amounts with 2 decimals: build them with
`core.parse.numbers.to_euros`, which refuses an amount with more than 2 decimals and rounds nothing.
The columns that can hold a rate or a count, such as `value` in `macro_fr`, are `float64`.

The page [Data dictionary](_generated/data_dictionary.md) lists the columns, checks, key and rules of each
table; the docs build writes it from `SCHEMAS` and `KEYS` and from the schema and the key of each project
builder, so a change of a schema needs no docs edit. A change of the columns, the key, a type, the empty cells or the allowed values must be recorded
in the version of the dataset: [Versions of a dataset](#versions-of-a-dataset).

How a project writes its own table with the same function:
[Write a project table](project_table.md).
