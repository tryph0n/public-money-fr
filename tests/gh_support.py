"""A fake `gh` on the PATH of a script, to run the issue scripts of the workflows."""

import os
from pathlib import Path

FAKE_GH = """#!/usr/bin/env bash
echo "$*" >> "$CALLS"
if [ -n "${GH_FAILS:-}" ]; then
  exit 1
fi
if [ "$2" = list ]; then
  printf '%s' "${OPEN_ISSUE:-}"
  exit 0
fi
while [ $# -gt 0 ]; do
  if [ "$1" = --body-file ]; then cp "$2" "$POSTED"; fi
  shift
done
"""


def install_fake_gh(tmp_path: Path) -> dict[str, str]:
    """Put a fake `gh` in `tmp_path/bin` and return the environment that makes a script use it.

    The fake appends each call to `$CALLS`, copies the body file of a post to `$POSTED`, answers
    `issue list` with `$OPEN_ISSUE`, and fails each call when `$GH_FAILS` is set.

    Args:
        tmp_path: A folder of the test.

    Returns:
        `PATH`, `CALLS` and `POSTED`; the caller adds `OPEN_ISSUE` and `GH_FAILS` when it needs
        them.
    """
    fake = tmp_path / "bin" / "gh"
    fake.parent.mkdir()
    fake.write_text(FAKE_GH, encoding="utf-8")
    fake.chmod(0o755)
    return {
        "PATH": f"{fake.parent}:{os.environ['PATH']}",
        "CALLS": str(tmp_path / "calls.txt"),
        "POSTED": str(tmp_path / "posted.txt"),
    }
