import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from tests.blocked_support import LOCK, X, Y, changed_lock, run_pins
from tests.gh_support import install_fake_gh

ROOT = Path(__file__).parent.parent
SCRIPT = ROOT / ".github" / "scripts" / "report-upstream-change.sh"
RUN_URL = "https://example.test/run/1"


class Outcome:
    def __init__(self, done: subprocess.CompletedProcess[str], tmp_path: Path) -> None:
        self.code = done.returncode
        self.output = (tmp_path / "output.txt").read_text(encoding="utf-8")
        self.summary = (tmp_path / "summary.md").read_text(encoding="utf-8")
        calls = tmp_path / "calls.txt"
        self.calls = calls.read_text(encoding="utf-8").splitlines() if calls.exists() else []
        posted = tmp_path / "posted.txt"
        self.posted = posted.read_text(encoding="utf-8") if posted.exists() else ""


def run_report(
    tmp_path: Path,
    report: Path,
    forced: bool = False,
    open_issue: str = "",
    gh_fails: bool = False,
) -> Outcome:
    """Run the script with a fake `gh`, the Python of the tests and files for the step outputs."""
    (tmp_path / "output.txt").write_text("", encoding="utf-8")
    (tmp_path / "summary.md").write_text("", encoding="utf-8")
    env = {
        **os.environ,
        **install_fake_gh(tmp_path),
        "PIN_REPORT": str(report),
        "RUN_URL": RUN_URL,
        "GITHUB_OUTPUT": str(tmp_path / "output.txt"),
        "GITHUB_STEP_SUMMARY": str(tmp_path / "summary.md"),
        "GH_TOKEN": "x",
        "GH_REPO": "owner/repo",
        "FORCE_PIN_CHANGE": "true" if forced else "false",
        "OPEN_ISSUE": open_issue,
        "GH_FAILS": "1" if gh_fails else "",
    }
    command = [sys.executable, "-m", "core.fetch.upstream"]
    done = subprocess.run(
        ["bash", str(SCRIPT), *command], env=env, cwd=ROOT, capture_output=True, text=True
    )
    return Outcome(done, tmp_path)


def report_for_two_files(tmp_path: Path) -> Path:
    current = changed_lock(X)
    current.entries[Y] = changed_lock(Y).entries[Y]
    return run_pins(tmp_path, current)[1]


def test_a_report_with_no_changed_file_writes_nothing_and_calls_no_gh(tmp_path: Path) -> None:
    result = run_report(tmp_path, run_pins(tmp_path, LOCK)[1])

    assert result.code == 0
    assert result.output == ""
    assert result.summary == ""
    assert result.calls == []


def test_a_file_changed_after_its_periods_alone_adds_a_summary_line_and_no_output_or_issue(
    tmp_path: Path,
) -> None:
    report = tmp_path / "pins.json"
    later = {"file": "a.csv", "new_sha256": "b", "old_sha256": "a", "page": None}
    later |= {"source": X, "through": "2026-10"}
    report.write_text(
        json.dumps({"blocked": [], "changed": [], "later_periods": [later]}), encoding="utf-8"
    )

    result = run_report(tmp_path, report)

    assert result.code == 0
    assert result.output == ""
    assert result.calls == []
    assert [line for line in result.summary.splitlines() if line.startswith("- ")] != []


def test_changed_files_give_the_output_line_the_summary_rows_and_a_new_issue_with_its_label(
    tmp_path: Path,
) -> None:
    result = run_report(tmp_path, report_for_two_files(tmp_path))

    assert result.code == 0
    assert (
        result.output
        == "message=2 pinned files changed upstream; blocked datasets: finance, security\n"
    )
    rows = [line for line in result.summary.splitlines() if line.startswith("| `")]
    assert len(rows) == 2
    assert f"`{X}`" in rows[0] and f"`{Y}`" in rows[1]
    label, issue = result.calls[-2:]
    assert label.startswith("label create upstream-update --force --description ")
    assert issue.startswith("issue create --title Pinned source changed upstream --body-file ")
    assert issue.endswith("--label upstream-update")
    assert f"Run: {RUN_URL}" in result.posted
    assert "forced" not in result.posted


def test_an_open_issue_of_that_title_gets_a_comment_and_no_new_issue(tmp_path: Path) -> None:
    result = run_report(tmp_path, report_for_two_files(tmp_path), open_issue="42")

    assert result.code == 0
    assert any(call.startswith("issue comment 42 --body-file ") for call in result.calls)
    assert not any(call.startswith(("issue create", "label")) for call in result.calls)
    assert f"Source `{X}`" in result.posted


def test_the_input_force_pin_change_puts_a_line_in_the_body_that_says_it(tmp_path: Path) -> None:
    result = run_report(tmp_path, report_for_two_files(tmp_path), forced=True)

    assert result.code == 0
    assert "A manual run forced the change of the source" in result.posted


@pytest.mark.parametrize("content", [None, "not json"], ids=["missing", "invalid"])
def test_a_missing_or_invalid_report_fails_with_no_gh_call_and_no_output(
    tmp_path: Path, content: str | None
) -> None:
    report = tmp_path / "pins.json"
    if content is not None:
        report.write_text(content, encoding="utf-8")

    result = run_report(tmp_path, report)

    assert result.code != 0
    assert result.output == ""
    assert not any(call.startswith("issue") for call in result.calls)


def test_a_gh_call_that_fails_fails_the_script_after_the_output_line_was_written(
    tmp_path: Path,
) -> None:
    result = run_report(tmp_path, report_for_two_files(tmp_path), gh_fails=True)

    assert result.code != 0
    assert (
        result.output
        == "message=2 pinned files changed upstream; blocked datasets: finance, security\n"
    )
