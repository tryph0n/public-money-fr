import dataclasses
import functools
import json
import os
import re
import subprocess
import traceback
import urllib.error
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from typing import Any

import httpx2
import pytest
import yaml
from huggingface_hub import GitRefInfo, GitRefs
from huggingface_hub.errors import HfHubHTTPError

from core.cli import PUBLISH_REFUSED, REFUSAL_EXIT_CODE
from core.cli import main as cli_main
from core.fetch.fetcher import Fetcher, UnavailableSource, write_unavailable
from core.fetch.http import FetchError, HttpClient
from core.fetch.lockfile import LockedFile, Lockfile
from core.fetch.pins import pin_findings
from core.fetch.unavailable import main as unavailable_main
from core.publish import publisher
from core.publish.card import CardError
from core.publish.card_check import CardRejectedError, check_card
from core.publish.dataset_text import DATASET_TEXTS, VersionsFileError, with_versions
from core.publish.errors import PublishStop
from core.publish.freshness import StaleDateError
from core.publish.publisher import PublishError
from core.sources.manifest import MANIFEST_DIR, load_manifest
from tests.blocked_support import NO_BUILDER, run_pins
from tests.fake_server import body, limited, reset, running_server
from tests.gh_support import install_fake_gh
from tests.publish_support import AMECO, LOCK, relocked, session_answering, write_macro
from tests.silent_host_support import FakeTime, silence_hosts
from tests.test_fetcher import hosts_manifest, run_fetch, serve_records

WORKFLOWS = Path(__file__).parent.parent / ".github" / "workflows"


def load(name: str) -> dict[str, Any]:
    return yaml.safe_load((WORKFLOWS / name).read_text(encoding="utf-8"))


def all_workflows() -> dict[str, dict[str, Any]]:
    return {path.name: load(path.name) for path in sorted(WORKFLOWS.glob("*.y*ml"))}


REFRESH_JOBS = load("data-refresh.yml")["jobs"]
#: The jobs whose steps have ids: each reports a failed step. `upstream-change` has one step.
REPORTING_JOBS = [
    name for name, job in REFRESH_JOBS.items() if any("id" in s for s in job["steps"])
]
PIN_REPORT_PATH = '"$RUNNER_TEMP/pins.json"'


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


def test_ci_lints_the_workflows_and_builds_the_site_without_the_dev_group() -> None:
    jobs = load("ci.yml")["jobs"]
    lint = [s["run"] for s in jobs["workflows"]["steps"] if "run" in s]
    assert any(re.search(r"actionlint-py==\d+(\.\d+)+ actionlint$", run) for run in lint)
    build = [s["run"] for s in jobs["site"]["steps"] if "run" in s]
    assert build.index("uv sync --locked --no-dev") < next(
        i for i, run in enumerate(build) if "web.build" in run
    )
    assert "--no-dev" not in " ".join(r for s in jobs["check"]["steps"] if (r := s.get("run")))


