#!/usr/bin/env bash
# Run a command, copy its output to $LOG_DIR/<id>.log and record its exit code in
# $LOG_DIR/<id>.exit. When the step passes its time limit, the runner signals only the shell of
# the step, not this script nor the command: the command goes on for some seconds, or until the
# job ends. The .exit file is then missing (the command has not ended yet) or holds the exit code that
# the command gave after the limit. report-failed-step.sh reads it to tell a step that passed its
# time limit from a step that failed.
# The script reads neither the code of tee nor the one of the write of the .exit file, and exits
# with the code of the command: a failed copy of the log (for example a full disk) or a failed
# write of the .exit file must not fail a run that worked. The cost: the issue of a failed run may
# then show no error line or a wrong one, because report-refresh-failure.sh takes the error line
# from this log, and a missing .exit file makes report-failed-step.sh report the step as one that
# passed its time limit (an empty file: a failed step whose code is not known).
# Usage: run-logged.sh <id> <command> [argument...]. Input (environment): LOG_DIR.
set -uo pipefail

id="$1"
shift
"$@" 2>&1 | tee "$LOG_DIR/$id.log"
code="${PIPESTATUS[0]}"
echo "$code" > "$LOG_DIR/$id.exit"
exit "$code"
