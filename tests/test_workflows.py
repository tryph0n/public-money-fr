import dataclasses
import json
import os
import re
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml

from core.fetch.lockfile import LockedFile, Lockfile
from core.fetch.pins import pin_problems
from core.sources.manifest import MANIFEST_DIR, load_manifest

WORKFLOWS = Path(__file__).parent.parent / ".github" / "workflows"


def load(name: str) -> dict[str, Any]:
    return yaml.safe_load((WORKFLOWS / name).read_text(encoding="utf-8"))


def all_workflows() -> dict[str, dict[str, Any]]:
    return {path.name: load(path.name) for path in sorted(WORKFLOWS.glob("*.yml"))}


def test_each_action_is_pinned_by_a_full_commit_sha() -> None:
    uses = [
        step["uses"]
        for workflow in all_workflows().values()
        for job in workflow["jobs"].values()
        for step in job["steps"]
        if "uses" in step
    ]
    assert uses
    for ref in uses:
        assert re.fullmatch(r"[\w.-]+/[\w.-]+(/[\w.-]+)?@[0-9a-f]{40}", ref), ref


def test_no_job_name_occurs_in_two_workflows_and_ci_keeps_check() -> None:
    names = [name for workflow in all_workflows().values() for name in workflow["jobs"]]
    assert len(names) == len(set(names))
    assert "check" in load("ci.yml")["jobs"]


def test_only_the_two_publishing_workflows_name_the_token_and_use_its_environment() -> None:
    publishing = {"data-refresh.yml", "hf-publish-check.yml"}
    named = {
        path.name
        for path in WORKFLOWS.glob("*.yml")
        if "HF_TOKEN" in path.read_text(encoding="utf-8")
    }
    assert named == publishing
    for name in publishing:
        for job_name, job in load(name)["jobs"].items():
            if "HF_TOKEN" in yaml.safe_dump(job):
                assert job.get("environment") == "huggingface", job_name


def test_the_test_job_holds_no_secret_and_no_environment_and_the_publish_waits_for_it() -> None:
    jobs = load("data-refresh.yml")["jobs"]
    test_job = jobs["test"]
    assert "environment" not in test_job
    assert "secrets." not in yaml.safe_dump(test_job)
    assert "HF_TOKEN" not in yaml.safe_dump(test_job)
    assert jobs["refresh"]["needs"] == "test"
    runs = [step["run"] for step in test_job["steps"] if "run" in step]
    assert any("uv run pytest" in run for run in runs)


def test_both_workflows_that_write_to_hugging_face_share_one_group() -> None:
    groups = [load(n)["concurrency"] for n in ("data-refresh.yml", "hf-publish-check.yml")]
    assert groups[0] == groups[1]
    assert groups[0]["cancel-in-progress"] is False


def test_refresh_installs_runtime_dependencies_only_and_writes_no_contents() -> None:
    workflow = load("data-refresh.yml")
    runs = [step["run"] for step in workflow["jobs"]["refresh"]["steps"] if "run" in step]
    syncs = [run for run in runs if "uv sync" in run]
    assert syncs
    assert all("--no-dev" in run and "--locked" in run for run in syncs)
    assert workflow["jobs"]["refresh"]["env"]["UV_NO_DEV"] == "1"
    assert workflow["permissions"] == {"contents": "read", "issues": "write"}


@pytest.mark.parametrize(("job_name", "last_step"), [("test", "tests"), ("refresh", "build")])
def test_each_reporting_job_copies_the_lockfile_then_fetches_then_checks_the_pins_in_order(
    job_name: str, last_step: str
) -> None:
    steps = load("data-refresh.yml")["jobs"][job_name]["steps"]
    copy = next(i for i, s in enumerate(steps) if "cp sources.lock.json" in s.get("run", ""))
    ids = [step.get("id") for step in steps]
    assert copy < ids.index("fetch") < ids.index("pins") < ids.index(last_step)


def test_the_raw_files_go_from_the_test_job_to_the_refresh_job_by_one_cache_entry_of_the_run() -> (
    None
):
    jobs = load("data-refresh.yml")["jobs"]

    def cache_step(job: str, action: str) -> tuple[int, dict[str, Any]]:
        steps = jobs[job]["steps"]
        found = [(i, st) for i, st in enumerate(steps) if st.get("uses", "").startswith(action)]
        assert len(found) == 1
        return found[0]

    save_at, save = cache_step("test", "actions/cache/save@")
    restore_at, restore = cache_step("refresh", "actions/cache/restore@")
    test_ids = [step.get("id") for step in jobs["test"]["steps"]]
    refresh_ids = [step.get("id") for step in jobs["refresh"]["steps"]]
    assert test_ids.index("pins") < save_at < test_ids.index("tests")
    assert refresh_ids.index("fetch") > restore_at
    assert save["with"] == restore["with"]
    assert save["with"]["path"] == "data/raw"
    assert "github.run_id" in save["with"]["key"]
    assert "github.run_attempt" in save["with"]["key"]
    assert "restore-keys" not in restore["with"]
    assert "fail-on-cache-miss" not in restore["with"]


