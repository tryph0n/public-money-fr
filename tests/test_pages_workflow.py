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
TIP = "c" * 40


class Context(dict):
    """A GitHub context: a missing property reads as an empty object, as null in GitHub."""

    def __getattr__(self, key: str) -> Any:
        return self.get(key, Context())


def ctx(value: Any) -> Any:
    if isinstance(value, dict):
        return Context({k: ctx(v) for k, v in value.items()})
    return value


def evaluate(expression: str, context: dict[str, Any]) -> Any:
    """Evaluate an expression of the site workflow for a context of GitHub.

    A stand-in of the project, not GitHub: `==` and `contains` are case-sensitive here and not
    on GitHub, and a missing property is an empty object, which equals no string, as null does.
    It reads only `&&`, `||`, `==`, `contains`, `fromJSON`, `always()` and `${{ }}`.
    As GitHub does, an expression with no status function also needs `success()`: each job in
    `needs` succeeded.
    """
    code = re.sub(r"^\s*\$\{\{(.*)\}\}\s*$", r"\1", expression)
    code = code.replace("&&", " and ").replace("||", " or ")
    code = re.sub(r"\bfromJSON\b", "json.loads", code)
    needs_context = ctx(context.get("needs", {}))

    def success() -> bool:
        return all(need.result == "success" for need in needs_context.values())

    if not re.search(r"\b(always|success|failure|cancelled)\(\)", code):
        code = f"success() and ({code})"
    names = {
        "json": json,
        "contains": lambda a, b: b in a,
        "github": ctx(context),
        "needs": needs_context,
        "success": success,
        "always": lambda: True,
    }
    return eval(code, names)  # noqa: S307


def holds(condition: str, context: dict[str, Any]) -> bool:
    return bool(evaluate(condition, context))


def run_of(
    workflow: str,
    event: str,
    branch: str = "main",
    conclusion: str = "success",
    head_sha: str = TIP,
) -> dict:
    return {
        "event_name": "workflow_run",
        "ref": "refs/heads/main",
        "sha": TIP,
        "repository": "tryph0n/public-money-fr",
        "event": {
            "workflow_run": {
                "name": workflow,
                "event": event,
                "conclusion": conclusion,
                "head_branch": branch,
                "head_sha": head_sha,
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
    pytest.param(run_of("CI", "push", head_sha=HEAD), False, id="ci-commit-not-the-tip-of-main"),
    pytest.param(
        run_of("CI", "workflow_dispatch", conclusion="failure"), False, id="ci-manual-failed"
    ),
    pytest.param(run_of("CI", "pull_request"), False, id="ci-pull-request-branch-main"),
    pytest.param(run_of("CI", "push", branch="topic"), False, id="ci-push-other-branch"),
    pytest.param(forked(run_of("CI", "push")), False, id="ci-run-of-a-fork"),
    pytest.param(
        run_of("data-refresh", "schedule", conclusion="failure"), True, id="refresh-failed"
    ),
    pytest.param(run_of("data-refresh", "workflow_dispatch"), True, id="refresh-manual-main"),
    pytest.param(
        run_of("data-refresh", "workflow_dispatch", branch="x"), False, id="refresh-manual-other"
    ),
    pytest.param(run_of("data-refresh", "pull_request"), False, id="refresh-pull-request"),
    pytest.param(forked(run_of("data-refresh", "schedule")), False, id="refresh-run-of-a-fork"),
    pytest.param(run_of("data-refresh", "push"), False, id="refresh-push"),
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


@pytest.mark.parametrize(
    ("context", "expected"),
    [
        pytest.param(run_of("CI", "push", head_sha=HEAD), HEAD, id="after-ci"),
        pytest.param(run_of("data-refresh", "schedule", head_sha=HEAD), TIP, id="after-refresh"),
        pytest.param({"event_name": "workflow_dispatch", "sha": TIP}, TIP, id="by-hand"),
    ],
)
def test_the_build_checks_out_the_commit_that_ci_passed_else_the_tip_of_main(
    context: dict[str, Any], expected: str
) -> None:
    checkout = next(s for s in JOBS["build"]["steps"] if s["uses"].startswith("actions/checkout@"))
    assert evaluate(checkout["with"]["ref"], context) == expected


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


def needs(build: str, deploy: str) -> dict[str, Any]:
    return {"needs": {"build": {"result": build}, "deploy": {"result": deploy}}}


@pytest.mark.parametrize(("context", "allowed"), STARTS)
def test_the_report_runs_for_a_failed_build_only_for_the_starts_that_the_ticket_allows(
    context: dict[str, Any], allowed: bool
) -> None:
    assert holds(JOBS["report"]["if"], {**context, **needs("failure", "skipped")}) is allowed


@pytest.mark.parametrize(
    ("build", "deploy", "reported"),
    [
        pytest.param("failure", "skipped", True, id="build-failed"),
        pytest.param("success", "failure", True, id="deploy-failed"),
        pytest.param("success", "success", False, id="both-passed"),
        pytest.param("cancelled", "skipped", False, id="build-cancelled"),
        pytest.param("success", "cancelled", False, id="deploy-cancelled"),
        pytest.param("skipped", "skipped", False, id="start-not-allowed"),
    ],
)
def test_the_report_runs_after_a_failed_build_or_deploy_not_after_a_cancelled_or_skipped_one(
    build: str, deploy: str, reported: bool
) -> None:
    context = {**run_of("data-refresh", "schedule"), **needs(build, deploy)}
    assert holds(JOBS["report"]["if"], context) is reported


def test_only_the_report_can_write_issues_and_it_checks_out_the_default_branch() -> None:
    writers = [name for name, job in JOBS.items() if "issues" in job.get("permissions", {})]
    assert writers == ["report"]
    assert JOBS["report"]["permissions"] == {"contents": "read", "issues": "write"}
    assert PAGES["permissions"] == {}
    checkout = next(
        s for s in JOBS["report"]["steps"] if s.get("uses", "").startswith("actions/checkout@")
    )
    assert checkout["with"]["ref"] == "${{ github.event.repository.default_branch }}"
    assert checkout["with"]["persist-credentials"] is False


def test_the_report_puts_no_value_of_the_event_in_a_shell_line() -> None:
    runs = [s["run"] for s in JOBS["report"]["steps"] if "run" in s]
    assert runs
    assert not any("${{" in run for run in runs)
