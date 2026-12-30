#!/usr/bin/env bash
# Open an issue for a failed data refresh, or comment on the one that is still open.
# Input (environment): FAILED_STEP, LOG_DIR, RUN_URL, GH_TOKEN, GH_REPO; HF_TOKEN
# is optional and only used to keep its value out of the issue. STEP_STOPPED=1 says that the
# step passed its time limit: the log then holds no error of the step. The exit code of the step,
# written by run-logged.sh in $LOG_DIR/<step>.exit, tells the faults of the step coverage apart.
set -euo pipefail
# Count characters, not bytes, when the error line is cut, whatever the locale of the caller.
export LC_ALL=C.UTF-8

title="Data refresh failed"
log="${LOG_DIR:-}/$FAILED_STEP.log"
error_line="no error line in the log"
pattern='^(ERROR|Error)'
# pytest prints the log lines that a failed test captured, some of them ERROR lines, before the
# summary that names the test.
if [ "$FAILED_STEP" = tests ]; then
  pattern='^(FAILED|ERROR) tests/'
fi
if [ -n "${LOG_DIR:-}" ] && [ -f "$log" ]; then
  if [ "$FAILED_STEP" = fetch ]; then
    # The fetch logs `ERROR <error> (source <id> is unavailable)` for each source whose host did
    # not answer or limits the rate of requests, and goes on; the error that stopped it comes
    # later, and a person must read it.
    # No pipefail in the pipe: the second grep stops at its match, and the first one may then end
    # on SIGPIPE.
    error_line="$(set +o pipefail; grep -a -v -E ' is unavailable\)$' "$log" | grep -a -m1 -E "$pattern")" || true
    [ -n "$error_line" ] || error_line="$(tail -n 1 "$log")"
  else
    error_line="$(grep -a -m1 -E "$pattern" "$log" || tail -n 1 "$log")"
  fi
fi
route="$FAILED_STEP"
if [ "${STEP_STOPPED:-}" = 1 ]; then
  # The log holds output of the step, not an error of it: its last line only shows where the
  # step stood when its time limit passed.
  route="stopped-$FAILED_STEP"
  last_line=""
  if [ -n "${LOG_DIR:-}" ] && [ -f "$log" ]; then
    last_line="$(tail -n 1 "$log" || true)"
  fi
  error_line="the step passed its time limit; last line of its log: ${last_line:-none}"
fi
# The issue is public: remove the token value, and anything that looks like a Hugging Face token.
if [ -n "${HF_TOKEN:-}" ]; then
  error_line="${error_line//"$HF_TOKEN"/***}"
fi
error_line="$(printf '%s' "$error_line" | sed -E 's/hf_[A-Za-z0-9]{10,}/***/g')"
# GitHub refuses a body over 65,536 characters. Cut after the redaction, so that a cut cannot
# leave half a token.
cut_note=""
if [ "${#error_line}" -gt 2000 ]; then
  error_line="${error_line:0:2000}"
  cut_note="The error line was cut to 2000 characters; read the log of the step for the rest."
fi

