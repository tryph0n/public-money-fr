# public-money-fr

A reproducible pipeline that pins the public files of French public finances, from the State
budget and accounts to the growth forecasts of the budget bills, builds checked tables from them
and publishes them on Hugging Face, so that anyone can compare what governments announce, what
Parliament votes and what the State spends.

[![CI](https://github.com/tryph0n/public-money-fr/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/tryph0n/public-money-fr/actions/workflows/ci.yml?query=branch%3Amain)
[![Documentation](https://app.readthedocs.org/projects/public-money-fr/badge/?version=latest)](https://public-money-fr.readthedocs.io/en/latest/)

[Site, in French](https://tryph0n.github.io/public-money-fr/) ·
[Documentation](https://public-money-fr.readthedocs.io/en/latest/) ·
[Dataset `core`](https://huggingface.co/datasets/sam-bot/public-money-core) ·
[Dataset `finance`](https://huggingface.co/datasets/sam-bot/public-money-finance) ·
[Data dictionary](https://public-money-fr.readthedocs.io/en/latest/_generated/data_dictionary.html) ·
[Coverage and quality](https://public-money-fr.readthedocs.io/en/latest/_generated/coverage.html)

<!-- docs/index.md includes from here -->
Pre-release: no release yet (version 1.0 is planned in
[milestone M5 Release](https://github.com/tryph0n/public-money-fr/milestones)). The tables, their
columns and the site can change from one commit to the next. The data is not yet ready for
reuse in a publication.
<!-- docs/index.md includes up to here -->

## The three questions

Three projects share one package, `core`. Each project answers one question.

1. **Security** (Project 1, `projects/security_means`): How do the means that the State gives to
   security compare with the commitments that it published? Which published data can show a
   change in crime or in the feeling of insecurity, and what are their limits?
2. **Public finance** (Project 2, `projects/public_finance`): How do what successive governments
   announce, what Parliament votes and what the State spends and collects compare? And how do
   they compare with the public finances at that time?
3. **Election 2027** (Project 3, `projects/election_2027`): How do the figures that the
   candidates put forward compare with the published accounts of France?

## How it works

<!-- docs/pipeline_design.md and docs/diagrams.md include from here -->
```mermaid
flowchart TB
    accTitle: The path of the data, from the public producers to the site
    accDescr: The source manifest lists each source of the public producers. For most sources, fetch downloads the file and pins it in sources.lock.json. For the others, a person downloads the file or types its values, and extract writes the rows. Then build makes the tables, validate checks them and publish uploads them to the Hugging Face datasets core and finance. The command web.build makes the static site from the dataset finance.
    producers(["Public producers<br>budget ministry, INSEE, Eurostat..."])
    manifest[/"Source manifest<br>core/sources/*.yaml"/]
    fetch["fetch"]
    extract["extract"]
    raw[/"Raw files, pinned in<br>sources.lock.json"/]
    rows[/"Committed rows<br>core/sources/rows/"/]
    build["build<br>makes the tables"]
    validate["validate<br>checks the tables"]
    publish["publish<br>uploads the tables"]
    core[("Hugging Face<br>dataset core")]
    finance[("Hugging Face<br>dataset finance")]
    web["web.build<br>makes the pages"]
    site(["Static site<br>GitHub Pages"])
    producers -->|"the project lists<br>each source"| manifest
    manifest -->|"a script downloads<br>the file"| fetch
    manifest -->|"a person downloads the file<br>or types its values"| extract
    fetch --> raw --> build
    extract --> rows --> build
    build --> validate --> publish
    publish --> core
    publish --> finance --> web --> site
    classDef command fill:#1b2030,stroke:#7c8290,color:#ffffff
    classDef file fill:#f1f2f4,stroke:#7c8290,color:#1b2030
    classDef place fill:#c6ccd5,stroke:#474d5c,color:#1b2030
    class fetch,extract,build,validate,publish,web command
    class manifest,raw,rows file
    class producers,core,finance,site place
```
<!-- docs/pipeline_design.md and docs/diagrams.md include up to here -->

1. The source manifest (`core/sources/*.yaml`) gives the producer, the access, the licence and
   the date of last update of each source, also of a source that a person downloads by hand. The
   docs build makes the data catalogue from it.
2. `fetch` downloads the sources that a script can download into `data/raw/` and pins each file: it
   writes its size and its SHA-256 in `sources.lock.json`, so that a later run sees a change. In the
   monthly refresh, the pin check (`core/fetch/pins.py`) compares these pins with the committed ones
   before the build.
3. `build` runs the table builders of the entry point group `public_money_fr.builders`
   (`pyproject.toml`) and writes Parquet tables in `data/build/<dataset>/`. For a source
   downloaded by hand, a builder reads the rows that `extract` writes, from the file or from values
   that a person typed, and that are committed. The tables of the dataset `finance` are made from
   those of `core`, and a few of them also read source files.
4. `validate` checks the tables against their schemas, the builders and the manifest, and the
   sources of the rows against the source ids of each file.
5. `publish` uploads the tables of each dataset to Hugging Face, with a card made from the manifest.
6. `web.build` reads the published tables of `finance` and writes the static site, which the
   workflow `.github/workflows/pages.yml` puts on GitHub Pages.

The workflow `.github/workflows/data-refresh.yml` is set to run `fetch`, `build`, `validate`, `publish`
and a coverage check on the first day of each month and by hand; it skips only the datasets that
read a changed pin, a source whose host was unavailable, or a table of those. The section [Monthly
refresh](https://public-money-fr.readthedocs.io/en/latest/develop.html#monthly-refresh) of the docs
gives the edge cases. The page [Pipeline
design](https://public-money-fr.readthedocs.io/en/latest/pipeline_design.html) says why the pipeline is
built as it is, with a record for each main choice.

Stack, from `pyproject.toml`: Python, pandas, pandera, PyArrow, python-calamine, PyYAML,
huggingface-hub, Jinja2 and Altair; pytest (with pytest-xdist and Playwright), Ruff and mypy for
the checks; Sphinx, MyST-Parser, Furo and sphinxcontrib-mermaid for the docs.

## Status

The tables that `build` writes (nine for the dataset
[`sam-bot/public-money-core`](https://huggingface.co/datasets/sam-bot/public-money-core), the rest
for [`sam-bot/public-money-finance`](https://huggingface.co/datasets/sam-bot/public-money-finance)),
what one row of each holds and the years that it covers are on the page
[Published tables](https://public-money-fr.readthedocs.io/en/latest/tables.html). `publish` uploads
the tables to Hugging Face, and a change of the build reaches the Hub at the next publish that
succeeds, so until then a table on the Hub can hold other years or rows than the build of this commit.

Built on `main`:

- Commands (`core/cli.py`): `fetch`, `extract`, `build`, `validate` and `publish`, `nomenclature-page`, which
  writes the page Programme and mission changes, `coverage`, which writes the committed row
  counts of the State budget tables by year (`docs/coverage/`, shown on the page Coverage and
  quality) or checks them, and `version`, which records a new version of the tables of a dataset;
  their help and their exit codes are on the page
  [Commands](https://public-money-fr.readthedocs.io/en/latest/_generated/cli.html).
- Sources: one file for each source in `core/sources/`, listed in the
  [data catalogue](https://public-money-fr.readthedocs.io/en/latest/catalogue.html).
- Tables: `uv run python -m core build` writes the tables of each dataset in `data/build/<dataset>/`
  and the lists of the nomenclature build in `data/build/nomenclature/`, which `nomenclature-page`
  reads. `uv run python -m core build finance` also writes `macro_fr`, `legislative_texts`,
  `state_monthly`, `state_revenue_lines`, `state_budget_lines`, `state_employment`,
  `state_balance_sheet`, `nomenclature` and `fiscal_commitments` in `data/build/core/`, because the tables of `finance` read them.
- Monthly refresh: the workflow `data-refresh.yml` runs `fetch`, `build`, `validate`, `publish` and a coverage check on
  GitHub Actions only while it is enabled. Its
  [Actions page](https://github.com/tryph0n/public-money-fr/actions/workflows/data-refresh.yml)
  shows whether it is enabled; see [How it works](#how-it-works).
- Site: a [static site](https://tryph0n.github.io/public-money-fr/) on GitHub Pages, in
  French (`web/`). It answers the question of project 2, public finance (see
  [The three questions](#the-three-questions)), on these pages, the numbered tabs of one folder. Each
  page opens on its question, then on the chart or the list that answers it:
  - [« Vue d’ensemble »](https://tryph0n.github.io/public-money-fr/finances-publiques.html):
    what the State had, what the finance law voted and what the State spent, year by year;
  - [« Recettes et solde budgétaire »](https://tryph0n.github.io/public-money-fr/recettes-et-solde.html):
    the revenue and the budget balance, voted and collected, and the flows from the revenue to the
    missions;
  - [« Dépenses »](https://tryph0n.github.io/public-money-fr/depenses.html):
    the credits and the staff that Parliament voted and that the State used, by mission and
    programme;
  - [« Patrimoine et dettes de l’État »](https://tryph0n.github.io/public-money-fr/ce-que-l-etat-possede-et-doit.html):
    the balance sheet of the State, its negotiable debt, its debt charge and the long-term interest
    rate;
  - [« Toutes les administrations publiques »](https://tryph0n.github.io/public-money-fr/administrations-publiques.html):
    the deficit and the debt of general government and of its sub-sectors;
  - [« Cohérence du budget voté »](https://tryph0n.github.io/public-money-fr/budget-vote.html) and
    [« Cohérence de l’exécution »](https://tryph0n.github.io/public-money-fr/budget-execute.html):
    the vote and the outturn against the plans of the State, the arithmetic of the debt and the
    growth forecasts;
  - [« Écarts marquants »](https://tryph0n.github.io/public-money-fr/ecarts-marquants.html):
    the gaps that fixed rules select, each with links to its files.

  The pages of the two other projects, [« Sécurité »](https://tryph0n.github.io/public-money-fr/securite.html)
  and [« Élection 2027 »](https://tryph0n.github.io/public-money-fr/election-2027.html), give
  their question and no data yet. The page
  [« À propos des données »](https://tryph0n.github.io/public-money-fr/a-propos-des-donnees.html)
  says how the work is done, what the raw data hold and their limits, and links to the files of each
  published dataset. The site is deployed after `CI` passes on a commit of `main`, and after each run
  of `data-refresh`. It reads the published tables: a part whose table is not published yet says so.
- Docs: a getting-started page with the quick start; how-to guides (add a source, act on a "Data
  refresh failed" or "Pinned source changed upstream" issue, turn the monthly schedule on again,
  extract the rows of a manual source, type the rows of a pinned document, write a project table,
  report a data error); explanation pages (the methods of fetch, parse and check, the State budget
  model, the rules of the three tests of project 2, the thresholds of its highlights, the wording
  rules and the design rules of the site, the import boundary, and the design of the pipeline with a
  record of each main choice); an overview of project 2; the licences and attributions; and
  reference pages (the data catalogue, the data dictionary
  of the tables, the coverage and quality of the tables with the traps of each source, the command
  help, the programme and mission changes of the State budget, the pipeline reference, the revenue
  sources and the staff sources with the years and stages of the revenue and staff tables and why
  the others are missing, and the API reference of `core`).

Not built yet:

- The shared table `performance_indicators` (`core/tables/schemas.py`): no builder writes it yet.
- The tables of projects 1 and 3 (see [The three questions](#the-three-questions)): no builder writes
  to the datasets `security` and `election`.
- Next steps: the [milestones](https://github.com/tryph0n/public-money-fr/milestones).

## Links

- Documentation: <https://public-money-fr.readthedocs.io/en/latest/>. Read the Docs builds it from `main`.
- Data catalogue, with the producer, licence and date of last update of each source: <https://public-money-fr.readthedocs.io/en/latest/catalogue.html>.
- Data dictionary, with the columns of each table: <https://public-money-fr.readthedocs.io/en/latest/_generated/data_dictionary.html>.
- Dataset: the page of [`sam-bot/public-money-core`](https://huggingface.co/datasets/sam-bot/public-money-core)
  on Hugging Face shows its card, a viewer of its tables, and how to read the tables with DuckDB and
  pandas. `sam-bot` is the Hugging Face account of the author.
- Dataset of project 2: the page of
  [`sam-bot/public-money-finance`](https://huggingface.co/datasets/sam-bot/public-money-finance)
  on Hugging Face shows its card, a viewer of its tables, and how to read them with DuckDB and pandas.
- Coverage and quality of the tables, with the traps of each source: <https://public-money-fr.readthedocs.io/en/latest/_generated/coverage.html>.
- Site, in French: <https://tryph0n.github.io/public-money-fr/>. It answers the question of
  project 2; the section [Status](#status) lists its pages.
- Method of project 2: the overview [Public finance](https://public-money-fr.readthedocs.io/en/latest/public_finance.html),
  then one page for each test:
  [Test 1: vote and execution](https://public-money-fr.readthedocs.io/en/latest/test_1_vote_and_execution.html),
  [Test 2: the voted budget](https://public-money-fr.readthedocs.io/en/latest/test_2_voted_budget.html) and
  [Test 3: the execution](https://public-money-fr.readthedocs.io/en/latest/test_3_execution.html).

## Use the tables

The [data dictionary](https://public-money-fr.readthedocs.io/en/latest/_generated/data_dictionary.html)
gives the columns of each table and their units, and the
[State budget model](https://public-money-fr.readthedocs.io/en/latest/state_budget_model.html)
defines the stages and the title groups of `state_budget_lines`. Four examples, the first three
with tables of the dataset `core` and the last one with a table of the dataset `finance`:

- How do the credits that Parliament voted for a programme compare with what the State spent?
  In `state_budget_lines`, take the rows of one `programme_code` and one `credit_type` (`AE`,
  commitment credits, or `CP`, payment credits) at the `stage` `voted` and at the `stage`
  `executed`: the sum of `amount_eur` over `title_group` gives the two amounts of each `year`. Join
  `nomenclature` on `year` and `programme_code` for the `programme_label`, the `mission_label` and
  the `mission_family`; the page
  [Programme and mission changes](https://public-money-fr.readthedocs.io/en/latest/nomenclature_changes.html)
  lists, from one year to the next, the programmes that appear or disappear and those whose
  mission label, mission family or budget part changes. For the general budget, the voted amounts
  of 2010 are not the vote of that year, so do not compare them with the spending:
  [Test 1](https://public-money-fr.readthedocs.io/en/latest/test_1_vote_and_execution.html#the-budget-general-of-2010)
  gives the reason.
- How does the voted staff of a programme compare with the staff that the State used? In
  `state_employment`, `fte` (full-time equivalents worked, not euros) at the `stage` `voted` and
  at the `stage` `executed`, for one `year` and `programme_code`; the table holds both stages for
  2017 to 2023. The voted staff of a programme is not a ceiling: the finance law sets the ceilings
  of jobs by ministry and by annex budget. The page
  [Staff sources](https://public-money-fr.readthedocs.io/en/latest/staff_sources.html) gives the
  file of each year and stage.
- How does the revenue that the finance law for 2024 expected compare with what the State
  collected? In `state_revenue_lines`, the rows of `year` 2024 at the `stage` `voted` and at the
  `stage` `collected` give one `amount_eur` for each `line_label` (its code in `line_code`) and
  `hierarchy_level`. The file of 2024 gives the collected amount only at the levels 3 (the
  sections, such as `16 - Taxe sur la valeur ajoutée (total)`) and 4 (the four categories, such
  as `Recettes fiscales (total)`); its rows of the other levels hold 0. Compare one level at a
  time: the levels restate the same revenue, so a sum across levels counts it more than once. The
  page
  [Revenue sources](https://public-money-fr.readthedocs.io/en/latest/revenue_sources.html) says
  why the other years have no `collected` stage, and why the voted tax revenue of 2024 is above
  the finance law.
- How far was the public deficit of a year from what the State had planned? In
  `commitment_deviations`, take the rows of the `indicator` `net_lending` (the balance of general
  government in per cent of GDP, below zero for a deficit) and of `test` 3: for each `target_year`
  from 2002 to 2025, `planned_value` is the plan, `compared_value` is the outturn, and `deviation` is
  the outturn minus the plan, in points of GDP. `document` and `document_date` identify the plan; a
  plan read from the database of the European Commission has the name of the database in
  `document`, and `document_date` tells the programme. The plan uses the definitions of its time and
  the outturn those of today, so a deviation also holds the changes of the national accounts since
  the plan. `test` 2 compares the same plan with the balance that the finance law voted, from 2014.
  When a row has no `deviation`, `no_deviation_reason` says why. The page
  [Test 3: the execution](https://public-money-fr.readthedocs.io/en/latest/test_3_execution.html)
  gives the rule that chooses the plan of each year.

This command reads `state_budget_lines` from the dataset and prints, for each year, the payment
credits of the general budget that the finance law voted and that the State spent, in euros. The
voted amount of 2010 is not the vote of that year (see the first question above). The command
needs only [uv](https://docs.astral.sh/uv/) and runs from any folder, with no clone. A public
dataset needs no Hugging Face account and no token.

```sh
uv run --no-project --with pandas --with pyarrow --with huggingface-hub python - <<'EOF'
import pandas as pd

lines = pd.read_parquet(
    "hf://datasets/sam-bot/public-money-core/data/state_budget_lines.parquet",
    dtype_backend="pyarrow",
)
general_cp = lines[(lines["budget_part"] == "BG") & (lines["credit_type"] == "CP")]
totals = general_cp.groupby(["year", "stage"])["amount_eur"].sum().unstack("stage")
print(totals[["voted", "executed"]])
EOF
```

From the folder of a clone (see [Quick start](#quick-start)), `uv run python -` runs the same
code with the versions that the project pins. Each refresh can change the values, so this README
quotes none. The section "Use the data" of the
dataset card gives a query with DuckDB.

To read one version of a table, put the tag of the version after the dataset name in the path, for
example `@v0.9.0`:

```python
pd.read_parquet(
    "hf://datasets/sam-bot/public-money-core@v0.9.0/data/state_budget_lines.parquet",
    dtype_backend="pyarrow",
)
```

A version keeps the rows and values of its first publish, so it does not get the later refreshes
of the data. The section
[Versions](https://huggingface.co/datasets/sam-bot/public-money-core#versions) of the dataset card
lists the versions and what changed in each; the `finance` dataset has its own versions and its
own tags. The publish creates the tag of a version after the upload and never moves it.

The first version of each dataset is 0.9.0. The tables and columns can still change until version
1.0.0, and such a change gets a new version. A tag keeps the files of its version for good, so code
that reads a tag does not break.

## What the pipeline guarantees

Each line names the file that does it and the docs page that gives its rules.

- Each fetched file is pinned: `fetch` writes its size and SHA-256 in `sources.lock.json`. The pin
  check logs a changed pin as a warning, blocks the datasets that read its source, and exits 1
  when a file has no committed entry. Code:
  [`core/fetch/pins.py`](core/fetch/pins.py); rules:
  [Methods, Fetch](https://public-money-fr.readthedocs.io/en/latest/methods.html#fetch).
- Each source records its licence (name, URL, date read); a source with no declared licence
  records instead the basis of reuse and the decision that allows it. Code:
  [`core/sources/manifest.py`](core/sources/manifest.py); rules: API page of
  [`core.sources.manifest`](https://public-money-fr.readthedocs.io/en/latest/api/generated/core.sources.manifest.html).
- An amount is read as an exact decimal and an empty cell is not a zero. A number written with an
  exponent fails, except the cells of the 2023 State budget and revenue files that the producer
  rounded: they are loaded with the value they show, and the totals that hold one are reported as
  not comparable. Code: [`core/parse/numbers.py`](core/parse/numbers.py) and
  [`core/parse/records.py`](core/parse/records.py); rules:
  [Methods, Parse](https://public-money-fr.readthedocs.io/en/latest/methods.html#parse).
- A table is written only after its schema and its key are checked, and the file stores its
  source ids, change notes, build date, commit and key. Code:
  [`core/tables/writer.py`](core/tables/writer.py); rules:
  [Pipeline reference, Write a shared table](https://public-money-fr.readthedocs.io/en/latest/develop.html#write-a-shared-table).
- A publish never deletes a file, a second publish of the same content makes no commit, and a dry
  run makes no network call. Code: [`core/publish/publisher.py`](core/publish/publisher.py);
  rules: [Pipeline reference, Publishing](https://public-money-fr.readthedocs.io/en/latest/develop.html#publishing).
- The docs build writes one catalogue page for each source of the manifest. Code:
  [`core/publish/catalogue.py`](core/publish/catalogue.py); rules:
  [Data catalogue](https://public-money-fr.readthedocs.io/en/latest/catalogue.html).
- The docs build also writes the data dictionary, one section for each table of `SCHEMAS` and for each project table of a registered
  builder. Code:
  [`core/tables/dictionary.py`](core/tables/dictionary.py); page:
  [Data dictionary](https://public-money-fr.readthedocs.io/en/latest/_generated/data_dictionary.html).
- The docs build writes the page Coverage and quality, and stops on a note that the committed row
  counts contradict. Code: [`core/tables/coverage_page.py`](core/tables/coverage_page.py); rules:
  [Pipeline reference, Notes on the coverage page](https://public-money-fr.readthedocs.io/en/latest/develop.html#notes-on-the-coverage-page).

## Publishing

`uv run python -m core publish [DATASET ...] [--dry-run]` uploads the built tables of each named
dataset (all four if none is named) to Hugging Face, with a card generated from the manifest. The
rules: section [Publishing](https://public-money-fr.readthedocs.io/en/latest/develop.html#publishing) of the docs. What to do when a publish
stops: [After a "Data refresh failed" issue](https://public-money-fr.readthedocs.io/en/latest/refresh_failed.html#step-publish).

## Quick start
<!-- docs/getting_started.md includes from here -->

Prerequisites: git, [uv](https://docs.astral.sh/uv/) and Python 3.13 (`.python-version`, `requires-python`).

On a clean clone, each command below exits 0, and `publish --dry-run` makes no network call. `fetch`
reads public hosts: it exits 3 when one of them does not answer or limits the rate of requests, and a
later run can pass; it exits 4 when one of them refuses the request.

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

Build the static site: `uv run python -m web.build`, which writes the pages into `data/site/`
(git-ignored). The build reads the tables that the pages name from Hugging Face; set
`PUBLIC_MONEY_MARTS_DIR=data/build` to read the tables that `build` wrote instead. Preview it:
`uv run python -m http.server -d data/site`, then open <http://localhost:8000>. The server does not
exit: it serves the site until it is stopped.

Build the documentation:
`uv run --locked --group docs sphinx-build -W --keep-going -b html docs docs/_build/html`, the command
of the CI, which writes the pages into `docs/_build/html/` (git-ignored) and fails on a warning.
<!-- docs/getting_started.md includes up to here -->

## How the project is developed

AI coding agents write the code, the tests, the docs and the text of the issues, in a workflow that the author designed. The author builds each issue with an orchestrator agent, reads it, and takes the design decisions. For each issue, a builder agent writes the commit, a separate verifier agent checks it against the issue, and a corrector agent fixes what the verifier finds. Each pull request lists its claims with the test or run that proves each one ([pull request template](.github/pull_request_template.md)). Hooks and CI run the mechanical checks. A pull request is merged after the independent check of its commits, a green CI and the read of the author.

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

The page [Licences and attributions](https://public-money-fr.readthedocs.io/en/latest/_generated/licences.html)
gives, for each input of the tables, what its licence asks of a reuser.

<!-- docs/licences.md includes from here -->
Each part of the project has its own licence:

- The tables of each dataset: the Licence Ouverte 2.0 (Etalab), `etalab-2.0` in the card of the
  dataset. A reuser of a table names the dataset, with a link to its card, and the build date. The
  card gives the producer, the licence and the date of the last update of each input, and the
  changes that this project made, so the link can give the credit that the inputs ask: the Licence
  Ouverte 2.0 accepts a link that makes the source clear, and CC BY 4.0 a link to a page that holds
  the credit. A reuser who changes the data of a table also says so, as CC BY 4.0 and Eurostat ask,
  and adds that Eurostat bears no responsibility for the change if the table reads its data.
- The rows of data that the repository holds (`core/sources/rows/` and `core/sources/typed/`):
  the Licence Ouverte 2.0. A reuser names the repository and, for each source of the rows, does
  what its licence or its legal basis asks: the credit of CC BY 4.0 for `scp-database`, at least the
  producer and the date of the last update for the others.
- The code and the documentation: Apache-2.0, see
  [LICENSE](https://github.com/tryph0n/public-money-fr/blob/main/LICENSE).
- The font files of `web/static/fonts/`, Latin subsets of Young Serif and Rethink Sans (Google
  Fonts): the SIL Open Font License 1.1, not Apache-2.0. The site links to the text of each licence:
  [Young Serif](https://github.com/tryph0n/public-money-fr/blob/main/web/static/fonts/OFL-young-serif.txt)
  and [Rethink Sans](https://github.com/tryph0n/public-money-fr/blob/main/web/static/fonts/OFL-rethink-sans.txt).
- The chart scripts of `web/static/vendor/` (Vega, Vega-Lite and vega-embed): copies of npm
  releases under the BSD-3-Clause licence. Their bundles hold packages under the ISC, MIT, 0BSD,
  BSD-3-Clause and Unlicense licences, and the ColorBrewer colour schemes under Apache-2.0. The
  texts of the licences are in one file for each script:
  [Vega](https://github.com/tryph0n/public-money-fr/blob/main/web/static/vendor/LICENSES-vega.txt),
  [Vega-Lite](https://github.com/tryph0n/public-money-fr/blob/main/web/static/vendor/LICENSES-vega-lite.txt)
  and [vega-embed](https://github.com/tryph0n/public-money-fr/blob/main/web/static/vendor/LICENSES-vega-embed.txt).
  The [README of the folder](https://github.com/tryph0n/public-money-fr/blob/main/web/static/vendor/README.md)
  gives the source and the SHA-256 of each file. The French date locale of the same folder comes
  from `d3-time-format`, one of these packages (ISC).
<!-- docs/licences.md includes up to here -->