def test_only_the_two_publishing_workflows_name_the_token_and_use_its_environment() -> None:
    publishing = {"data-refresh.yml", "hf-publish-check.yml"}
    named = {
        path.name
        for path in WORKFLOWS.glob("*.y*ml")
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
    assert any(re.search(r"uv run .*pytest", run) for run in runs)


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


def test_the_coverage_check_runs_after_publish() -> None:
    steps = load("data-refresh.yml")["jobs"]["refresh"]["steps"]
    ids = [step.get("id") for step in steps]
    assert ids.index("publish") < ids.index("coverage")
    run = steps[ids.index("coverage")]["run"]
    assert run.endswith(f"python -m core coverage --check --blocked {PIN_REPORT_PATH}")


def refresh_steps() -> dict[str, dict[str, Any]]:
    return {
        step["id"]: step
        for step in load("data-refresh.yml")["jobs"]["refresh"]["steps"]
        if "id" in step
    }


def test_the_pin_check_writes_the_report_and_each_step_that_skips_blocked_datasets_reads_it() -> (
    None
):
    steps = refresh_steps()
    assert steps["pins"]["run"].endswith(f"--report {PIN_REPORT_PATH}")
    for name in ("build", "validate", "publish", "coverage"):
        assert f"--blocked {PIN_REPORT_PATH}" in steps[name]["run"], name


def test_the_step_upstream_runs_after_publish_and_after_a_failed_step_not_after_failed_pins() -> (
    None
):
    steps = load("data-refresh.yml")["jobs"]["refresh"]["steps"]
    ids = [step.get("id") for step in steps]
    step = steps[ids.index("upstream")]
    assert ids.index("publish") < ids.index("coverage") < ids.index("upstream") < len(steps) - 1
    assert steps[-1]["name"] == "Report the failure"
    assert "!cancelled()" in step["if"]
    assert "steps.pins.outcome == 'success'" in step["if"]
    assert "HF_TOKEN" not in yaml.safe_dump(step)
    assert "secrets." not in yaml.safe_dump(step)
    assert {"GH_TOKEN", "GH_REPO", "RUN_URL", "PIN_REPORT", "FORCE_PIN_CHANGE"} <= set(step["env"])
    assert step["env"]["PIN_REPORT"] == "${{ runner.temp }}/pins.json"
    assert step["env"]["FORCE_PIN_CHANGE"] == "${{ inputs.force_pin_change }}"


def test_the_job_upstream_change_fails_on_purpose_after_a_refresh_that_wrote_the_output() -> None:
    jobs = load("data-refresh.yml")["jobs"]
    assert jobs["refresh"]["outputs"] == {"message": "${{ steps.upstream.outputs.message }}"}
    job = jobs["upstream-change"]
    assert job["name"] == "Pinned source changed upstream"
    assert job["needs"] == "refresh"
    assert "!cancelled()" in job["if"]
    assert "needs.refresh.outputs.message != ''" in job["if"]
    assert job["permissions"] == {}
    for key in ("continue-on-error", "environment", "container", "services", "uses"):
        assert key not in job, key
    assert "secrets." not in yaml.safe_dump(job)
    assert "HF_TOKEN" not in yaml.safe_dump(job)
    (step,) = job["steps"]
    assert "uses" not in step
    assert step["env"] == {"MESSAGE": "${{ needs.refresh.outputs.message }}"}
    lines = step["run"].splitlines()
    assert lines == [
        'echo "::error title=Pinned source changed upstream::$MESSAGE"',
        "exit 1",
    ]


def test_the_tests_run_on_the_committed_lockfile_not_on_the_one_that_the_fetch_wrote() -> None:
    steps = load("data-refresh.yml")["jobs"]["test"]["steps"]
    ids = [step.get("id") for step in steps]
    back = 'cp "$RUNNER_TEMP/committed.lock.json" sources.lock.json'
    restored = next((i for i, s in enumerate(steps) if s.get("run") == back), -1)
    assert ids.index("pins") < restored < ids.index("tests")


def test_the_input_force_pin_change_changes_the_committed_copy_before_the_pin_check() -> None:
    workflow = load("data-refresh.yml")
    # PyYAML reads the key `on` as True.
    inputs = workflow[True]["workflow_dispatch"]["inputs"]
    assert inputs["force_pin_change"]["type"] == "boolean"
    assert inputs["force_pin_change"]["default"] is False
    steps = workflow["jobs"]["refresh"]["steps"]
    copy = next(i for i, s in enumerate(steps) if "cp sources.lock.json" in s.get("run", ""))
    forcing = next(i for i, s in enumerate(steps) if "core.fetch.force_pin" in s.get("run", ""))
    pins = next(i for i, s in enumerate(steps) if s.get("id") == "pins")
    assert copy < forcing < pins
    assert steps[forcing]["if"] == "${{ inputs.force_pin_change }}"
    assert steps[forcing]["run"].endswith('force_pin "$RUNNER_TEMP/committed.lock.json"')


@pytest.mark.parametrize("job_name", REPORTING_JOBS)
def test_each_reporting_job_lists_the_ids_of_its_steps_and_reports_on_failure(
    job_name: str,
) -> None:
    job = load("data-refresh.yml")["jobs"][job_name]
    ids = [step["id"] for step in job["steps"] if "id" in step]
    report = job["steps"][-1]
    assert report["env"]["STEPS"].split() == ids
    assert report["if"] == "${{ failure() }}"
    assert "report-failed-step.sh" in report["run"]


@pytest.mark.parametrize("job_name", REPORTING_JOBS)
def test_each_step_with_an_id_runs_its_command_through_run_logged(job_name: str) -> None:
    job = load("data-refresh.yml")["jobs"][job_name]
    for step in job["steps"]:
        if "id" in step:
            assert step["run"].startswith(f"bash .github/scripts/run-logged.sh {step['id']} ")


SITE_JOBS = load("pages.yml")["jobs"]


@pytest.mark.parametrize(
    ("job", "all_steps"),
    [
        *[
            pytest.param(job, False, id=f"data-refresh-{name}")
            for name, job in REFRESH_JOBS.items()
            if name in REPORTING_JOBS
        ],
        *[pytest.param(job, True, id=f"pages-{name}") for name, job in SITE_JOBS.items()],
    ],
)
def test_each_reporting_step_has_a_limit_and_the_limits_sum_below_the_job_limit(
    job: dict[str, Any], all_steps: bool
) -> None:
    """A job that passes its own limit is cancelled and opens no issue: a step fails first."""
    limits = [step.get("timeout-minutes") for step in job["steps"] if all_steps or "id" in step]
    assert limits
    assert all(isinstance(limit, int) and limit > 0 for limit in limits), limits
    assert sum(limits) < job["timeout-minutes"]


NO_DEV_VALUES = {"1", "true"}
DEV_FLAGS = {"--dev", "--only-dev", "--all-groups", "--group=dev"}


def installs_dev(run: str, env: dict[str, Any]) -> bool:
    """Say whether a `run` script installs, or can install, the group `dev` of the project.

    A `uv` command that is neither `sync` nor `run` counts as an install, and `uv run` counts
    unless it cannot sync (`--no-sync`) or leaves out the group (`--no-dev`). This is a text
    check of the `run` scripts, not a proof: it does not see a script file that runs `uv sync`,
    `uv run --with pytest`, `pipx run ruff`, or a `--no-dev` placed after the command.
    """
    if re.search(r"\bpip3?\s+install\b", run):
        return True
    for command in re.findall(r"(?<![\w.-])uvx?\s[^|&;\n]*", run):
        words = [word.strip("'\"") for word in command.split()]
        no_dev = "--no-dev" in words or str(env.get("UV_NO_DEV")) in NO_DEV_VALUES
        pairs = list(zip(words, words[1:], strict=False))
        asks_dev = bool(DEV_FLAGS & set(words)) or ("--group", "dev") in pairs
        if asks_dev or words[0] != "uv" or words[1] not in {"sync", "run"}:
            return True
        if not (no_dev or (words[1] == "run" and "--no-sync" in words)):
            return True
    return False


def restores_package_cache(step: dict[str, Any]) -> bool:
    """Say whether a step can restore a cache other than the raw files of the refresh."""
    uses = step.get("uses", "")
    options = step.get("with", {})
    if uses.startswith("astral-sh/setup-uv@"):
        return options.get("enable-cache") is not False
    if uses.startswith("actions/cache/save@"):
        return False
    if uses.startswith("actions/cache/restore@"):
        return options.get("path") != "data/raw"
    if uses.startswith("actions/cache@"):
        return True
    return any("cache" in key and value for key, value in options.items())


def job_installs_dev(job: dict[str, Any], steps: list[dict[str, Any]]) -> bool:
    return any(
        installs_dev(step["run"], {**job.get("env", {}), **step.get("env", {})})
        for step in steps
        if "run" in step
    )


UV = "astral-sh/setup-uv@" + "a" * 40


@pytest.mark.parametrize(
    ("run", "env", "expected"),
    [
        ("uv sync --locked", {}, True),
        ("uv sync --locked --no-dev", {}, False),
        ("bash -c 'uv sync --locked'", {}, True),
        ("bash -c 'uv sync --no-dev --group dev'", {}, True),
        ("bash -c 'uv sync --locked --no-dev'", {}, False),
        ("uv run python -m core fetch", {}, True),
        ("uv run python -m core fetch", {"UV_NO_DEV": "1"}, False),
        ("bash run-logged.sh fetch uv run --no-sync python -m core fetch", {}, False),
        ("uv run --no-dev python -m core fetch", {}, False),
        ("uv sync --locked --no-dev --group dev", {}, True),
        ("uv sync --locked --all-groups", {"UV_NO_DEV": "1"}, True),
        ("uv pip install pytest", {"UV_NO_DEV": "1"}, True),
        ("python -m pip install pytest", {}, True),
        ("echo done", {}, False),
    ],
)
def test_the_dev_install_check_fails_closed(run: str, env: dict[str, Any], expected: bool) -> None:
    assert installs_dev(run, env) is expected


@pytest.mark.parametrize(
    ("step", "expected"),
    [
        ({"uses": UV}, True),
        ({"uses": UV, "with": {"enable-cache": True}}, True),
        ({"uses": UV, "with": {"enable-cache": "auto"}}, True),
        ({"uses": UV, "with": {"enable-cache": False}}, False),
        ({"uses": "actions/cache/restore@x", "with": {"path": "data/raw"}}, False),
        ({"uses": "actions/cache/restore@x", "with": {"path": "~/.cache/uv"}}, True),
        ({"uses": "actions/cache@x", "with": {"path": "data/raw"}}, True),
        ({"uses": "actions/setup-python@x", "with": {"cache": "pip"}}, True),
        ({"uses": "actions/checkout@x", "with": {"persist-credentials": False}}, False),
    ],
)
def test_the_package_cache_check_fails_closed(step: dict[str, Any], expected: bool) -> None:
    assert restores_package_cache(step) is expected


NOT_BROWSER = re.compile(r"""(?:^|\s)-m\s+(['"]?)not browser\1(?=\s|$)""")


def leaves_out_browser_tests(run: str) -> bool:
    """Say whether a `pytest` command line leaves out the marker of the browser tests."""
    return bool(re.search(r"\bpytest\b", run)) and bool(NOT_BROWSER.search(run))


def installs_browser(run: str) -> bool:
    """Say whether a `run` script installs or starts a browser through Playwright."""
    return bool(re.search(r"\bplaywright\b", run))


@pytest.mark.parametrize(
    ("run", "left_out", "installs"),
    [
        ("uv run --no-sync pytest -rsfE -m 'not browser'", True, False),
        ('bash run-logged.sh tests uv run pytest -m "not browser" -rsfE', True, False),
        ("uv run pytest -m not browser", True, False),
        ("uv run --no-sync pytest -rsfE", False, False),
        ("uv run pytest -m browser", False, False),
        ("uv run pytest -m 'not browsers'", False, False),
        ("uv run pytest -k 'not browser'", False, False),
        ("echo -m 'not browser'", False, False),
        ("uv run playwright install --with-deps --only-shell chromium", False, True),
        ("uv run python -m playwright install chromium", False, True),
    ],
)
def test_the_checks_of_the_browser_marker_and_of_the_browser_install_fail_closed(
    run: str, left_out: bool, installs: bool
) -> None:
    assert leaves_out_browser_tests(run) is left_out
    assert installs_browser(run) is installs


def test_the_refresh_tests_leave_out_the_browser_tests_and_install_no_browser() -> None:
    steps = REFRESH_JOBS["test"]["steps"]
    runs = [step["run"] for step in steps if "run" in step]
    pytest_runs = [run for run in runs if re.search(r"\bpytest\b", run)]
    assert pytest_runs
    assert all(leaves_out_browser_tests(run) for run in pytest_runs)
    assert not any(installs_browser(run) for run in runs)


def jobs_where(keep: Callable[[dict[str, Any]], bool]) -> list[Any]:
    return [
        pytest.param(job, id=f"{name}:{job_name}")
        for name, workflow in all_workflows().items()
        for job_name, job in workflow["jobs"].items()
        if keep({**job, "env": {**workflow.get("env", {}), **job.get("env", {})}})
    ]


def has_step_using(job: dict[str, Any], action: str) -> bool:
    return any(step.get("uses", "").startswith(action) for step in job["steps"])


TOKEN_JOBS = jobs_where(lambda job: "HF_TOKEN" in yaml.safe_dump(job))
SAVING_JOBS = jobs_where(lambda job: has_step_using(job, "actions/cache/save@"))


def test_the_job_checks_find_the_refresh_the_publish_check_and_the_job_test() -> None:
    assert {p.id for p in TOKEN_JOBS} == {
        "data-refresh.yml:refresh",
        "hf-publish-check.yml:hf-check",
    }
    assert {p.id for p in SAVING_JOBS} == {"data-refresh.yml:test"}


@pytest.mark.parametrize("job", TOKEN_JOBS)
def test_a_job_with_the_token_installs_no_dev_tool_and_restores_no_package_cache(
    job: dict[str, Any],
) -> None:
    assert not job_installs_dev(job, job["steps"])
    assert not any(restores_package_cache(step) for step in job["steps"])


@pytest.mark.parametrize("job", SAVING_JOBS)
def test_a_job_that_saves_a_cache_has_no_dev_tool_before_the_save_and_no_package_cache(
    job: dict[str, Any],
) -> None:
    saves = [i for i, s in enumerate(job["steps"]) if "actions/cache/save@" in s.get("uses", "")]
    assert not job_installs_dev(job, job["steps"][: saves[0]])
    assert not any(restores_package_cache(step) for step in job["steps"])


def test_refresh_steps_use_bash_so_that_a_failure_before_tee_stops_the_run() -> None:
    assert load("data-refresh.yml")["defaults"]["run"]["shell"] == "bash"


SCRIPT = WORKFLOWS.parent / "scripts" / "report-refresh-failure.sh"
WRAPPER = WORKFLOWS.parent / "scripts" / "report-failed-step.sh"


def run_script(
    tmp_path: Path,
    log: bytes | None,
    step: str = "fetch",
    token: str = "",
    open_issue: str = "",
    use_log_dir: bool = True,
    locale: str | None = None,
    outcomes: dict[str, str] | None = None,
    exit_code: str | None = "1",
) -> tuple[str, str]:
    """Run the report script with a fake `gh`; return the posted text and the `gh` calls."""
    logs = tmp_path / "logs"
    logs.mkdir()
    if log is not None:
        (logs / f"{step}.log").write_bytes(log + b"\n")
        if exit_code is not None:
            (logs / f"{step}.exit").write_text(f"{exit_code}\n", encoding="utf-8")
    gh = install_fake_gh(tmp_path)
    env = {
        **gh,
        "FAILED_STEP": step,
        "RUN_URL": "https://example.test/run/1",
        "HF_TOKEN": token,
        "OPEN_ISSUE": open_issue,
    }
    if locale is not None:
        env["LANG"] = locale
    script = SCRIPT
    if outcomes is not None:
        script = WRAPPER
        env["STEPS"] = (
            "forced fetch pins tests build validate publish coverage upstream unavailable"
        )
        env["OUTCOMES"] = json.dumps({k: {"outcome": v} for k, v in outcomes.items()})
    if use_log_dir:
        env["LOG_DIR"] = str(logs)
    subprocess.run(["bash", str(script)], env=env, check=True, capture_output=True)
    return (
        Path(env["POSTED"]).read_text(encoding="utf-8"),
        Path(env["CALLS"]).read_text(encoding="utf-8"),
    )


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
    assert "label" not in calls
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
    ("with_last_update", "must_say", "must_not_say"),
    [
        (True, "nothing changed upstream", "Fill it"),
        (False, "Fill it", "nothing changed upstream"),
    ],
    ids=["no entry", "no entry and no last_update"],
)
def test_the_advice_of_a_pins_failure_fits_each_pin_check_message(
    tmp_path: Path,
    with_last_update: bool,
    must_say: str,
    must_not_say: str,
) -> None:
    source = load_manifest(MANIFEST_DIR)["ameco-net-lending"]
    if not with_last_update:
        source = dataclasses.replace(source, last_update=None)
    findings = pin_findings(lock_of(None), lock_of("b" * 64), {source.id: source})
    assert len(findings) == 1
    text = post(tmp_path, f"ERROR {findings[0].message}", step="pins")
    advice = text.split("Run: https://example.test/run/1")[1]
    assert must_say in advice
    assert must_not_say not in advice
    assert GENERIC_ADVICE not in advice
    assert "Nothing was published." in advice
    assert "After the pull request merges, run the workflow by hand to publish at once" in advice
    assert "else the next scheduled run publishes." in advice


