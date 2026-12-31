# Pipeline design

This page says why the pipeline is built as it is. The rules are in the other pages, and this page
links them and does not copy them: a second copy of a rule becomes false when the first one
changes. For the steps to follow, read [Getting started](getting_started.md); for the rules, the
[Pipeline reference](develop.md).

## The path of a file

A file goes from its source to the site in six steps, the same as in the README of the repository.
In the diagram, a dark rectangle is a command, a slanted box is a set of files that a command reads
or writes, a cylinder is a published dataset, and a rounded box is where the path starts or ends.

```{include} ../README.md
:start-after: <!-- docs/pipeline_design.md and docs/diagrams.md include from here -->
:end-before: <!-- docs/pipeline_design.md and docs/diagrams.md include up to here -->
```

1. Manifest. The source manifest (`core/sources/*.yaml`) names each source, those that a script
   downloads and those that a person downloads by hand.
2. Fetch. `fetch` downloads the file of a source and pins it: it writes the size and the SHA-256 of
   the file in the lockfile, `sources.lock.json`, so that a later run sees that the file changed. A
   source downloaded by hand is never downloaded by `fetch`: `extract` writes its rows, from the
   file or from the values that a person typed.
   - A changed pinned file blocks only the datasets that depend on it:
     [record 1](decisions/0001-pin-change-blocks-publish.md).
   - The rows of a source downloaded by hand are committed:
     [record 3](decisions/0003-committed-rows-of-manual-sources.md).
3. Build. A parser reads the file of a source into rows, and a table builder makes a table from the
   rows, or from other tables, and writes it as a Parquet file. The tables of the dataset `finance`
   are made from those of `core`, and a few of them also read source files.
   - The amounts of the State budget and accounts are stored as exact decimals:
     [record 2](decisions/0002-exact-decimal-amounts.md).
4. Validate. `validate` checks each table against its schema, and the sources of its rows.
5. Publish. `publish` uploads the tables of each dataset to Hugging Face.
   - The monthly workflow that runs `fetch`, `build`, `validate` and `publish` writes nothing to the
     repository: [record 4](decisions/0004-refresh-writes-nothing-to-the-repository.md). The section
     [Monthly refresh](develop.md#monthly-refresh) has a diagram of its run.
6. Site. The public site reads the published tables of `finance`. It is a set of static pages:
   [record 5](decisions/0005-static-site-on-github-pages.md).

## The records

A record gives one choice that a reader can ask about. It has four sections: Context (the forces),
Decision (what was chosen and why), Status and Consequences (what the choice gives and what it costs).
The form is the one of Michael Nygard,
[Documenting Architecture Decisions](https://www.cognitect.com/blog/2011/11/15/documenting-architecture-decisions).

A record stays at the level of the decision. It links the issues that shaped the choice and the page
that gives the rules, and it does not repeat them.

A decision that is reversed keeps its record, with the status `Superseded` and a link to the record
that replaces it, so that a reader finds why the first choice was made and why it was left.

```{toctree}
:maxdepth: 1

decisions/0001-pin-change-blocks-publish
decisions/0002-exact-decimal-amounts
decisions/0003-committed-rows-of-manual-sources
decisions/0004-refresh-writes-nothing-to-the-repository
decisions/0005-static-site-on-github-pages
```
