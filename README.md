# public-money-fr

A reproducible pipeline for open data on French public finances.

[![CI](https://github.com/tryph0n/public-money-fr/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/tryph0n/public-money-fr/actions/workflows/ci.yml?query=branch%3Amain)
[![Documentation](https://app.readthedocs.org/projects/public-money-fr/badge/?version=latest)](https://public-money-fr.readthedocs.io/en/latest/)

<!-- docs/index.md includes from here -->
Pre-release: no release yet (version 1.0 is planned in
[milestone M5 Release](https://github.com/tryph0n/public-money-fr/milestones)). The tables, their
columns and the application can change from one commit to the next. The data is not yet ready for
reuse in a publication.
<!-- docs/index.md includes up to here -->

## Status

Built on `main`:

- Commands (`core/cli.py`): `fetch`, `extract`, `build`, `validate` and `publish`, `nomenclature-page`, which
  writes the page Programme and mission changes, and `coverage`, which writes the committed row
  counts of the State budget tables by year (`docs/coverage/`, shown on the page
  [Coverage and quality](https://public-money-fr.readthedocs.io/en/latest/_generated/coverage.html))
  or checks them; their help and their exit codes are on the page
  [Commands](https://public-money-fr.readthedocs.io/en/latest/_generated/cli.html).
- Sources: one file for each source in `core/sources/`, listed in the
  [data catalogue](https://public-money-fr.readthedocs.io/en/latest/catalogue.html).
- Tables: `uv run python -m core build` writes the tables `state_revenue_lines`, `state_budget_lines`,
  `state_employment` (voted staff of 2011 to 2023, bill staff of 2011 to 2014, 2016, 2017 and 2019 to 2023, amendments of 2011 to 2014, 2016, 2017 and 2023, executed staff of 2017 to 2025) and `nomenclature` (dataset `core`) in `data/build/core/`, and the lists of the nomenclature build
  in `data/build/nomenclature/`, which `nomenclature-page` reads. Each pull request that adds or removes a table updates this line.
- Monthly refresh: the workflow `data-refresh.yml` runs `fetch`, `build`, `validate`, `publish` and a coverage check on
  GitHub Actions only while it is enabled. Its
  [Actions page](https://github.com/tryph0n/public-money-fr/actions/workflows/data-refresh.yml)
  shows whether it is enabled; see [How it works](#how-it-works).
- Application: <https://public-money-fr.onrender.com>. Its pages are in French and show no data
  yet. It is a free Render instance: it sleeps after 15 minutes without a visit and takes about a
  minute to wake. `render.yaml` sets when it deploys: a commit of `main` deploys only after the CI
  checks of that commit pass.
- Docs: a getting-started page with the quick start; how-to guides (add a source, act on a "Data
  refresh failed" or "Pinned source changed upstream" issue, turn the monthly schedule on again,
  extract the rows of a manual source, write a project table, report a data error); explanation
  pages (the methods of fetch, parse and check, the State budget model, the import boundary); and
  reference pages (the data catalogue, the data dictionary of the tables, the coverage and quality
  of the tables with the traps of each source, the command help, the programme and mission changes
  of the State budget, the pipeline reference, the revenue sources and the staff sources with the
  years and stages of the revenue and staff tables and why the others are missing, and the API
  reference of `core`).

Not built yet:

- The other shared tables of `core/tables/schemas.py`: no builder writes them yet.
- The tables of the three projects (see [The three questions](#the-three-questions)): the packages
  in `projects/` hold no code yet, and no builder writes to the datasets `finance`, `security` and
  `election`.
- Next steps: the [milestones](https://github.com/tryph0n/public-money-fr/milestones).

## Links

- Documentation: <https://public-money-fr.readthedocs.io/en/latest/>. Read the Docs builds it from `main`.
- Data catalogue, with the producer, licence and date of last update of each source: <https://public-money-fr.readthedocs.io/en/latest/catalogue.html>.
- Data dictionary, with the columns of each table: <https://public-money-fr.readthedocs.io/en/latest/_generated/data_dictionary.html>.
- Dataset: the page of [`sam-bot/public-money-core`](https://huggingface.co/datasets/sam-bot/public-money-core)
  on Hugging Face shows its card, a viewer of its tables, and how to read the tables with DuckDB and
  pandas. `sam-bot` is the Hugging Face account
  of the author.
- Application: <https://public-money-fr.onrender.com>. Its pages show no data yet.

## What the pipeline guarantees

Each line names the file that does it and the docs page that gives its rules.

- Each fetched file is pinned: `fetch` writes its size and SHA-256 in `sources.lock.json`. The pin
  check logs a changed pin as a warning, blocks the datasets that read its source, and exits 1
  when a file has no committed entry. Code:
  [`core/fetch/pins.py`](core/fetch/pins.py); rules:
  [Methods, Fetch](https://public-money-fr.readthedocs.io/en/latest/methods.html#fetch).
- Each source has a licence (name, URL, date read) and, when no licence is declared, also a basis
  of reuse and the decision that allows it. Code:
  [`core/sources/manifest.py`](core/sources/manifest.py); rules: API page of
  [`core.sources.manifest`](https://public-money-fr.readthedocs.io/en/latest/api/generated/core.sources.manifest.html).
- An amount is read as an exact decimal, an empty cell is not a zero, and a number written with an
  exponent fails. Code: [`core/parse/numbers.py`](core/parse/numbers.py) and
  [`core/parse/records.py`](core/parse/records.py); rules:
  [Methods, Parse](https://public-money-fr.readthedocs.io/en/latest/methods.html#parse).
- A table is written only after its schema and its key are checked, and the file stores its
  source ids, change notes, build date and commit. Code:
  [`core/tables/writer.py`](core/tables/writer.py); rules:
  [Pipeline reference, Write a shared table](https://public-money-fr.readthedocs.io/en/latest/develop.html#write-a-shared-table).
- A publish never deletes a file, a second publish of the same content makes no commit, and a dry
  run makes no network call. Code: [`core/publish/publisher.py`](core/publish/publisher.py);
  rules: [Pipeline reference, Publishing](https://public-money-fr.readthedocs.io/en/latest/develop.html#publishing).
- The docs build writes one catalogue page for each source of the manifest. Code:
  [`core/publish/catalogue.py`](core/publish/catalogue.py); rules:
  [Data catalogue](https://public-money-fr.readthedocs.io/en/latest/catalogue.html).
- The docs build also writes the data dictionary, one section for each table of `SCHEMAS`. Code:
  [`core/tables/dictionary.py`](core/tables/dictionary.py); page:
  [Data dictionary](https://public-money-fr.readthedocs.io/en/latest/_generated/data_dictionary.html).
- The docs build writes the page Coverage and quality, and stops on a note that the committed row
  counts contradict. Code: [`core/tables/coverage_page.py`](core/tables/coverage_page.py); rules:
  [Pipeline reference, Notes on the coverage page](https://public-money-fr.readthedocs.io/en/latest/develop.html#notes-on-the-coverage-page).

## How it works

```mermaid
flowchart LR
    manifest["Source manifest<br>core/sources/*.yaml"] --> fetch["fetch"]
    fetch --> pins["Pin check<br>sources.lock.json"]
    pins --> build["build"]
    build --> validate["validate"]
    validate --> publish["publish"]
    publish --> hf["Hugging Face datasets"]
```

1. The source manifest (`core/sources/*.yaml`) gives the producer, the access, the licence and
   the date of last update of each source. The docs build makes the data catalogue from it.
2. `fetch` downloads the sources into `data/raw/` and pins each file in `sources.lock.json`.
3. `build` runs the table builders of the entry point group `public_money_fr.builders`
   (`pyproject.toml`) and writes Parquet tables in `data/build/<dataset>/`. For a source
   downloaded by hand, a builder reads the rows that `extract` writes and that are committed.
4. `validate` checks the tables against their schemas, the builders and the manifest.
5. `publish` uploads the tables of each dataset to Hugging Face, with a card made from the manifest.

The workflow `.github/workflows/data-refresh.yml` runs `fetch --skip-manual`, a check of the pinned
files and the tests, saves the downloaded files in the Actions cache, then restores them for a
second `fetch` that downloads only a file that is missing or differs, `build`, `validate`, `publish`
and a check of the coverage summaries. It skips only the datasets that read a changed pin or a
source whose host did not answer: it reports a changed pin in its own issue, and a host that did
not answer makes the run fail after the publish (before it, with nothing published, when the fetch
passes its time limit). It is set to run on the first day of each month and by hand.
Details: section
[Monthly refresh](https://public-money-fr.readthedocs.io/en/latest/develop.html#monthly-refresh)
of the docs.

Stack, from `pyproject.toml`: Python, pandas, pandera, PyArrow, python-calamine, PyYAML,
huggingface-hub and Streamlit; pytest, Ruff and mypy for the checks; Sphinx, MyST-Parser and Furo
for the docs.

## Publishing

`uv run python -m core publish [DATASET ...] [--dry-run]` uploads the built tables of each named
dataset (all four if none is named) to Hugging Face, with a card generated from the manifest. The
rules: section [Publishing](https://public-money-fr.readthedocs.io/en/latest/develop.html#publishing) of the docs. What to do when a publish
stops: [After a "Data refresh failed" issue](https://public-money-fr.readthedocs.io/en/latest/refresh_failed.html#step-publish).

## Quick start
<!-- docs/getting_started.md includes from here -->

Prerequisites: git, [uv](https://docs.astral.sh/uv/) and Python 3.13 (`.python-version`, `requires-python`).

On a clean clone, each command below exits 0. The last one makes no network call.

```sh
git clone https://github.com/tryph0n/public-money-fr.git
cd public-money-fr
uv sync
uv run python -m core fetch --skip-manual
uv run python -m core build
uv run python -m core validate
uv run python -m core publish --dry-run
```

Plain `fetch` exits 1 until each source of kind `manual` (a source whose file a person downloads by
hand: its access kind in the manifest is `manual`) has its file in `data/manual/`, under the name that the manifest gives (the `filename` parameter
of the download URL, else the last part of its path); rename or link a file that the browser saved
under another name.

Run the application locally: `uv run streamlit run app/Home.py`, then open
<http://localhost:8501>. This command does not exit: it serves the application until it is stopped.
<!-- docs/getting_started.md includes up to here -->

## The three questions

Three projects share one package, `core`. Each project answers one question.

1. **Security** (Project 1, `projects/security_means`): How do the means that the State gives to
   security compare with the commitments that it published? Which published data can show a
   change in crime or in the feeling of insecurity, and what are their limits?
2. **Public finance** (Project 2, `projects/public_finance`): How do what successive governments
   announce, what Parliament votes and what the State spends and collects compare? And how do
   they compare with the State's finances at that time?
3. **Election 2027** (Project 3, `projects/election_2027`): How do the figures that the
   candidates put forward compare with the published accounts of France?

## How the project is developed

AI coding agents write the code, the tests, the docs and the text of the issues, in a workflow that the author designed. The author builds each issue with an orchestrator agent, reads it, and takes the design decisions. For each issue, a builder agent writes the commit, a separate verifier agent checks it against the issue, and a corrector agent fixes what the verifier finds. Each pull request lists its claims with the test or run that proves each one ([pull request template](.github/pull_request_template.md)). Hooks and CI run the mechanical checks. The author reviews each pull request before it is merged.

## Roadmap

The [milestones](https://github.com/tryph0n/public-money-fr/milestones) give the planned work and its issues.

## Contributing and help

- A question or a bug: open an [issue](https://github.com/tryph0n/public-money-fr/issues).
- An error in the data: open an issue with the form
  [Data error](https://github.com/tryph0n/public-money-fr/issues/new?template=data-error.yml).
- A vulnerability: follow [SECURITY.md](SECURITY.md). Do not open a public issue.
- A change: read [CONTRIBUTING.md](CONTRIBUTING.md). Each pull request answers the checklist of
  the [pull request template](.github/pull_request_template.md).
- A citation: [CITATION.cff](CITATION.cff) gives the metadata.

## Licence

The code is under Apache-2.0: see [LICENSE](LICENSE). The dataset cards that `publish` writes
give the licence `etalab-2.0`, the Licence Ouverte 2.0 (`core/publish/card.py`). The data
catalogue gives the licence of each source.
