# Diagrams

This page shows every diagram of the project, so that a change of the pipeline is checked against
all of them at once. Each diagram stays in the text that it explains, and this page includes it from
there: there is one copy to edit.

For each diagram, "Describes" lists the files that can make it false. A change that touches one of
them looks at the diagram again, and corrects it in the same pull request or in a ticket.

## The path of the data

- Written in: `README.md`, section "How it works".
- Also on: [Pipeline design](pipeline_design.md#the-path-of-a-file).
- Describes: `core/fetch/`, `core/sources/`, `core/tables/`, `core/publish/`, `web/build.py`,
  `sources.lock.json`, `pyproject.toml`.

```{include} ../README.md
:start-after: <!-- docs/pipeline_design.md and docs/diagrams.md include from here -->
:end-before: <!-- docs/pipeline_design.md and docs/diagrams.md include up to here -->
```

## The monthly refresh

- Written in: `docs/develop.md`, section [Monthly refresh](develop.md#monthly-refresh).
- Describes: `.github/workflows/data-refresh.yml`, `.github/scripts/`, `core/fetch/pins.py`,
  `core/fetch/upstream.py`, `core/fetch/unavailable.py`, `core/tables/blocked.py`.

```{include} develop.md
:start-after: <!-- docs/diagrams.md includes from here -->
:end-before: <!-- docs/diagrams.md includes up to here -->
```

## Add a diagram

1. Write it as a fenced block `mermaid` in the text that it explains, between two comments that name
   this page, as the diagrams above do.
2. Add a section to this page: where it is written, what it describes, and the include. The test
   `tests/test_diagrams_page.py` fails for a diagram that this page does not include, and for a
   file under "Describes" that does not exist.