def test_the_advice_of_a_pins_failure_with_an_unknown_line_gives_no_step(tmp_path: Path) -> None:
    advice = post(tmp_path, "ERROR manifest: bad entry", step="pins")
    assert GENERIC_ADVICE in advice
    assert "step that it gives" not in advice


@pytest.mark.parametrize(
    ("outcomes", "step"),
    [
        ({"fetch": "success", "pins": "failure", "tests": "skipped"}, "pins"),
        ({"publish": "success", "coverage": "failure"}, "coverage"),
        ({"fetch": "success"}, "setup"),
    ],
    ids=[
        "a step of the middle",
        "the coverage check after publish",
        "no step failed: setup",
    ],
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


STOPPED_LINE = "INFO execution-2013: stored a.csv (12 bytes)"


@pytest.mark.parametrize(
    ("step", "exit_code", "must_say", "must_not_say"),
    [
        ("fetch", None, "find the host that was slow", "Check that the host answers"),
        ("pins", None, "read the log of the step", "changed upstream"),
        ("tests", None, "read the log of the step", "A test failed"),
        ("tests", "0", "read the log of the step", "A test failed"),
        ("publish", None, "Some datasets may be uploaded", "Nothing was published"),
        ("coverage", None, "The step publish passed", "Nothing was published"),
        ("upstream", None, "may be missing", "Nothing was published"),
        (
            "unavailable",
            None,
            "names no source whose host was unavailable",
            "Nothing was published",
        ),
    ],
    ids=[
        "fetch",
        "pins",
        "tests",
        "command ended with 0 after the limit",
        "publish",
        "coverage",
        "upstream",
        "unavailable",
    ],
)
def test_a_step_that_passed_its_limit_says_so_and_blames_no_test_pin_or_file(
    tmp_path: Path, step: str, exit_code: str | None, must_say: str, must_not_say: str
) -> None:
    text, calls = run_script(
        tmp_path,
        STOPPED_LINE.encode(),
        step=step,
        outcomes={step: "failure"},
        exit_code=exit_code,
    )
    assert "issue create" in calls
    assert f"Step: {step}" in text
    assert "the step passed its time limit; last line of its log: " + STOPPED_LINE in text
    assert must_say in text
    assert must_not_say not in text


def test_the_issue_of_a_fetch_that_passed_its_limit_names_the_host_of_its_retry_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def time_out(self: HttpClient, url: str, deadline: float) -> tuple[bytes, str]:
        raise urllib.error.URLError(TimeoutError("timed out"))

    monkeypatch.setattr(HttpClient, "_once", time_out)
    with pytest.raises(FetchError):
        HttpClient(max_attempts=2, sleep=lambda _: None).get("https://www.ccomptes.fr/a.csv")
    record = caplog.records[-1]
    assert "(try 1 of 2)" in record.getMessage()
    last_line = f"{record.levelname} {record.getMessage()}"
    text, _ = run_script(
        tmp_path,
        last_line.encode(),
        step="fetch",
        outcomes={"fetch": "failure"},
        exit_code=None,
    )
    assert "Host: www.ccomptes.fr\n" in text


def test_a_failed_report_of_a_changed_pin_says_that_the_unblocked_datasets_were_published(
    tmp_path: Path,
) -> None:
    text, _ = run_script(
        tmp_path, b"ERROR gh: HTTP 500", "upstream", outcomes={"upstream": "failure"}
    )
    advice = text.split("Run: https://example.test/run/1")[1]
    assert "Error: ERROR gh: HTTP 500" in text
    assert "Host: none, the report of a changed pin failed" in text
    assert "that no changed pin and no unavailable source blocks were published" in advice
    assert 'the issue "Pinned source changed upstream" may be missing' in advice
    assert "Nothing was published" not in advice
    assert GENERIC_ADVICE not in advice


def test_a_step_that_failed_by_itself_is_not_reported_as_stopped(tmp_path: Path) -> None:
    text, _ = run_script(tmp_path, b"ERROR a test broke", "tests", outcomes={"tests": "failure"})
    assert "time limit" not in text
    assert "Error: ERROR a test broke" in text


RUN_LOGGED = WORKFLOWS.parent / "scripts" / "run-logged.sh"


@pytest.mark.parametrize("code", [0, 3])
def test_run_logged_copies_the_output_and_records_the_exit_code(tmp_path: Path, code: int) -> None:
    command = f"echo out-line; exit {code}"
    done = subprocess.run(
        ["bash", str(RUN_LOGGED), "fetch", "bash", "-c", command],
        env={**os.environ, "LOG_DIR": str(tmp_path)},
        capture_output=True,
        text=True,
    )
    assert done.returncode == code
    assert done.stdout == "out-line\n"
    assert (tmp_path / "fetch.log").read_text(encoding="utf-8") == "out-line\n"
    assert (tmp_path / "fetch.exit").read_text(encoding="utf-8") == f"{code}\n"


@pytest.mark.parametrize(
    ("line", "exit_code", "must_say", "must_not_say"),
    [
        (
            "ERROR docs/coverage/rows_by_stage.csv: cell revenue, 2023: committed 3, built 4",
            "1",
            "pull request with the new files",
            "could not compare",
        ),
        (
            "ERROR docs/coverage/rows_by_stage.csv: missing; run the coverage command to write it",
            "1",
            "pull request with the new files",
            "could not compare",
        ),
        (
            "ERROR data/b/state_budget_lines.parquet: missing; build table 'state_budget_lines'",
            "2",
            "could not compare",
            "pull request with the new files",
        ),
        (
            "ERROR data/b/state_budget_lines.parquet: Parquet magic bytes not found in footer",
            "2",
            "could not compare",
            "pull request with the new files",
        ),
        (
            "KeyError: 'stage'",
            "1",
            "ended with no error line",
            "pull request with the new files",
        ),
    ],
    ids=[
        "stale summary",
        "missing summary file",
        "missing built table",
        "unreadable built table",
        "crash with no error line",
    ],
)
def test_the_advice_of_the_coverage_check_follows_its_exit_code_and_says_the_tables_were_published(
    tmp_path: Path, line: str, exit_code: str, must_say: str, must_not_say: str
) -> None:
    text = run_script(tmp_path, line.encode(), step="coverage", exit_code=exit_code)[0]
    advice = text.split("Run: https://example.test/run/1")[1]
    assert f"Error: {line}" in text
    assert "The step publish passed" in advice
    assert must_say in advice
    assert must_not_say not in advice
    assert "Nothing was published." not in advice
    assert GENERIC_ADVICE not in advice


@pytest.mark.parametrize(
    ("line", "exit_code", "must_say", "must_not_say"),
    [
        (
            "ERROR 127.0.0.1: HTTP 404 for http://127.0.0.1/x",
            "1",
            "Read the error line and the log of the step",
            "a new run gets the same refusal",
        ),
        (
            "KeyError: 'stage'",
            "1",
            "a crash of Python",
            "a new run gets the same refusal",
        ),
    ],
    ids=["other fetch error", "crash of Python"],
)
def test_the_advice_of_a_failed_fetch_follows_its_exit_code_and_never_asks_to_check_the_host(
    tmp_path: Path, line: str, exit_code: str, must_say: str, must_not_say: str
) -> None:
    text = run_script(tmp_path, line.encode(), step="fetch", exit_code=exit_code)[0]
    advice = text.split("Run: https://example.test/run/1")[1]
    assert f"Error: {line}" in text
    assert must_say in advice
    assert must_not_say not in advice
    assert "answers" not in advice


def publish_advice(tmp_path: Path, error_line: str) -> str:
    """Return the advice that the issue gives for a log whose first error line is the given one."""
    report = tmp_path / "report"
    report.mkdir()
    text = post(report, error_line, step="publish")
    return text.split("Run: https://example.test/run/1")[1]


def all_subclasses(cls: type) -> set[type]:
    found = set(cls.__subclasses__())
    for sub in list(found):
        found |= all_subclasses(sub)
    return found


def stop_no_table(tmp_path: Path, mp: pytest.MonkeyPatch) -> str:
    with pytest.raises(PublishError) as error:
        publisher.prepare("core", [], load_manifest())
    return str(error.value)


def stop_not_parquet(tmp_path: Path, mp: pytest.MonkeyPatch) -> str:
    path = tmp_path / "a.parquet"
    path.write_text("not parquet", encoding="utf-8")
    with pytest.raises(PublishError, match="is not a readable Parquet file") as error:
        publisher.prepare("core", [path], load_manifest())
    return str(error.value)


def stop_two_files(tmp_path: Path, mp: pytest.MonkeyPatch) -> str:
    path = write_macro(tmp_path / "a.parquet")
    with pytest.raises(PublishError) as error:
        publisher.prepare("core", [path, path], load_manifest())
    return str(error.value)


def stop_versions_file(tmp_path: Path, mp: pytest.MonkeyPatch) -> str:
    (tmp_path / "core.json").write_text("<<<<<<< HEAD", encoding="utf-8")
    mp.setattr(publisher, "with_versions", functools.partial(with_versions, folder=tmp_path))
    path = write_macro(tmp_path / "a.parquet")
    with pytest.raises(VersionsFileError) as error:
        publisher.prepare("core", [path], load_manifest())
    return str(error.value)


def stop_no_summary(tmp_path: Path, mp: pytest.MonkeyPatch) -> str:
    mp.setitem(DATASET_TEXTS, "core", dataclasses.replace(DATASET_TEXTS["core"], summary=""))
    path = write_macro(tmp_path / "a.parquet")
    with pytest.raises(CardError) as error:
        publisher.prepare("core", [path], load_manifest())
    return str(error.value)


def stop_stale_date(tmp_path: Path, mp: pytest.MonkeyPatch) -> str:
    path = write_macro(tmp_path / "a.parquet")
    lock = relocked(LOCK, AMECO, sha256="f" * 64, series_sha256="e" * 64)
    with pytest.raises(StaleDateError) as error:
        publisher.run("core", [path], load_manifest(), lock, dry_run=True)
    return str(error.value)


def stop_card_rejected(tmp_path: Path, mp: pytest.MonkeyPatch) -> str:
    session_answering(mp, 400, '{"errors":[{"message":"bad key"}]}')
    with pytest.raises(CardRejectedError) as error:
        check_card("sam-bot/public-money-core", "x")
    return str(error.value)


def tag_failure(tmp_path: Path, mp: pytest.MonkeyPatch) -> str:
    """Return the message of a tag that the Hub refused after the upload."""

    class RefusingHub:
        def list_repo_refs(self, repo_id: str, *, repo_type: str) -> GitRefs:
            return GitRefs(
                branches=[GitRefInfo("main", "refs/heads/main", "c1")], converts=[], tags=[]
            )

        def create_tag(self, repo_id: str, *, tag: str, revision: str, repo_type: str) -> None:
            raise httpx2.ConnectError("(Request ID: x)\n\n403 Forbidden: no.")

    upload = publisher.Upload("sam-bot/public-money-core", {}, "h", 1, (), "0.9.0")
    with pytest.raises(publisher.TagError) as error:
        publisher.ensure_tag(RefusingHub(), upload, None)
    return str(error.value)


def test_the_advice_for_a_tag_that_failed_says_the_data_is_published_and_asks_for_no_fix(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    message = tag_failure(tmp_path, monkeypatch)
    assert "403" in message.splitlines()[0]
    advice = publish_advice(tmp_path, f"ERROR {message}")
    assert "is published, and only its version tag is missing" in advice
    assert "No pull request is needed" in advice
    assert "fix it in a pull request" not in advice.lower()
    assert "Nothing was published" not in advice


STOPS: dict[type, list[Callable[..., str]]] = {
    PublishError: [stop_no_table, stop_not_parquet, stop_two_files],
    CardError: [stop_no_summary],
    VersionsFileError: [stop_versions_file],
    StaleDateError: [stop_stale_date],
    CardRejectedError: [stop_card_rejected],
}
ALL_STOPS = [(cls, scenario) for cls, scenarios in STOPS.items() for scenario in scenarios]


def test_each_check_that_stops_a_publish_has_a_case_in_the_advice_test() -> None:
    assert set(STOPS) == all_subclasses(PublishStop)


@pytest.mark.usefixtures("test_tables_text", "hub_check_accepts")
@pytest.mark.parametrize(
    "scenario", [scenario for _, scenario in ALL_STOPS], ids=[s.__name__ for _, s in ALL_STOPS]
)
def test_the_advice_of_a_publish_failure_fits_each_check_that_stops_a_dataset(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    scenario: Callable[..., str],
) -> None:
    message = scenario(tmp_path, monkeypatch)
    advice = publish_advice(tmp_path, f"ERROR {message}")
    assert "fix it in a pull request" in advice.lower()
    assert "token" not in advice.lower()
    assert "Nothing was published" not in advice
    assert "may have been uploaded" in advice


def test_the_advice_of_the_check_of_validate_before_the_upload_says_that_nothing_was_published(
    tmp_path: Path,
) -> None:
    advice = publish_advice(tmp_path, "ERROR " + PUBLISH_REFUSED % "core, finance")
    assert "Nothing was published" in advice
    assert "may have been uploaded" not in advice
    assert "token" not in advice.lower()
    assert "pull request" in advice


@pytest.mark.usefixtures("test_tables_text")
def test_the_advice_of_a_missing_token_names_the_secret_and_the_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.delenv("HF_TOKEN", raising=False)
    path = write_macro(tmp_path / "a.parquet")
    assert publisher.run("core", [path], load_manifest(), LOCK, dry_run=False) == 1
    (line,) = [r.getMessage() for r in caplog.records if r.levelname == "ERROR"]
    advice = publish_advice(tmp_path, f"ERROR {line}")
    assert "secret HF_TOKEN of the GitHub environment huggingface" in advice
    assert "pull request" not in advice


@pytest.mark.usefixtures("hub_check_accepts")
def test_the_advice_of_a_publish_failure_with_a_traceback_is_the_text_for_the_library(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    session_answering(monkeypatch, 503, "down")
    with pytest.raises(HfHubHTTPError) as error:
        check_card("sam-bot/public-money-core", "x")
    log = "INFO sam-bot/public-money-core: checking\n" + "".join(
        traceback.format_exception(error.value)
    )
    advice = publish_advice(tmp_path, log.rstrip("\n"))
    assert "The error is the error of the Hugging Face library." in advice
    assert "Check the token and the datasets" in advice


UNAVAILABLE_PATH = '"$RUNNER_TEMP/unavailable.json"'
FETCHING_JOBS = ["test", "refresh"]


def fetch_step(job_name: str) -> dict[str, Any]:
    return next(s for s in REFRESH_JOBS[job_name]["steps"] if s.get("id") == "fetch")


@pytest.mark.parametrize("job_name", FETCHING_JOBS)
@pytest.mark.parametrize(("code", "passes"), [(0, True), (1, False), (2, False), (3, True)])
def test_the_fetch_step_passes_when_the_fetch_exits_0_or_3_only(
    tmp_path: Path, job_name: str, code: int, passes: bool
) -> None:
    fake = tmp_path / "bin" / "uv"
    fake.parent.mkdir()
    fake.write_text(f'#!/usr/bin/env bash\necho "$@"\nexit {code}\n', encoding="utf-8")
    fake.chmod(0o755)
    env = {
        **os.environ,
        "PATH": f"{fake.parent}{os.pathsep}{os.environ['PATH']}",
        "LOG_DIR": str(tmp_path),
        "RUNNER_TEMP": str(tmp_path),
    }

    done = subprocess.run(
        ["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", fetch_step(job_name)["run"]],
        cwd=WORKFLOWS.parent.parent,
        env=env,
        capture_output=True,
        text=True,
    )

    assert (done.returncode == 0) is passes
    log = (tmp_path / "fetch.log").read_text(encoding="utf-8")
    assert log.endswith(f" fetch --skip-manual --unavailable {tmp_path}/unavailable.json\n")


def test_the_pin_check_reads_the_list_of_the_fetch_and_a_last_step_reads_its_report() -> None:
    steps = REFRESH_JOBS["refresh"]["steps"]
    ids = [step.get("id") for step in steps]
    pins = steps[ids.index("pins")]["run"]
    assert f"--unavailable {UNAVAILABLE_PATH} " in pins
    step = steps[ids.index("unavailable")]
    assert ids.index("publish") < ids.index("upstream") < ids.index("unavailable")
    assert ids.index("unavailable") == len(steps) - 2
    assert steps[-1]["name"] == "Report the failure"
    assert steps[-1]["env"]["STEPS"].split()[-1] == "unavailable"
    assert step["run"].endswith(f"python -m core.fetch.unavailable {PIN_REPORT_PATH}")
    assert step["if"] == "${{ !cancelled() && steps.pins.outcome == 'success' }}"
    assert "secrets." not in yaml.safe_dump(step)


def test_the_issue_of_the_step_unavailable_holds_its_first_line_and_names_its_host(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    listing = tmp_path / "pins" / "unavailable.json"
    write_unavailable(
        listing,
        [
            UnavailableSource("ec.europa.eu", AMECO, "https://ec.europa.eu/ameco.zip", None),
            UnavailableSource("www.data.gouv.fr", NO_BUILDER, "https://x.test/cp", None),
        ],
    )
    _, report = run_pins(tmp_path / "pins", LOCK, unavailable=listing)
    caplog.clear()
    assert unavailable_main([str(report)]) == 1
    log = "\n".join(f"{r.levelname} {r.getMessage()}" for r in caplog.records)

    text, _ = run_script(tmp_path, log.encode(), "unavailable")

    advice = text.split("Run: https://example.test/run/1")[1]
    assert "Host: ec.europa.eu\n" in text
    assert (
        "Error: ERROR ec.europa.eu: source ameco-net-lending is unavailable; "
        "blocked datasets: finance\n"
    ) in text
    assert "no changed pin and no unavailable source blocks were published" in advice
    assert "The log of this step lists each unavailable source" in advice
    assert "run the workflow again when the host answers" in advice
    assert "Nothing was published" not in advice


def refusal_line(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    tmp_path: Path,
    answer: Any,
) -> str:
    """Return the error line that the real fetch logs when the host gives `answer`."""
    hosts_manifest(tmp_path, ["c-refused"])
    with running_server() as server:
        serve_records(server, "c-refused", answer)
        assert run_fetch(monkeypatch, server, tmp_path) == REFUSAL_EXIT_CODE
    return [f"ERROR {r.getMessage()}" for r in caplog.records if r.levelname == "ERROR"][-1]


@pytest.mark.parametrize(
    ("answer", "status_text"),
    [
        (body(b"denied", "text/plain", 401), "(HTTP 401)"),
        (body(b"denied", "text/plain", 403), "(HTTP 403)"),
        (body(b"<html>wall</html>", "text/html", 200), "web page instead of data"),
    ],
    ids=["401", "403", "web page"],
)
def test_the_advice_after_a_refusal_says_that_a_new_run_gets_the_same_refusal(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    answer: Any,
    status_text: str,
) -> None:
    line = refusal_line(monkeypatch, caplog, tmp_path, answer)
    assert status_text in line

    text = run_script(tmp_path, line.encode(), "fetch", exit_code=str(REFUSAL_EXIT_CODE))[0]

    advice = text.split("Run: https://example.test/run/1")[1]
    assert "a new run gets the same refusal" in advice


@pytest.mark.parametrize(
    ("status", "answer", "meaning"),
    [
        (429, "HTTP 429, Retry-After: 3600", "limits the rate of requests (HTTP 429)"),
        (503, "HTTP 503, Retry-After: 3600", "asks to wait (HTTP 503)"),
    ],
    ids=["429", "503"],
)
def test_the_issue_after_a_limit_gives_the_answer_of_the_host_and_says_to_run_again_later(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    status: int,
    answer: str,
    meaning: str,
) -> None:
    hosts_manifest(tmp_path, ["a-down"])
    listing = tmp_path / "unavailable.json"
    with running_server() as server:
        serve_records(server, "a-down", limited("3600", status))
        assert run_fetch(monkeypatch, server, tmp_path, "--unavailable", str(listing)) == 3
    (tmp_path / "pins").mkdir()
    _, report = run_pins(tmp_path / "pins", LOCK, unavailable=listing)
    caplog.clear()
    assert unavailable_main([str(report)]) == 1
    [line] = [f"{r.levelname} {r.getMessage()}" for r in caplog.records]

    text, _ = run_script(tmp_path, line.encode(), "unavailable")

    before, advice = text.split("Run: https://example.test/run/1")
    assert "Host: 127.0.0.1\n" in before
    assert f"; cause: {answer}; the host " in before
    assert f"The host of the error line {meaning}, so a later run can pass" in advice
    assert "Run the workflow again later, not at once" in advice
    assert "If later runs still get HTTP 429 from the same host" in advice
    assert "kind manual" in advice
    assert "A host did not answer" not in advice


def test_the_issue_of_a_fetch_that_stopped_after_an_unavailable_source_holds_the_stopping_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    hosts_manifest(tmp_path, ["a-down", "c-refused"])
    with running_server() as server:
        serve_records(server, "a-down", body(b"oops", "text/plain", 503))
        serve_records(server, "c-refused", body(b"denied", "text/plain", 403))
        assert run_fetch(monkeypatch, server, tmp_path) == REFUSAL_EXIT_CODE
    errors = [f"ERROR {r.getMessage()}" for r in caplog.records if r.levelname == "ERROR"]
    assert errors[0].startswith("ERROR 127.0.0.1: ")
    log = "\n".join(f"{r.levelname} {r.getMessage()}" for r in caplog.records)

    text, _ = run_script(tmp_path, log.encode(), "fetch", exit_code=str(REFUSAL_EXIT_CODE))

    assert f"Error: {errors[-1]}\n" in text
    assert "refused the request (HTTP 403)" in errors[-1]
    assert "Host: localhost:" in text


#: Seconds that the fetch of the sources of the other hosts takes in a real run, rounded up.
OTHER_SOURCES = 3 * 60


@pytest.mark.parametrize("job_name", FETCHING_JOBS)
def test_the_fetch_step_of_each_job_outlasts_two_hosts_that_do_not_answer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, job_name: str
) -> None:
    hosts_manifest(tmp_path, ["a-down", "b-down"])
    clock = FakeTime()
    monkeypatch.setattr("core.fetch.http.time", clock)
    silence_hosts(monkeypatch, clock, addresses=4)
    listing = tmp_path / "unavailable.json"
    argv = ["fetch", "--manifest-dir", str(tmp_path / "manifest"), "--raw-dir"]
    argv += [str(tmp_path / "raw"), "--lock", str(tmp_path / "lock.json")]

    assert cli_main([*argv, "--unavailable", str(listing)]) == 3

    rows = json.loads(listing.read_text(encoding="utf-8"))["unavailable"]
    assert [row["host"] for row in rows] == ["a-down.test", "b-down.test"]
    assert clock.now + OTHER_SOURCES <= 60 * fetch_step(job_name)["timeout-minutes"]


@pytest.mark.parametrize("job_name", FETCHING_JOBS)
def test_the_fetch_step_of_each_job_outlasts_a_silent_host_and_one_that_waits_then_goes_silent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, job_name: str
) -> None:
    sources = ["a-limited", "b-limited", "c-limited-then-silent", "d-silent"]
    hosts_manifest(tmp_path, sources)
    clock = FakeTime()
    monkeypatch.setattr("core.fetch.http.time", clock)

    def silent(handler: BaseHTTPRequestHandler) -> None:
        clock.sleep(60)
        reset(handler)

    listing = tmp_path / "unavailable.json"
    argv = ["fetch", "--manifest-dir", str(tmp_path / "manifest"), "--raw-dir"]
    argv += [str(tmp_path / "raw"), "--lock", str(tmp_path / "lock.json")]
    with running_server() as server:
        base_urls = {f"{source}.test": server.url for source in sources}
        base_urls["d-silent.test"] = server.url.replace("127.0.0.1", "localhost")
        monkeypatch.setattr("core.cli.Fetcher", functools.partial(Fetcher, base_urls=base_urls))
        ready = body(b"[]", "application/json")
        serve_records(server, "a-limited", [limited("300"), ready])
        serve_records(server, "b-limited", [limited("270"), ready])
        serve_records(server, "c-limited-then-silent", [limited("1"), silent])
        serve_records(server, "d-silent", silent)
        assert cli_main([*argv, "--unavailable", str(listing)]) == 3

    rows = json.loads(listing.read_text(encoding="utf-8"))["unavailable"]
    assert [row["source"] for row in rows] == ["c-limited-then-silent", "d-silent"]
    assert clock.now + OTHER_SOURCES <= 60 * fetch_step(job_name)["timeout-minutes"]


@pytest.mark.parametrize(
    ("build_result", "job"), [("failure", "build"), ("success", "deploy")], ids=["build", "deploy"]
)
def test_the_issue_of_a_failed_site_names_the_failed_job_and_joins_the_open_one(
    tmp_path: Path, build_result: str, job: str
) -> None:
    env = {
        **install_fake_gh(tmp_path),
        "BUILD_RESULT": build_result,
        "STARTED_BY": "CI",
        "RUN_URL": "https://example.test/run/1",
        "OPEN_ISSUE": "7",
    }
    script = WORKFLOWS.parent / "scripts" / "report-site-failure.sh"
    subprocess.run(["bash", str(script)], env=env, check=True, capture_output=True)
    posted = Path(env["POSTED"]).read_text(encoding="utf-8")
    calls = Path(env["CALLS"]).read_text(encoding="utf-8")
    assert posted.startswith(f"Job: {job}\nStarted by: CI\nRun: https://example.test/run/1\n")
    assert "Site build or deploy failed" in calls
    assert "issue comment 7" in calls