@pytest.mark.parametrize("job_name", list(load("data-refresh.yml")["jobs"]))
def test_each_reporting_job_lists_the_ids_of_its_steps_and_reports_on_failure(
    job_name: str,
) -> None:
    job = load("data-refresh.yml")["jobs"][job_name]
    ids = [step["id"] for step in job["steps"] if "id" in step]
    report = job["steps"][-1]
    assert report["env"]["STEPS"].split() == ids
    assert report["if"] == "${{ failure() }}"
    assert "report-failed-step.sh" in report["run"]


def test_refresh_steps_use_bash_so_that_a_failure_before_tee_stops_the_run() -> None:
    assert load("data-refresh.yml")["defaults"]["run"]["shell"] == "bash"


SCRIPT = WORKFLOWS.parent / "scripts" / "report-refresh-failure.sh"
WRAPPER = WORKFLOWS.parent / "scripts" / "report-failed-step.sh"
FAKE_GH = """#!/usr/bin/env bash
echo "$*" >> "$CALLS"
if [ "$2" = list ]; then
  printf '%s' "${OPEN_ISSUE:-}"
  exit 0
fi
while [ $# -gt 0 ]; do
  if [ "$1" = --body-file ]; then cp "$2" "$POSTED"; fi
  shift
done
"""


def run_script(
    tmp_path: Path,
    log: bytes | None,
    step: str = "fetch",
    token: str = "",
    open_issue: str = "",
    use_log_dir: bool = True,
    locale: str | None = None,
    outcomes: dict[str, str] | None = None,
) -> tuple[str, str]:
    """Run the report script with a fake `gh`; return the posted text and the `gh` calls."""
    fake = tmp_path / "bin" / "gh"
    fake.parent.mkdir()
    fake.write_text(FAKE_GH, encoding="utf-8")
    fake.chmod(0o755)
    logs = tmp_path / "logs"
    logs.mkdir()
    if log is not None:
        (logs / f"{step}.log").write_bytes(log + b"\n")
    posted = tmp_path / "posted.txt"
    calls = tmp_path / "calls.txt"
    env = {
        "PATH": f"{fake.parent}:{os.environ['PATH']}",
        "FAILED_STEP": step,
        "RUN_URL": "https://example.test/run/1",
        "POSTED": str(posted),
        "CALLS": str(calls),
        "HF_TOKEN": token,
        "OPEN_ISSUE": open_issue,
    }
    if locale is not None:
        env["LANG"] = locale
    script = SCRIPT
    if outcomes is not None:
        script = WRAPPER
        env["STEPS"] = "forced fetch pins tests"
        env["OUTCOMES"] = json.dumps({k: {"outcome": v} for k, v in outcomes.items()})
    if use_log_dir:
        env["LOG_DIR"] = str(logs)
    subprocess.run(["bash", str(script)], env=env, check=True, capture_output=True)
    return posted.read_text(encoding="utf-8"), calls.read_text(encoding="utf-8")


def post(tmp_path: Path, error_line: str, step: str = "fetch", token: str = "") -> str:
    return run_script(tmp_path, error_line.encode(), step, token)[0]


def test_error_line_is_fenced_longer_than_its_backticks(tmp_path: Path) -> None:
    line = "ERROR @maintainer see ````` [x](https://a.test) https://b.test/x"
    lines = post(tmp_path, line).splitlines()
    fence = "`" * 6
    assert lines[0] == fence
    closing = lines.index(fence, 1)
    assert any(item.endswith(line) for item in lines[1:closing])


def test_token_value_is_not_posted(tmp_path: Path) -> None:
    text = post(tmp_path, "ERROR upload refused for secret-value-123", token="secret-value-123")
    assert "secret-value-123" not in text
    assert "ERROR upload refused for ***" in text


def test_issue_opens_when_the_log_folder_is_not_set(tmp_path: Path) -> None:
    text, calls = run_script(tmp_path, None, step="setup", use_log_dir=False)
    assert "issue create" in calls
    assert "Step: setup" in text


