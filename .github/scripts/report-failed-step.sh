#!/usr/bin/env bash
# Name the failed step of a job and report it with report-refresh-failure.sh.
# Input (environment): STEPS (the step ids in run order, separated by spaces), OUTCOMES (the
# JSON of the `steps` context), and the input of report-refresh-failure.sh. A failure of a step
# before the first id, or of a step with no id, is reported as `setup`.
set -euo pipefail

failed=setup
for step in $STEPS; do
  outcome="$(printf '%s' "$OUTCOMES" | jq -r --arg s "$step" '.[$s].outcome // empty')"
  if [ "$outcome" = failure ]; then
    failed="$step"
    break
  fi
done
FAILED_STEP="$failed" exec bash "$(dirname "$0")/report-refresh-failure.sh"