# For a step after `publish`: `publish` passed, else this step would not be the first failed one.
published="The step publish passed: the datasets that no changed pin and no unavailable source blocks were published."
case "$route" in
  stopped-fetch)
    # The fetch logs each retry as `WARNING <host>: <error> (try 3 of 8), retrying in 4.0 s`.
    host="$(printf '%s' "$last_line" | sed -nE 's/^WARNING ([^ :]+): .*\(try [0-9]+ of [0-9]+\).*$/\1/p')"
    if [ -n "$host" ]; then
      advice="The last line of the log is a retry of this host. Check that the host answers; if it does, read the log of the step. Then run the workflow again; if the line gives HTTP 429 or a value of Retry-After, run it later, not at once. Nothing was published."
    else
      host="unknown, the last line of the log does not name it"
      advice="Read the log of the step to find the host that was slow, check that it answers, then run the workflow again. Nothing was published."
    fi
    ;;
  stopped-publish)
    host="huggingface.co"
    advice="Some datasets may be uploaded and others not. Check the datasets on Hugging Face, then run the workflow again."
    ;;
  stopped-coverage)
    host="none, the coverage check passed its time limit"
    advice="$published The coverage summaries were not checked. Read the log of the step, then run the check again on built tables."
    ;;
  stopped-upstream | upstream)
    if [ "$route" = upstream ]; then
      host="none, the report of a changed pin failed"
    else
      host="none, the report of a changed pin passed its time limit"
    fi
    advice="$published This step reports a changed pin, so the issue \"Pinned source changed upstream\" may be missing; the next run reports the change again, because the committed lockfile did not change. Read the log of the step, then run the workflow again."
    ;;
  unavailable | stopped-unavailable)
    # The step logs `ERROR <host>: source <id> is unavailable; blocked datasets: <names>` for each
    # source whose host did not answer during the fetch, and adds `; cause: HTTP <status>,
    # <header>...` when the host limits the rate of requests (429) or asks to wait (503); these
    # lines come first. The value of the header comes from that host: `core/fetch/host_limit.py`
    # leaves no `;` in it.
    host="$(printf '%s' "$error_line" | sed -nE 's/^ERROR ([^ ]+): source [^ ]+ is unavailable; .*$/\1/p')"
    if [ -n "$host" ]; then
      listed="The log of this step lists each unavailable source with its host, the datasets that it blocks, and the answer of a host that limits the rate of requests or asks to wait. A blocked dataset keeps its last published version, if any."
      case "$error_line" in
        *"; cause: HTTP 429, "* | *"; cause: HTTP 503, "*)
          limits="limits the rate of requests (HTTP 429)"
          case "$error_line" in *"; cause: HTTP 503, "*) limits="asks to wait (HTTP 503)" ;; esac
          advice="$published The host of the error line $limits, so a later run can pass. Run the workflow again later, not at once: after the time that Retry-After gives in the error line (a number of seconds from the fetch, or a date), if the host sent it. The fetch waits by itself when that time is short, up to about 10 minutes for one host. $listed If later runs still get HTTP 429 from the same host, the host may refuse scripts: open the URL of its ERROR line in the log of the step fetch in a browser, and if the browser gets the file, the source needs a file downloaded by hand (kind manual, see docs/develop.md); fix that in a pull request."
          ;;
        *)
          advice="$published A host did not answer during the fetch. $listed No pull request is needed: run the workflow again when the host answers."
          ;;
      esac
    else
      host="unknown, the error line names no unavailable source"
      advice="$published The error line above names no source whose host was unavailable during the fetch: read the log of this step. The log of the step fetch has an ERROR line for each such source. Then run the workflow again."
    fi
    ;;
  stopped-*)
    host="none, a local step passed its time limit"
    advice="The cause is not known: read the log of the step. Nothing was published."
    ;;
  fetch)
    host="$(printf '%s' "$error_line" | grep -m1 -oE 'https?://[^/ ]+' | sed -E 's#https?://##' || true)"
    host="${host:-unknown, see the error line}"
    # `fetch` exits 3 for an unavailable host, and the step passes then; 4 is a refusal
    # (REFUSAL_EXIT_CODE of core/cli.py); 1 is another fetch error or a crash of Python.
    exit_code="$(cat "${LOG_DIR:-}/$FAILED_STEP.exit" 2>/dev/null || true)"
    case "$exit_code" in
      4)
        advice="A host refused the request, and the fetch never retries a refusal, so a new run gets the same refusal. Open the URL of the error line in a browser. If the browser gets the file, the host refuses scripts, and the source needs a file downloaded by hand (kind manual, see docs/develop.md); fix that in a pull request. Nothing was published."
        ;;
      *)
        advice="Read the error line and the log of the step. The error may be an HTTP error, a certificate that fails the check, or a crash of Python (then the line is the last line of the log). Fix the source or the code in a pull request when the cause is there, then run the workflow again. Nothing was published."
        ;;
    esac
    ;;
  pins)
    host="the pinned file is named in the error line"
    # The issue holds only the first error line, and the pin check gives one line for each
    # problem. Pick the step from that line alone, and keep the two facts that fit every message.
    case "$error_line" in
      *"has no last_update"*)
        step_text="The manifest entry of the source named in the error line has no last_update. Fill it (read the date of last update at the page of the source), and add or update the lockfile entry together with it, in a pull request."
        ;;
      *"has no entry in the committed lockfile"*)
        step_text="The file named in the error line has no entry in the committed lockfile; nothing changed upstream. Add the entry in a pull request."
        ;;
      *)
        step_text="Read the error line and the log of the step."
        ;;
    esac
    advice="Nothing was published. $step_text Other files may fail too; the log of the step lists each one. After the pull request merges, run the workflow by hand to publish at once; else the next scheduled run publishes."
    ;;
  tests)
    host="none, a test failed"
    advice="Nothing was published. A test failed on the real files that this run fetched: the line above names it, and the log of the step lists the others. Fix the code or the test in a pull request; after it merges, run the workflow by hand to publish at once, else the next scheduled run publishes."
    ;;
  publish)
    # The command logs `ERROR <message>` for the token and for each check of the project that
    # stops a dataset before its upload (`PublishStop`), and for the check of `validate` that
    # runs before the first upload (`PUBLISH_REFUSED` of `core/cli.py`: nothing is uploaded for
    # any dataset); an error of the upload or of the network check of the card ends with a
    # traceback, which has no `ERROR` line. A tag that the Hub refuses, or tags that cannot be read,
    # come after the upload (`TagError` of `core/publish/publisher.py`): the line starts with
    # "ERROR the data of" and holds "is published, but its tag". Pick the advice from the first error line alone.
    case "$error_line" in
      "ERROR HF_TOKEN is not set")
        host="none, the secret HF_TOKEN is not set"
        advice="The step has no Hugging Face token, so no dataset was uploaded. Check the secret HF_TOKEN of the GitHub environment huggingface, then run the workflow again."
        ;;
      *"nothing was uploaded for any dataset"*)
        host="none, the table files fail the checks of validate"
        advice="Nothing was published. The table files that the run built fail the checks of validate: the line above says that the publish stopped, and the lines after it in the log of the step name each file and its problem. Fix the cause in a pull request, then run the workflow again."
        ;;
      "ERROR the data of "*" is published, but its tag "*)
        host="huggingface.co"
        advice="The data of the dataset named in the error line is published, and only its version tag is missing: the Hub refused the tag, or its tags could not be read. No pull request is needed. If the error line gives 401 or 403, check first that the token HF_TOKEN of the GitHub environment huggingface can write to this dataset, because a new run gets the same refusal. Else run the workflow again when the Hub answers: the next run that publishes the same version creates the tag, also when the content did not change. A tag that is created is never moved. The command went on with the next dataset, so read the whole log of the step: another dataset may have stopped for another reason."
        ;;
      "ERROR "*)
        host="none, a check of the project stopped the publish"
        advice="A check of the project stopped the publish of a dataset before its upload: the error line names what to fix (a table, the date of last update of a source, a licence, the text of a dataset, the file of versions of a dataset, or the card metadata that the Hub refused). Fix it in a pull request, then run the workflow again. The run goes on with the next dataset after such a stop, so other datasets may have been uploaded; the log of the step lists each stop."
        ;;
      *)
        host="huggingface.co"
        advice="The error is the error of the Hugging Face library. Check the token and the datasets, then run the workflow again."
        ;;
    esac
    ;;
  coverage)
    host="none, a local check failed"
    # `coverage --check` exits with 2 when it cannot compare (a built table that is missing or
    # not readable, a table with no builder, two counted tables of one name (`COVERAGE_TABLES`, a
    # fault of the code), a row that the summaries cannot count, builders that
    # cannot be loaded or checked, a bad --blocked file), and with 1 when a committed summary is
    # stale, missing or not readable. A crash of Python also exits with 1 but logs no ERROR line.
    exit_code="$(cat "${LOG_DIR:-}/$FAILED_STEP.exit" 2>/dev/null || true)"
    case "$exit_code" in
      2) kind=compare ;;
      *)
        case "$error_line" in
          "ERROR "* | "Error"*) kind=stale ;;
          *) kind=crash ;;
        esac
        ;;
    esac
    case "$kind" in
      compare)
        advice="$published The check could not compare the summaries with the built tables: the line above is the first fault (a built table that is missing or not readable, a table with no builder, two counted tables of one name (\`COVERAGE_TABLES\`, a fault of the code), a row that the summaries cannot count, table builders that cannot be loaded or checked, or a bad file of the pins report). Read the log of the step, fix that fault, then run the workflow again; the section \"Step: coverage\" of docs/refresh_failed.md gives the details."
        ;;
      stale)
        advice="$published The committed coverage summaries differ from the built tables, or a summary file is missing or not readable (the line above is the first fault, the log lists them all). Build the tables with \`uv run python -m core build\`, write the summaries with \`uv run python -m core coverage\`, and open a pull request with the new files in docs/coverage; the section \"Step: coverage\" of docs/refresh_failed.md gives the details. The next run fails the same way until that pull request merges."
        ;;
      crash)
        advice="$published The check ended with no error line, so its cause is not known and the summaries may be right: read the log of the step."
        ;;
    esac
    ;;
  forced)
    host="test.invalid"
    advice="This failure was forced by a manual run to test this issue path."
    ;;
  *)
    host="none, a local step failed"
    advice="Read the log of the step."
    ;;
esac

# Step, host and error line come from a log: show them in a code fence longer than any run of
# backticks in them, so that GitHub renders no markdown and no mention.
details="$(printf 'Step: %s\nHost: %s\nError: %s' "$FAILED_STEP" "$host" "$error_line")"
longest="$(printf '%s' "$details" | tr -c '`' '\n' | awk '{ if (length($0) > m) m = length($0) } END { print m + 0 }')"
fence="$(printf '`%.0s' $(seq 1 $((longest > 2 ? longest + 1 : 3))))"
body_file="$(mktemp)"
trap 'rm -f "$body_file"' EXIT
printf '%s\n%s\n%s\n\nRun: %s\n\n%s\n%s\n' "$fence" "$details" "$fence" "$RUN_URL" "$advice" "$cut_note" > "$body_file"

ISSUE_TITLE="$title" BODY_FILE="$body_file" bash "$(dirname "$0")/open-or-comment-issue.sh"
