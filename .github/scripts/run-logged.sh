#!/usr/bin/env bash
# Run a command, copy its output to $LOG_DIR/<id>.log and record its exit code in
# $LOG_DIR/<id>.exit. When the step passes its time limit, the runner signals only the shell of
# the step, not this script nor the command: the command goes on for some seconds, or until the
# job ends. The .exit file is then missing (the command has not ended yet) or holds the exit code that
# the command gave after the limit. report-failed-step.sh reads it to tell a step that passed its
# time limit from a step that failed.
# Usage: run-logged.sh <id> <command> [argument...]. Input (environment): LOG_DIR.
set -uo pipefail

id="$1"
shift
"$@" 2>&1 | tee "$LOG_DIR/$id.log"
code="${PIPESTATUS[0]}"
echo "$code" > "$LOG_DIR/$id.exit"
exit "$code"
