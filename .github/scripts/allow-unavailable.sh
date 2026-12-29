#!/usr/bin/env bash
# Run the fetch and pass its exit code on, except 3, which becomes 0. `python -m core fetch` exits
# 3 when every other source was fetched but the host of some sources did not answer or limits the
# rate of requests; the file of its option `--unavailable` lists these sources. The step
# then passes, so that the pin check blocks the datasets of those sources and the other datasets
# are published; the step `unavailable` fails the run after the publish. Any other exit code still
# fails the step.
# Usage: allow-unavailable.sh <command> [argument...].
set -uo pipefail

"$@"
code=$?
if [ "$code" -eq 3 ]; then
  exit 0
fi
exit "$code"
