# After a "Data refresh failed" issue

The issue names the step of the monthly refresh that failed (line `Step:`). This page says what
to do for the steps `pins`, `publish` and `coverage`; for the other steps, follow the advice in the issue.
The step `tests` runs before the job that publishes, so a failed test means that nothing was
published. The job that publishes restores the files that the job of the tests downloaded, so a
download normally fails in the step `fetch` of the job of the tests. The step `setup` stands for
a step that has no id in the workflow: the checkout, the installation, the copy of the lockfile,
or a step that saves or restores the cache. Open the run and read the log of the step that failed.

A step that passed its time limit shows "the step passed its time limit" in the line `Error:`,
followed by the last line of its log. The command of the step may go on for some seconds after the
limit, and may even end with success; the issue still says that the limit was passed. If the
command fails in those seconds, the issue reports a failure of the step with its error line, not
the limit. The issue does not know the cause: read the log. For `fetch`, a host that did not
answer is the usual cause, and the line `Host:` gives the host of the last line of the log when that line is a retry
of the fetch. For `publish`, some datasets may be uploaded and others not.

## Step: pins

The check of the pinned files fails when a pinned file changed upstream, or a source has no
committed entry, and the error names the source and the file
([Pipeline reference](develop.md#monthly-refresh)). To go on: read the date of last update again
at the page named in the error (if the source has no `last_update`, the error says to fill it),
then update the manifest (`last_update`) and `sources.lock.json` in a pull request; the next run
publishes. When you pin a changed file again, also read the change notes (`Builder.changes`)
of the builders that read its source: a count typed into a note was measured on the old file.

## Step: publish

`publish` stops with exit code 2 when a pinned file of an input changed after its date of last
update was read, and the error names the source, the files and `last_update.url`
([Pipeline reference](develop.md#publishing)). After such a stop, read the date again at
`last_update.url`, update `last_update` in the manifest (`date`, `where`, `read_on`, `files`),
and commit it with the new lockfile in one pull request; the next run publishes.

`publish` also stops with exit code 2 when the Hub rejects the YAML metadata of the card. The
error line starts with `ERROR`, names the dataset and holds the message of the Hub, and nothing
is uploaded for that dataset. Read the message, fix the card in a pull request (the display
name, the default table and the other fields are in `core/publish/dataset_text.py`, the keys of
the YAML in `core/publish/card.py`), and the next run publishes. A network error or an HTTP error
other than a rejection is not a rejection of the card: this advice does not cover it.

## Step: coverage

`coverage` runs `python -m core coverage --check` after `publish`, so the tables are published
and only the coverage page is stale: its row counts (`docs/coverage/*.csv`) differ from the
tables that the run built. Each line of the error names the file and the row or cell, with the
committed and the built count ([Pipeline reference](develop.md#monthly-refresh)). To go on:
build the tables on your machine (`uv run python -m core build`), run
`uv run python -m core coverage` to write the new summaries, and commit them in a pull request.
The run that follows fails the same way until that pull request merges; running the workflow
again before then changes nothing. A missing summary file (exit code 1) has the same
remedy. An error that names a missing built table or a table with no builder (exit code 2) is not a
stale summary: the check could not compare, so build the tables as above and read the log of the
step. When the step passes its time limit (2 minutes), the summaries were not checked: read the log of
the step, then run the check again on built tables.
