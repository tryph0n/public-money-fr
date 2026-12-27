#!/usr/bin/env bash
# Open an issue for a failed build or deploy of the site, or comment on the one that is still
# open, with open-or-comment-issue.sh.
# Input (environment): BUILD_RESULT (the `result` of the job `build`, `needs.build.result`),
# STARTED_BY (what started the run, for the text only), RUN_URL, GH_TOKEN, GH_REPO. A result of
# `build` other than `failure` means that the job `deploy` failed. The title is the same for each
# failure, so a failure that repeats adds a comment, not an issue.
set -euo pipefail

if [ "$BUILD_RESULT" = failure ]; then
  job=build
  advice="The build did not finish, so nothing was deployed and the site stays at its last build. Read the log of the job. If the Hugging Face datasets did not answer or a mart cannot be read, run the workflow again when they answer; the section \"Marts of the site\" of docs/develop.md says what the build does then. Else fix the code in a pull request."
else
  job=deploy
  advice="The build passed but the deploy failed, so the site stays at its last build. Read the log of the job, check the Pages settings of the repository, then run the workflow again."
fi

body_file="$(mktemp)"
trap 'rm -f "$body_file"' EXIT
printf 'Job: %s\nStarted by: %s\nRun: %s\n\n%s\n' "$job" "$STARTED_BY" "$RUN_URL" "$advice" > "$body_file"

ISSUE_TITLE="Site build or deploy failed" BODY_FILE="$body_file" \
  bash "$(dirname "$0")/open-or-comment-issue.sh"
