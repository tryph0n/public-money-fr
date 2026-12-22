#!/usr/bin/env bash
# Open an issue, or comment on the open issue of the same title that the workflow opened.
# Shared by the reports of the workflow: the failure issue and the issue of a changed pin.
# Input (environment): ISSUE_TITLE (no double quote and no backslash), BODY_FILE, GH_TOKEN,
# GH_REPO. Optional: ISSUE_LABEL, with ISSUE_LABEL_DESCRIPTION and ISSUE_LABEL_COLOR (six
# hexadecimal digits): the label is created when it is missing, because `gh issue create --label`
# fails on a label that does not exist and the report would be lost. The label is not put on a
# comment.
set -euo pipefail

case "$ISSUE_TITLE" in
  *'"'* | *'\'*)
    echo "ERROR the issue title has a double quote or a backslash" >&2
    exit 2
    ;;
esac

open="$(gh issue list --state open --author app/github-actions \
  --search "\"$ISSUE_TITLE\" in:title" --json number,title \
  --jq "[.[] | select(.title == \"$ISSUE_TITLE\")] | first | .number // empty")"

if [ -n "$open" ]; then
  gh issue comment "$open" --body-file "$BODY_FILE"
  echo "Commented on issue #$open"
  exit 0
fi
label_args=()
if [ -n "${ISSUE_LABEL:-}" ]; then
  gh label create "$ISSUE_LABEL" --force \
    --description "${ISSUE_LABEL_DESCRIPTION:-}" --color "${ISSUE_LABEL_COLOR:-ededed}"
  label_args=(--label "$ISSUE_LABEL")
fi
gh issue create --title "$ISSUE_TITLE" --body-file "$BODY_FILE" ${label_args[@]+"${label_args[@]}"}
