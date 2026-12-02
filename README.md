# public-money-fr

Open data projects on French public money. Three projects share one package, `core`. Each project answers one question.

[![CI](https://github.com/tryph0n/public-money-fr/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/tryph0n/public-money-fr/actions/workflows/ci.yml?query=branch%3Amain)
[![Documentation](https://app.readthedocs.org/projects/public-money-fr/badge/?version=latest)](https://public-money-fr.readthedocs.io/en/latest/)

## Links

- Application: <https://public-money-fr.onrender.com>. It is a free Render instance: it
  sleeps after 15 minutes without a visit and takes about a minute to wake. `render.yaml` sets
  when it deploys: a commit of `main` deploys only after the CI checks of that commit pass.
- Documentation: <https://public-money-fr.readthedocs.io/en/latest/>. Read the Docs builds it from `main`.
- Data catalogue, with the producer, licence and date of last update of each source: <https://public-money-fr.readthedocs.io/en/latest/catalogue.html>.
- Datasets: four public datasets on Hugging Face, in the `sam-bot` namespace. The file list of
  each one shows what it holds now.

| Dataset | Files |
| --- | --- |
| `sam-bot/public-money-core` | [file list](https://huggingface.co/datasets/sam-bot/public-money-core/tree/main) |
| `sam-bot/public-money-finance` | [file list](https://huggingface.co/datasets/sam-bot/public-money-finance/tree/main) |
| `sam-bot/public-money-security` | [file list](https://huggingface.co/datasets/sam-bot/public-money-security/tree/main) |
| `sam-bot/public-money-election` | [file list](https://huggingface.co/datasets/sam-bot/public-money-election/tree/main) |

## The three questions

1. **Security** (Project 1, `projects/security_means`): How do the means that the State gives to
   security compare with the commitments that it published? Which published data can show a
   change in crime or in the feeling of insecurity, and what are their limits?
2. **Public finance** (Project 2, `projects/public_finance`): How do what successive governments
   announce, what Parliament votes and what the State spends and collects compare? And how do
   they compare with the State's finances at that time?
3. **Election 2027** (Project 3, `projects/election_2027`): How do the figures that the
   candidates put forward compare with the published accounts of France?

## Status

- Commands (`core/cli.py`): `fetch`, `extract`, `build`, `validate` and `publish`; their help is
  on the page [Commands](https://public-money-fr.readthedocs.io/en/latest/_generated/cli.html).
- Sources: one file for each source in `core/sources/`, listed in the
  [data catalogue](https://public-money-fr.readthedocs.io/en/latest/catalogue.html).
- Tables: `uv run python -m core build` writes the table `state_revenue_lines` (dataset `core`)
  in `data/build/core/`. Each pull request that adds or removes a table updates this line.
- Monthly refresh: the workflow `data-refresh.yml` runs `fetch`, `build`, `validate` and
  `publish` on GitHub Actions only while it is enabled. Its
  [Actions page](https://github.com/tryph0n/public-money-fr/actions/workflows/data-refresh.yml)
  shows whether it is enabled; see [How it works](#how-it-works).
- Application: a walking skeleton. Its pages are in French and show no data yet.
- Docs: the data catalogue, the command help, the developer reference, the methods of fetch,
  parse and check, the State budget model, the revenue sources (the years and stages of the
  revenue table, and why the others are missing) and the API reference of `core`. The pages of the
  projects are empty for now.
- Next steps: the [milestones](https://github.com/tryph0n/public-money-fr/milestones).

## How it works

1. The source manifest (`core/sources/*.yaml`) gives the producer, the access, the licence and
   the date of last update of each source. The docs build makes the data catalogue from it.
2. `fetch` downloads the sources into `data/raw/` and pins each file in `sources.lock.json`.
3. `build` runs the table builders of the entry point group `public_money_fr.builders`
   (`pyproject.toml`) and writes Parquet tables in `data/build/<dataset>/`. For a source
   downloaded by hand, a builder reads the rows that `extract` writes and that are committed.
4. `validate` checks the tables against their schemas, the builders and the manifest.
5. `publish` uploads the tables of each dataset to Hugging Face, with a card made from the manifest.

The workflow `.github/workflows/data-refresh.yml` runs `fetch --skip-manual`, a check of the
pinned files, `build`, `validate` and `publish`; it is set to run on the first day of each month
and by hand. When a pinned file changed upstream, the run publishes nothing, fails with the name
of the file and opens the issue "Data refresh failed" (or comments on it while it is open). A
person then reads the date of last update again and updates the manifest and `sources.lock.json`
in a pull request; the next run publishes. The runner has no copy of a file downloaded by hand,
so the rows of such a source come from the file that `extract` wrote and that is committed. The
[Actions page](https://github.com/tryph0n/public-money-fr/actions/workflows/data-refresh.yml) of
the workflow shows whether it is enabled and the result of each run. Details: section
[Monthly refresh](https://public-money-fr.readthedocs.io/en/latest/develop.html#monthly-refresh)
of the docs.

## Develop

Prerequisites: git, [uv](https://docs.astral.sh/uv/) and Python 3.12 (`.python-version`, `requires-python`).

### Quick start

On a clean clone, each command below exits 0. The last one makes no network call.

```sh
git clone https://github.com/tryph0n/public-money-fr.git
cd public-money-fr
uv sync
uv run pytest
uv run python -m core fetch --skip-manual
uv run python -m core build
uv run python -m core validate
uv run python -m core publish --dry-run
```

Plain `fetch` exits 1 until each source of kind `manual` has its file in `data/manual/`.

### Commands

Continuous integration (`.github/workflows/ci.yml`) runs ruff (lint and format check), mypy,
pytest and the docs build on each pull request and on each push to `main`. Run the same checks;
on a clean clone, each one exits 0:

```sh
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest
uv run --locked --group docs sphinx-build -W --keep-going -b html docs docs/_build/html
```

`uv run pre-commit install` installs a git hook that runs `ruff check --fix` and `ruff format`
on the Python files of each commit (`.pre-commit-config.yaml`).

Run the application locally: `uv run streamlit run app/Home.py`, then open
<http://localhost:8501>.

Add a source: write one YAML file in `core/sources/`, with `last_update: null` until its files
are fetched. The API page of
[`core.sources.manifest`](https://public-money-fr.readthedocs.io/en/latest/api/generated/core.sources.manifest.html)
gives the rules of its fields. Then run `uv run python -m core fetch <source id>`. Read the date
of last update that the producer states, and fill `last_update`: `date`, `url`, `where`,
`read_on`, and in `files` the SHA-256 of each fetched file, under the same key as in
`sources.lock.json`. Commit the YAML file with the new entries of `sources.lock.json`: the
monthly refresh fails on a fetched file that has no entry in the committed lockfile, and a
publish of a table that reads the source stops when a pinned file does not match
`last_update.files`. The data catalogue is generated
from the source manifest at each build (`core/publish/catalogue.py`, called from
`docs/conf.py`): one page per `core/sources/*.yaml` file, in `docs/_generated/` (git-ignored).
An entry that breaks a manifest rule, such as a missing licence, fails the build.

The reference for a developer is the page [Develop](https://public-money-fr.readthedocs.io/en/latest/develop.html) of the docs.
The help of each command is on the page [Commands](https://public-money-fr.readthedocs.io/en/latest/_generated/cli.html).
The exit codes are on the API page of [`core.cli`](https://public-money-fr.readthedocs.io/en/latest/api/generated/core.cli.html).

## Publishing

`uv run python -m core publish [DATASET ...] [--dry-run]` uploads the built tables of each named
dataset (all four if none is named) to Hugging Face, with a card generated from the manifest. A
publish never deletes a file. It stops before any upload when a check fails, for example when a
pinned file of an input changed after its date of last update was read. A real run reads the
token from the `HF_TOKEN` environment variable only. The full rules, and what to do after a stop:
section [Publishing](https://public-money-fr.readthedocs.io/en/latest/develop.html#publishing) of
the docs.

## Repository layout

| Path | Content |
| --- | --- |
| `app/` | the Streamlit application: `Home.py` and `pages/` |
| `core/` | the shared package: command line, fetch, parse, tables, publish, and the source manifest in `core/sources/` |
| `projects/` | one package for each project |
| `docs/` | the documentation that Read the Docs builds with Sphinx |
| `tests/` | the pytest tests and their fixtures |
| `.github/` | the workflows, the script that reports a failed refresh (`.github/scripts/`), the issue form, the pull request template and the Dependabot settings |
| `sources.lock.json` | the size and SHA-256 of each fetched file |
| `render.yaml` | the Render settings of the application |
| `data/` | the raw files and the built tables, made by the commands; git-ignored |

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
