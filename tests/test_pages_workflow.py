import json
import re
from typing import Any

import pytest

from tests.test_workflows import job_installs_dev, load, restores_package_cache

PAGES = load("pages.yml")
JOBS = PAGES["jobs"]
#: PyYAML reads the key `on` as the boolean True.
TRIGGERS = PAGES.get("on", PAGES.get(True))
HEAD = "b" * 40


class Context(dict):
    """A GitHub context: a missing key reads as an empty string, as in an expression."""

    def __getattr__(self, key: str) -> Any:
        return self.get(key, "")


def ctx(value: Any) -> Any:
    if isinstance(value, dict):
        return Context({k: ctx(v) for k, v in value.items()})
    return value


def holds(condition: str, context: dict[str, Any]) -> bool:
    """Evaluate the `if` of a job of the site workflow for a context of GitHub."""
    code = condition.replace("&&", " and ").replace("||", " or ")
    code = re.sub(r"\bfromJSON\b", "json.loads", code)
    names = {"json": json, "contains": lambda a, b: b in a, "github": ctx(context)}
    return bool(eval(code, names))  # noqa: S307


def run_of(workflow: str, event: str, branch: str = "main", conclusion: str = "success") -> dict:
    return {
        "event_name": "workflow_run",
        "ref": "refs/heads/main",
        "repository": "tryph0n/public-money-fr",
        "event": {
            "workflow_run": {
                "name": workflow,
                "event": event,
                "conclusion": conclusion,
                "head_branch": branch,
                "head_sha": HEAD,
                "head_repository": {"full_name": "tryph0n/public-money-fr"},
            }
        },
    }


def forked(context: dict[str, Any]) -> dict[str, Any]:
    run = context["event"]["workflow_run"]
    return {
        **context,
        "event": {
            "workflow_run": {**run, "head_repository": {"full_name": "fork/public-money-fr"}}
        },
    }


STARTS = [
    pytest.param(run_of("CI", "push"), True, id="ci-push-main-passed"),
    pytest.param(run_of("CI", "push", conclusion="failure"), False, id="ci-push-main-failed"),
    pytest.param(run_of("CI", "push", conclusion="cancelled"), False, id="ci-push-main-cancelled"),
    pytest.param(run_of("CI", "pull_request"), False, id="ci-pull-request-branch-main"),
    pytest.param(run_of("CI", "push", branch="topic"), False, id="ci-push-other-branch"),
    pytest.param(forked(run_of("CI", "push")), False, id="ci-run-of-a-fork"),
    pytest.param(run_of("data-refresh", "schedule"), True, id="refresh-schedule-passed"),
    pytest.param(
        run_of("data-refresh", "schedule", conclusion="failure"), True, id="refresh-failed"
    ),
    pytest.param(run_of("data-refresh", "workflow_dispatch"), True, id="refresh-manual-main"),
    pytest.param(
        run_of("data-refresh", "workflow_dispatch", branch="x"), False, id="refresh-manual-other"
    ),
    pytest.param(run_of("data-refresh", "pull_request"), False, id="refresh-pull-request"),
    pytest.param(forked(run_of("data-refresh", "schedule")), False, id="refresh-run-of-a-fork"),
    pytest.param(run_of("other", "push"), False, id="unknown-workflow"),
    pytest.param(
        {"event_name": "workflow_dispatch", "ref": "refs/heads/main"}, True, id="manual-on-main"
    ),
    pytest.param(
        {"event_name": "workflow_dispatch", "ref": "refs/heads/topic"}, False, id="manual-other"
    ),
]


@pytest.mark.parametrize("job_name", ["build", "deploy"])
@pytest.mark.parametrize(("context", "expected"), STARTS)
def test_a_job_runs_only_for_the_starts_that_the_ticket_allows(
    job_name: str, context: dict[str, Any], expected: bool
) -> None:
    assert holds(JOBS[job_name]["if"], context) is expected


def test_the_build_installs_runtime_dependencies_only_with_no_cache_and_reads_contents_only() -> (
    None
):
    build = JOBS["build"]
    assert build["permissions"] == {"contents": "read"}
    assert not job_installs_dev(build, build["steps"])
    assert not any(restores_package_cache(step) for step in build["steps"])
    syncs = [s["run"] for s in build["steps"] if "uv sync" in s.get("run", "")]
    assert syncs
    assert all("--locked" in run and "--no-dev" in run for run in syncs)


def test_the_build_checks_out_the_commit_that_ci_passed() -> None:
    checkout = next(s for s in JOBS["build"]["steps"] if s["uses"].startswith("actions/checkout@"))
    ref = checkout["with"]["ref"]
    assert "github.event.workflow_run.head_sha" in ref
    assert ref.index("workflow_run.name == 'CI'") < ref.index("workflow_run.head_sha")


def test_the_deploy_runs_no_code_and_has_the_pages_permissions_and_environment() -> None:
    deploy = JOBS["deploy"]
    assert all("run" not in s for s in deploy["steps"])
    assert not any(s["uses"].startswith("actions/checkout@") for s in deploy["steps"])
    assert deploy["permissions"] == {"pages": "write", "id-token": "write"}
    assert deploy["environment"]["name"] == "github-pages"


def test_the_deploy_waits_for_the_build_and_its_condition_has_no_status_function() -> None:
    deploy = JOBS["deploy"]
    assert deploy["needs"] == "build"
    assert not re.search(r"always\(\)|failure\(\)|cancelled\(\)", deploy["if"])


def test_each_job_has_a_time_limit() -> None:
    assert all("timeout-minutes" in job for job in JOBS.values())


def test_the_workflows_that_start_the_site_are_named_as_their_files() -> None:
    names = {load(f)["name"] for f in ("ci.yml", "data-refresh.yml")}
    assert set(TRIGGERS["workflow_run"]["workflows"]) == names
    compared = {
        name
        for job in JOBS.values()
        for name in re.findall(r"workflow_run\.name == '([^']+)'", job["if"])
    }
    assert compared == names
