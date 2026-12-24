#!/usr/bin/env bash
# Report the changed pins: the output `message` of the step, the summary of the job, and the
# issue "Pinned source changed upstream".
# Usage: report-upstream-change.sh <command that runs core.fetch.upstream, up to its arguments>
# Input (environment): PIN_REPORT (the report of core.fetch.pins --report), RUN_URL,
# GITHUB_OUTPUT, GITHUB_STEP_SUMMARY, GH_TOKEN, GH_REPO; FORCE_PIN_CHANGE=true says that a
# manual run forced the change.
# A report with no changed file and no file that changed after its periods read writes nothing and
# calls no `gh`. A report with only the second kind adds its lines to the summary and sets no
# `message`, so the job `upstream-change` does not run and no issue is opened. A missing or
# invalid report fails the step: the step `pins` passed, so a report must exist. The line
# `message=` is written before any `gh` call, so that the job `upstream-change` still fails when
# a call fails.
# The job does not need `jq`: the command reads the report.
set -euo pipefail

out="$(mktemp -d)"
trap 'rm -rf "$out"' EXIT
forced=()
if [ "${FORCE_PIN_CHANGE:-}" = true ]; then
  forced=(--forced)
fi
"$@" "$PIN_REPORT" "$out" --run-url "$RUN_URL" ${forced[@]+"${forced[@]}"}
if [ -f "$out/summary.md" ]; then
  cat "$out/summary.md" >> "$GITHUB_STEP_SUMMARY"
fi
if [ ! -f "$out/message" ]; then
  exit 0
fi
printf 'message=%s\n' "$(cat "$out/message")" >> "$GITHUB_OUTPUT"
ISSUE_TITLE="Pinned source changed upstream" BODY_FILE="$out/body.md" \
  ISSUE_LABEL=upstream-update \
  ISSUE_LABEL_DESCRIPTION="A pin changed upstream: read the date of last update again" \
  ISSUE_LABEL_COLOR=fbca04 \
  bash "$(dirname "$0")/open-or-comment-issue.sh"
