# Record 1: A changed pinned file blocks only the datasets that depend on it

## Context

A source gives a date of last update, and its licence asks for that date on the published data.
A program can read a date on a portal, but it cannot know that the date is right: *"The licences
ask for this date, and a portal date can be wrong"* ([issue
19](https://github.com/tryph0n/public-money-fr/issues/19), rule "What a run publishes"). So a
person must read the date.

The first form of the rule stopped the whole publish for one changed file. That stopped the
publish three times with no change of a published table, so the rule was made narrower
([issue 246](https://github.com/tryph0n/public-money-fr/issues/246)).

## Decision

A pinned file that changed upstream blocks only the datasets that depend on it: those that read
it, and those that read a table of a blocked dataset
([issue 316](https://github.com/tryph0n/public-money-fr/issues/316)). A person reads the new date
of last update and updates the manifest and the lockfile in a pull request, and only then are
these datasets published again. The other datasets are published, and the run tells a person with
its own issue and its own failed job.

The check is made on the data that the project reads, not on the whole file, where a file holds
more than the project reads: a selection of series, or a file that gets a new period at each
update ([issue 246](https://github.com/tryph0n/public-money-fr/issues/246) and
[issue 366](https://github.com/tryph0n/public-money-fr/issues/366)).

The rules are in the sections "Monthly refresh" and "Changed pins and the series checksum" of the
Pipeline reference ([Monthly refresh](../develop.md#monthly-refresh), [Changed pins and the series
checksum](../develop.md#changed-pins-and-the-series-checksum)), and the steps to follow after a
change in [After a "Data refresh failed" issue or a "Pinned source changed upstream"
issue](../refresh_failed.md). They are not repeated here.

## Status

Accepted. Made by [issue 19](https://github.com/tryph0n/public-money-fr/issues/19), narrowed by
[issue 246](https://github.com/tryph0n/public-money-fr/issues/246) and
[issue 366](https://github.com/tryph0n/public-money-fr/issues/366), and extended to the readers of
a blocked dataset by [issue 316](https://github.com/tryph0n/public-money-fr/issues/316).

## Consequences

- New data does not reach the users until a person has read the date. After a change, the blocked
  datasets are not published until a pull request updates the manifest and the lockfile. Their last
  published version stays online.
- Each change of a pinned file costs the time of a person, also when the file is a correction that
  the project does not read, unless the check can tell that no read value changed.
- A file that holds more than the project reads needs code that knows what the project reads (the
  series checksum, the forms of the periods), and this code must be kept right.
- The check has to be right in both ways: a miss would publish data whose date nobody read, and a
  false alarm would block a dataset for nothing.