def test_a_very_long_error_line_is_cut_and_posted_from_a_file(tmp_path: Path) -> None:
    text, calls = run_script(tmp_path, b"ERROR start " + b"x" * 300_000)
    assert "issue create" in calls
    assert "--body-file" in calls
    assert len(text) < 65_536
    assert "ERROR start xxx" in text
    assert "cut to 2000 characters" in text


def test_a_cut_does_not_leave_part_of_a_token(tmp_path: Path) -> None:
    token = "secret-value-123"
    line = "ERROR " + "x" * 1984 + token + "y" * 100
    text, _ = run_script(tmp_path, line.encode(), token=token)
    pieces = [token[i : i + 6] for i in range(len(token) - 5)]
    assert not any(piece in text for piece in pieces)
    assert "***" in text
    assert "cut to 2000 characters" in text


def test_a_null_byte_in_the_log_keeps_the_error_line(tmp_path: Path) -> None:
    text, _ = run_script(tmp_path, b"ERROR bad\x00byte")
    assert "Error: ERROR bad" in text


def test_only_issues_of_the_workflow_are_found_and_the_open_one_gets_the_comment(
    tmp_path: Path,
) -> None:
    text, calls = run_script(tmp_path, b"ERROR again", open_issue="42")
    listing = next(line for line in calls.splitlines() if line.startswith("issue list"))
    assert "--author app/github-actions" in listing
    assert "issue comment 42" in calls
    assert "issue create" not in calls
    assert "ERROR again" in text


def test_the_cut_counts_characters_under_the_c_locale(tmp_path: Path) -> None:
    body = run_script(tmp_path, ("ERROR " + "\u20ac" * 3000).encode(), locale="C")[0]
    assert "cut to 2000 characters" in body


GENERIC_ADVICE = "Read the error line and the log of the step."


def lock_of(sha: str | None) -> Lockfile:
    entries = {} if sha is None else {"a.txt": LockedFile("a.txt", 1, sha, "2026-11-26")}
    return Lockfile({"ameco-net-lending": entries})


@pytest.mark.parametrize(
    ("committed", "with_last_update", "must_say", "must_not_say"),
    [
        ("a" * 64, True, "changed upstream", "Fill it"),
        (None, True, "nothing changed upstream", "Fill it"),
        (None, False, "Fill it", "nothing changed upstream"),
        ("a" * 64, False, "Fill it", "Read the date of last update again"),
    ],
    ids=["changed", "no entry", "no entry and no last_update", "changed and no last_update"],
)
def test_the_advice_of_a_pins_failure_fits_each_pin_check_message(
    tmp_path: Path,
    committed: str | None,
    with_last_update: bool,
    must_say: str,
    must_not_say: str,
) -> None:
    source = load_manifest(MANIFEST_DIR)["ameco-net-lending"]
    if not with_last_update:
        source = dataclasses.replace(source, last_update=None)
    problems = pin_problems(lock_of(committed), lock_of("b" * 64), {source.id: source})
    assert len(problems) == 1
    text = post(tmp_path, f"ERROR {problems[0]}", step="pins")
    advice = text.split("Run: https://example.test/run/1")[1]
    assert must_say in advice
    assert must_not_say not in advice
    assert GENERIC_ADVICE not in advice
    assert "Nothing was published." in advice
    assert "The next run publishes after the pull request merges." in advice


def test_the_advice_of_a_pins_failure_with_an_unknown_line_gives_no_step(tmp_path: Path) -> None:
    advice = post(tmp_path, "ERROR manifest: bad entry", step="pins")
    assert GENERIC_ADVICE in advice
    assert "step that it gives" not in advice


@pytest.mark.parametrize(
    ("outcomes", "step"),
    [
        ({"fetch": "success", "pins": "failure", "tests": "skipped"}, "pins"),
        ({"fetch": "success"}, "setup"),
    ],
    ids=["a step of the middle", "no step failed: setup"],
)
def test_the_failed_step_is_the_first_step_whose_outcome_is_failure(
    tmp_path: Path, outcomes: dict[str, str], step: str
) -> None:
    text, calls = run_script(tmp_path, b"ERROR x", step=step, outcomes=outcomes)
    assert f"Step: {step}" in text
    assert "issue create" in calls


def test_a_failed_test_run_gives_its_failed_test_and_its_own_advice(tmp_path: Path) -> None:
    log = (
        b"ERROR    core.cli:cli.py:207 table 'nomenclature': bad\n=== summary ===\n"
        b"FAILED tests/test_a.py::test_b - assert 1 == 2\n=== 1 failed ==="
    )
    text, _ = run_script(tmp_path, log, step="tests")
    assert "Error: FAILED tests/test_a.py::test_b - assert 1 == 2" in text
    assert "Nothing was published." in text
    assert "Read the log of the step." not in text
