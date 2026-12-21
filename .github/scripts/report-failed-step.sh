#!/usr/bin/env bash
# Name the failed step of a job and report it with report-refresh-failure.sh.
# Input (environment): STEPS (the step ids in run order, separated by spaces), OUTCOMES (the
# JSON of the `steps` context), and the input of report-refresh-failure.sh. A failure of a step
# before the first id, or of a step with no id, is reported as `setup`. A step that has an id,
# whose outcome is `failure`, and that has no $LOG_DIR/<id>.exit file or an exit code 0 in it
# (see run-logged.sh) passed its time limit: a command that ended with 0 would not have failed
# the step. The issue says so (STEP_STOPPED). A command that fails just after the limit gives an
# exit code other than 0: the issue then reports it as a failed step of its own, with its error
# line, and does not say that the limit was passed.
set -euo pipefail

failed=setup
for step in $STEPS; do
  outcome="$(printf '%s' "$OUTCOMES" | jq -r --arg s "$step" '.[$s].outcome // empty')"
  if [ "$outcome" = failure ]; then
    failed="$step"
    break
  fi
done
stopped=0
if [ "$failed" != setup ]; then
  case "$(cat "${LOG_DIR:-}/$failed.exit" 2>/dev/null || echo none)" in
    none | 0) stopped=1 ;;
  esac
fi
FAILED_STEP="$failed" STEP_STOPPED="$stopped" exec bash "$(dirname "$0")/report-refresh-failure.sh"
