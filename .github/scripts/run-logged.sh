#!/usr/bin/env bash
# Run a command, copy its output to $LOG_DIR/<id>.log and record its exit code in
# $LOG_DIR/<id>.exit. A step that the runner stops at its time limit never writes the .exit
# file, which is how report-failed-step.sh tells a stopped step from a step that failed.
# Usage: run-logged.sh <id> <command> [argument...]. Input (environment): LOG_DIR.
set -uo pipefail

id="$1"
shift
"$@" 2>&1 | tee "$LOG_DIR/$id.log"
code="${PIPESTATUS[0]}"
echo "$code" > "$LOG_DIR/$id.exit"
exit "$code"
