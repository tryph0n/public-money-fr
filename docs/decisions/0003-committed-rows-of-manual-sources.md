# Record 3: The rows of a source downloaded by hand are committed

## Context

A source of kind `manual` is a file that a person downloads in a browser. The runner of the
refresh workflow has no copy of it, and raw files are never committed
([issue 19](https://github.com/tryph0n/public-money-fr/issues/19), rule "Manual sources").

## Decision

The rows that the project takes from such a file are committed in the repository, and `build`
reads the committed rows, on every machine. A parser reads the rows on the machine of a person who
has the file, or a person types them when the values exist only in the text of a document ([issue
287](https://github.com/tryph0n/public-money-fr/issues/287)). So a run *"neither fails on such a
source nor drops its published rows"* ([issue
19](https://github.com/tryph0n/public-money-fr/issues/19)).

The format and the checks are in the section "Committed rows of manual sources" of the
[Pipeline reference](../develop.md#committed-rows-of-manual-sources), and the steps in
[Extract the rows of a manual source](../extract_rows.md) and
[Type the rows of a pinned document](../typed_rows.md).

## Status

Accepted. Made by [issue 19](https://github.com/tryph0n/public-money-fr/issues/19), with the
committed rows of [issue 115](https://github.com/tryph0n/public-money-fr/issues/115) and the typed
rows of [issue 287](https://github.com/tryph0n/public-money-fr/issues/287).

## Consequences

- The raw file is not in the repository, so a reader cannot check the rows against the file
  without downloading it. A checksum of the file is committed with the rows, and the tests that
  read the file run only on a machine that has it.
- A change of the parser, or of the file, needs a person to read the rows again and commit them.
- The repository holds extracted data, which a person must keep in step with the source.
