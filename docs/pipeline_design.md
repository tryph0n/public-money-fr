# Pipeline design

This page says why the pipeline is built as it is. The rules are in the other pages, and this page
links them and does not copy them: a second copy of a rule becomes false when the first one
changes. For the steps to follow, read [Getting started](getting_started.md); for the rules, the
[Pipeline reference](develop.md).

## The path of a file

A file goes from its source to a published table in five steps.

1. Fetch. The source manifest (`core/sources/*.yaml`) names each source, and `fetch` downloads its
   file and pins it: it writes the size and the SHA-256 of the file in the lockfile,
   `sources.lock.json`, so that a later run sees that the file changed. A source downloaded by hand
   is never downloaded by `fetch`.
   - A changed pinned file blocks only the datasets that depend on it:
     [record 1](decisions/0001-pin-change-blocks-publish.md).
   - The rows of a source downloaded by hand are committed:
     [record 3](decisions/0003-committed-rows-of-manual-sources.md).
2. Parse. A parser reads the file of a source into rows.
3. Build. A table builder makes a table from the rows, and writes it as a Parquet file.
   - The amounts of the State budget and accounts are stored as exact decimals:
     [record 2](decisions/0002-exact-decimal-amounts.md).
4. Validate. `validate` checks each table against its schema, and the sources of its rows.
5. Publish. `publish` uploads the tables of each dataset to Hugging Face.
   - The monthly workflow that runs these steps writes nothing to the repository:
     [record 4](decisions/0004-refresh-writes-nothing-to-the-repository.md).

The tables are then read by the public site, which is a set of static pages:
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
