# Record 4: The refresh workflow writes nothing to the repository

## Context

The monthly refresh fetches the sources and publishes the datasets. When a pinned file changed,
the manifest and the lockfile must change too, and the workflow could write that change itself.

## Decision

The workflow does not write to the repository: no commit, no push and no pull request. Its
permission on the contents is read only. Reason, in the words of
[issue 19](https://github.com/tryph0n/public-money-fr/issues/19) (rule "No write to the
repository"): *"because a change of the manifest or of the lockfile needs a person who has read
the date"*. The workflow tells a person with an issue, and the person makes the pull request.

The workflow is in `.github/workflows/data-refresh.yml`, and its rules in the section "Monthly
refresh" of the [Pipeline reference](../develop.md#monthly-refresh).

## Status

Accepted. Made by [issue 19](https://github.com/tryph0n/public-money-fr/issues/19).

## Consequences

- A change of a source waits for a person. A scheduled run cannot repair itself, and nothing is
  published for the blocked datasets until the pull request is merged
  ([record 1](0001-pin-change-blocks-publish.md)).
- The state of the repository does not depend on the result of a run, so a failed run leaves no
  half-written change.
- The run needs a way to reach a person, which is its issues and its failed job, because nobody
  watches a scheduled run.
