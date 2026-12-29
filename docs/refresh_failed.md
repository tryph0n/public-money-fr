# After a "Data refresh failed" issue

The issue names the step of the monthly refresh that failed (line `Step:`). This page says what to
do for the steps `fetch`, `pins`, `unavailable`, `build`, `publish` and `coverage`; for the other
steps, follow the advice in the issue. The step `tests` runs before the job that publishes, so a
failed test means that nothing was published. The job that publishes restores the files that the job
of the tests downloaded, so a download normally fails in the step `fetch` of the job of the tests. A
host that did not answer or that limits the rate of requests fails the step `fetch` only when the
step passes its time limit (see below); else see the step `unavailable`. The step `setup` stands for
a step that has no id in the workflow: the checkout, the installation, the copy of the lockfile, the
step that forces a changed pin (manual test only), the step that puts the committed lockfile back
before the tests, or a step that saves or restores the cache. Open the run and read the log of the
step that failed.

A step that passed its time limit shows "the step passed its time limit" in the line `Error:`,
followed by the last line of its log. The command of the step may go on for some seconds after the
limit, and may even end with success; the issue still says that the limit was passed. If the command
fails in those seconds, the issue reports a failure of the step with its error line, not the limit.
The issue does not know the cause: read the log. For `fetch`, hosts that did not answer are a likely
cause (the limit holds two such hosts, and three or more can pass it, [Pipeline
reference](develop.md#monthly-refresh)), and the line `Host:` gives the host of the last line of the
log when that line is a retry of the fetch. If that line gives HTTP 429 or a value of
`Retry-After`, run the workflow again later, not at once. For `publish`, some datasets may be
uploaded and others not.

## Step: fetch

The step fails on a refusal, on another fetch error, or on a crash of Python; a host that did not
answer, that limits the rate of requests (HTTP 429) or that asks to wait (HTTP 503 with a header
`Retry-After`) passes the step (see the step `unavailable`), unless the step passed its time limit.
The script reads the exit code that `run-logged.sh` wrote for the step.

- Exit code 4 (HTTP 401, HTTP 403 or a web page in place of data): the fetch never retries a
  refusal, so a new run gets the same refusal. Open the URL of the error line in a browser. If
  the browser gets the file, the host refuses scripts: the source needs a file downloaded by hand
  (kind `manual`, [Pipeline reference](develop.md#monthly-refresh)).
- Exit code 1 or any other code: another fetch error (for example an HTTP 404 or a certificate
  that fails the check), or a crash of Python (the error line is then the last line of the log).
  Read the error line and the log of the step, and fix the source or the code in a pull request
  when the cause is there.

## Step: pins

The check of the pinned files fails when a source has no committed entry, and the error names
the source and the file ([Pipeline reference](develop.md#monthly-refresh)). Nothing changed
upstream: the lockfile of the repository is incomplete, or the manifest has no `last_update` for
the source (the error says so). Add the entry (and fill `last_update` if the error says to) in a
pull request; after the merge, run the workflow by hand ("Run workflow") to publish at
once, else the next scheduled run publishes.

A changed pin does not fail this step: it has its own issue below
([Changed pins and the series checksum](develop.md#changed-pins-and-the-series-checksum) says what
counts as one).

## A changed pin: the issue "Pinned source changed upstream"

A run is red, and the job "Pinned source changed upstream" is the failed job, with an error
annotation that gives the number of changed files and the datasets that the run did not publish.
The job `refresh` is green (unless a step failed too, then also read the issue "Data refresh
failed"), and the issue "Data refresh failed" is not opened for the change. The run opened the issue
"Pinned source changed upstream" with the label `upstream-update`, or added a comment to the open
one. For each changed file it names the source, the file, the old and the new SHA-256, the datasets
that the run did not publish ("none" when no registered builder reads the source) and the page
where the date of last update is read. The datasets that no changed pin and no unavailable source
blocks were built and published, unless a step of the run failed.

To go on: read the date of last update again at the page, run `uv run python -m core fetch --force
<source id>` (without `--force` the fetch keeps a cached file that matches the lockfile, so you
would pin the old file), check the new file, and update `last_update` in the manifest (the date, and
the new SHA-256 of each changed file in `last_update.files`) and the entry of `sources.lock.json` in
one pull request (if the source has no `last_update`, fill it).
No run starts at the merge: to publish the blocked datasets at once, start the workflow
`data-refresh` by hand ("Run workflow") after the merge; else the next scheduled run publishes
them, unless a pinned file that they read, the same or another, changed in between. For a file read
by periods ([Changed pins and the series
checksum](develop.md#changed-pins-and-the-series-checksum)), a changed pin means that the periods
read up to `last_update.through` changed (a value, a label or
a line), or that the fetch could not read the file by its form (its warning says why). After the
forced fetch, set `through` to the last period that you read, run the fetch again (the cache
gives the new file, and the checksum covers the new `through`), and copy the new `series_sha256`
of the lockfile into `last_update.series_sha256`, in the same pull request.
Close the issue after the merge: only a person knows that the date was read. When you pin a
changed file again, also read the change notes (`Builder.changes`) of the builders that read its
source: a count typed into a note was measured on the old file.

If the run has no such issue, the step `upstream` failed. "Data refresh failed" names the first
failed step of the job, so it names `upstream` only when no earlier step failed. The next
run reports the change again, because the committed lockfile did not change. A manual run with the
input `force_pin_change` forces this report to test it: the body of the issue then names the
forced source (`plrg-2024-execution`), whose change the issue does not show (a run without the
input shows it); any other source in the list really changed.

## Step: unavailable

This step runs after the publish. It fails when the report of the pin check lists a source whose
host did not answer during the fetch (each of its tries ended with a timeout, a connection error or
an HTTP 5xx), limits the rate of requests (HTTP 429) or asks to wait (HTTP 503 with a header
`Retry-After`), so that the run is red, and when it cannot read that report. The step `publish`
passed: the datasets that no changed pin and no unavailable source blocks were published.

When the step could read the report, its log lists each unavailable source, with its host and the
datasets that it blocks ("none" when no registered builder reads the source), and the issue gives
the first of them in the line `Error:` and its host in the line `Host:`. The fetch went on without
those sources, the datasets that read them are blocked, with those that read a table of these
datasets, and the log of the step `fetch` gives the error of each host. A blocked dataset keeps its
last published version, if any. What to do depends on the cause:

- The line `Error:` gives a cause, HTTP 429 (the host limits the rate of requests) or HTTP 503 with
  a header `Retry-After` (the host asks to wait), so a later run can pass. The fetch waits by itself
  when the host asks for a short time, up to 571 seconds (about 10 minutes) of waits for one host in
  each job; else the `ERROR` line of the step `fetch` says why it gave up. Run the workflow again
  later, not at once: after the time that `Retry-After` gives (a number of seconds from the fetch,
  or a date), or, with no such header, after some hours. The lines of these hosts come first in the
  log, so the issue shows one of them when there is one; read the others too, because another host
  can ask for a longer wait. If later runs still get HTTP 429 from the same host, the host may
  refuse scripts: open the URL of its error line, in the log of the step `fetch`, in a browser. If
  the browser gets the file, the source needs a file downloaded by hand (kind `manual`, [Pipeline
  reference](develop.md#monthly-refresh)).
- The line `Error:` gives no cause: the host did not answer. Nothing in the repository has to
  change: run the workflow again when the host answers, or wait for the next run on the schedule.

When the step could not read the report or passed its time limit, the line `Host:` says that the
error line names no unavailable source: read the log of the step, and the `ERROR` lines of the step
`fetch`, one for each unavailable source ([Pipeline reference](develop.md#monthly-refresh)).

## Step: build

The job stops before `publish`, so each dataset keeps the tables of the last run. When the error
line says that a table is above its limit of rows, follow the section "Size limit of a mart" of the
[Pipeline reference](develop.md): the next run fails the same way until a pull request fixes the
rows or raises the limit. For any other error line, read the log of the step.

## Step: publish

The issue picks its advice from the first error line of the log, as for the step `pins`. Five
cases:

- A line that says `nothing was uploaded for any dataset`: before the first upload, the command
  ran the checks of `validate` on the table files of each dataset that it would send, and a file
  fails them. Nothing was uploaded, for no dataset. The lines after it in the log name each file
  and its problem: a file that is not Parquet or has no table metadata, rows that break the
  schema or repeat the key, rows of a source that the file does not list, a table that no builder
  of its dataset makes (delete the file), a registered table with no file, or a source that is
  not in the manifest or has no date of last update. Fix the cause in a pull request, then run
  the workflow again. The step `validate` runs the same check just before, so this case shows
  only when a file changes between the two steps or when a later change of the workflow drops
  that step.
- A line `ERROR HF_TOKEN is not set`: the step has no token, so no dataset was uploaded. Check
  the secret `HF_TOKEN` of the GitHub environment `huggingface`, then run the workflow again.
- A line `ERROR the data of <repo> is published, but its tag <tag> was not created: ...`: the
  upload passed and only the version tag is missing, because the Hub refused the tag or its tags
  could not be read. Exit code 1. No pull request is needed. For a 401 or 403, check first that
  the token `HF_TOKEN` can write to the dataset; else run the workflow again when the Hub answers.
  The next run that publishes the same version creates the tag, also when the content did not
  change, and never moves a tag that exists. The command goes on with the next dataset, so other
  datasets may have stopped for another reason: read the whole log of the step.
- Any other line that starts with `ERROR`: a check of the project stopped the publish of a
  dataset before its upload, with exit code 2. The token played no part. The error names what to
  fix, and the fix goes in a pull request; then run the workflow again (no run starts at the merge).
  The command goes on with the next dataset after such a stop, so other datasets may have been
  uploaded: the log of the step lists each stop. The checks are:
  - Two files for one table, or a table that the dataset holds and the publish does not.
  - A stale date of last update: the pinned checksums of an input do not match its date (a file
    is new or gone, or its checksum does not match;
    [Changed pins and the series checksum](develop.md#changed-pins-and-the-series-checksum) says
    which checksum counts), and the error names the source, the files and the cause of each
    ([Pipeline reference](develop.md#publishing)). When the error says that the
    lockfile has no series checksum for a file, nothing shows yet whether its selected series
    (or, for a file read by periods, its periods up to `last_update.through`) changed: run `fetch`
    for the source so that the lockfile gets it, and commit the lockfile. If the fetch warns that
    a listed series is missing from the file, it writes no value: check `access.series` and the
    file first; if it warns that it writes no period checksum, check `access.periods`,
    `last_update.through` and the file. Otherwise the next publish passes or gives one of the
    other causes. For any other cause, read the date again at `last_update.url`, update
    `last_update` in the manifest (`date`, `where`, `read_on`, `files`, and `series_sha256` and
    `through` when the source has them), and commit it with the new lockfile in one pull request.
  - A card that cannot state a licence, or a text of a dataset with no summary or display name,
    or whose default table is not among the tables of the card. The message names the dataset;
    the texts are in `core/publish/dataset_text.py`, the keys of the YAML in
    `core/publish/card.py`.
  - A file of versions (`core/publish/versions/<dataset>.json`) that cannot be read, or that is
    missing or holds no version for a dataset with tables. The message names the file:
    [Versions of a dataset](develop.md#versions-of-a-dataset).
  - A card whose YAML metadata the Hub refuses in its check before the upload (HTTP 400). The
    message names the dataset and holds the message of the Hub. Fix the card as above.
- A log with no such line, which ends with a traceback: an error of the upload, or a network
  error or another HTTP error of the check of the card. The issue then says that the error is
  the error of the Hugging Face library; check the token and the datasets, then run the workflow
  again.

The issue shows the first error line only, and the command goes on after a stop. When a check
stops one dataset and a later dataset then fails for another reason (the missing token, or an
error with a traceback), the advice names the first stop alone. Read the whole log of the step
before you act.

A new check of the project that stops one dataset belongs to the case of the other `ERROR` lines
only if its exception subclasses `PublishStop` (`core/publish/errors.py`); a test of the script
lists the subclasses and fails for one with no case.

## Step: coverage

`coverage` runs `python -m core coverage --check` after `publish`, so the tables are published
and only the coverage page is stale: its row counts (`docs/coverage/*.csv`) differ from the
tables that the run built. The script reads the exit code that `run-logged.sh` wrote for the step
(`$LOG_DIR/coverage.exit`), then the first error line of the log:

- Exit code 1 and an error line: a committed summary is stale, missing or not readable. Each line
  of the error names the file and the row or cell, with the committed and the built count
  ([Pipeline reference](develop.md#monthly-refresh)). To go on: build the tables on your machine
  (`uv run python -m core build`), run `uv run python -m core coverage` to write the new
  summaries, and commit them in a pull request. The run that follows fails the same way until
  that pull request merges; running the workflow again before then changes nothing.
- Exit code 2: the check could not compare, so a summary is not stale for this reason. The error
  line names one of these faults: a built table that is missing or not readable, a table with no
  builder, two counted tables of one name (`COVERAGE_TABLES`, a fault of the code), a built table
  with a row that the summaries cannot count (a year outside the range, a stage or a budget part
  that the schema does not list, a source id that the builder does not read), table builders that
  cannot be loaded or checked, or a file of the pins report that is not valid. Read the log of the
  step, fix that fault, and run the workflow again; for a table that is missing or not readable,
  build the tables as above first.
- Exit code 1 and no error line (the log ends with a traceback): the check crashed. The summaries
  may be right: read the log of the step.
- The step passes its time limit (2 minutes): the summaries were not checked. Read the log of the
  step, then run the check again on built tables.
