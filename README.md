# public-money-fr

A reproducible pipeline for open data on French public finances. It publishes tables of the
French State budget on Hugging Face, with the credits of each programme from 2010 to 2025.

[![CI](https://github.com/tryph0n/public-money-fr/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/tryph0n/public-money-fr/actions/workflows/ci.yml?query=branch%3Amain)
[![Documentation](https://app.readthedocs.org/projects/public-money-fr/badge/?version=latest)](https://public-money-fr.readthedocs.io/en/latest/)

<!-- docs/index.md includes from here -->
Pre-release: no release yet (version 1.0 is planned in
[milestone M5 Release](https://github.com/tryph0n/public-money-fr/milestones)). The tables, their
columns and the site can change from one commit to the next. The data is not yet ready for
reuse in a publication.
<!-- docs/index.md includes up to here -->

## Status

Published: the dataset
[`sam-bot/public-money-core`](https://huggingface.co/datasets/sam-bot/public-money-core) on
Hugging Face holds nine tables: four of the French State budget, one of the accounts of the State (the
balance sheet), one of its budget situation month by month, one of the totals of each year by legislative
text, one of the macro-economic series of France (general government, GDP, the negotiable debt of
the State and the long-term interest rate) and one of the targets of the
stability programmes, of the medium-term plan of October 2024 and its progress reports, and of the
programming laws:

| Table | One row | Years, and years of each stage |
| --- | --- | --- |
| `state_budget_lines` | the credits, in euros, of one year, budget part, programme, title group, stage and credit type | 2010 to 2025: `voted` and `executed` 2010 to 2025; `bill` 2011 to 2025; `amendments` 2011 to 2014, 2016, 2017 and 2021 to 2023; the stages between the vote and the execution (`amending_laws`, `carried_over`, `regulatory_moves`, `funds_attached`, `asymmetric_fungibility` and `opened`) 2023 to 2025 |
| `state_revenue_lines` | the revenue, in euros, of the general budget for one year, line and stage | 2023 to 2025: `voted` and `amending_laws` 2023 and 2024; `collected` 2024; `collected_gross` 2023 to 2025 |
| `state_employment` | the staff, in full-time equivalents worked (ETPT), of one year, programme and stage | 2011 to 2025: `voted` 2011 to 2023; `bill` 2011 to 2014, 2016, 2017 and 2019 to 2023; `amendments` 2011 to 2014, 2016, 2017 and 2023; `executed` 2017 to 2025 |
| `nomenclature` | the labels of one programme and of its mission, and its mission family, for one year | 2010 to 2025 |
| `state_balance_sheet` | the amount, in euros, of one line of the balance sheet or of the income statement of the State, for one year and section | 2006 to 2024 |
| `state_monthly` | the amount, in euros, of one line of the budget situation of the State (the balance, the spending by nature, the revenue by tax) for one month, cumulative from January, so that December is the total of the year | 2013 to 2026 (the months up to the last one that a person pinned) |
| `legislative_texts` | the amount, in euros, of one line of the budget of the State (the balance, the spending by nature, the revenue by tax) for one year and one text: the initial finance law (`LFI`), the last amending law (`Dernière LFR/LFG`, 8 lines only) or the execution of the year (`Exécution`); a line with no value has no row | 2013 to 2025 |
| `macro_fr` | the value of one macro-economic series of France (balance, primary balance, interest and debt of general government and, for the deficit and the debt, of its sub-sectors, GDP, growth of real GDP; month by month, the negotiable debt of the State and the long-term interest rate), in euros, per cent of GDP or per cent, for one year, month (monthly series only), indicator, sector and unit | 1949 to 2028 (2026 to 2028 are forecasts; the monthly series: `state_debt` from 2009, `long_term_rate` from 1980, up to the last month that a person pinned) |
| `fiscal_commitments` | the value of one indicator (net lending and gross debt as a share of GDP, growth of real GDP in per cent; from the plan of October 2024, also the growth of net primary expenditure) that one stability programme, one programming law of public finances (the six laws, 2009 to 2012 up to 2023 to 2027; net lending and gross debt only), or the medium-term plan of October 2024 and its progress reports of 2025 and 2026, planned for France for one target year; the programmes of December 1998 to April 2014 come from one file of the European Commission, and the ten programmes of April 2015 to April 2024, the plan, the two reports and the six laws are typed by hand from their documents, with the page or the article of each value | target years 1998 to 2029 |

A stage does not hold every budget part in each of its years. Before you use the figures, read the
page [Coverage and quality](https://public-money-fr.readthedocs.io/en/latest/_generated/coverage.html):
it gives the rows of each year, stage and budget part, says why an empty cell is empty, and
lists the traps and the changes made by the project for each source.

2021 and 2022: no open-data portal publishes the executed State budget of these two years by
programme. Their `executed` credits and staff come from the RAP synthesis workbooks of
budget.gouv.fr, `RAP_synthese_2021.xls` and `RAP2022_synthese_chiffres.xls` (rapports annuels de
performances, sheets `Crédits` and `Emplois`). The site does not serve these files to scripts, so
they are downloaded by hand, and the rows read from them are committed in `core/sources/rows/`,
where `build` reads them. In the 2021 file, the title cells of five annex budget programmes (612,
613, 614, 623 and 624) do not add up to their total; their other titles are rebuilt as the total
less title 2, and the dataset card gives the change. The stages `bill`, `amendments` and `voted`
of 2021 and 2022 come from the open data of the finance laws and of the bills, listed in the
[data catalogue](https://public-money-fr.readthedocs.io/en/latest/catalogue.html).

Built on `main`:

- Commands (`core/cli.py`): `fetch`, `extract`, `build`, `validate` and `publish`, `nomenclature-page`, which
  writes the page Programme and mission changes, and `coverage`, which writes the committed row
  counts of the State budget tables by year (`docs/coverage/`, shown on the page
  [Coverage and quality](https://public-money-fr.readthedocs.io/en/latest/_generated/coverage.html))
  or checks them; their help and their exit codes are on the page
  [Commands](https://public-money-fr.readthedocs.io/en/latest/_generated/cli.html).
- Sources: one file for each source in `core/sources/`, listed in the
  [data catalogue](https://public-money-fr.readthedocs.io/en/latest/catalogue.html).
- Tables: `uv run python -m core build` writes the tables of each dataset in `data/build/<dataset>/`
  (the nine tables above in `data/build/core/`, `budget_growth_forecasts` in `data/build/finance/`),
  and the lists of the nomenclature build in `data/build/nomenclature/`, which
  `nomenclature-page` reads. Each pull request that adds or removes a table, or changes the years
  of one, updates this line and the table above.
- Monthly refresh: the workflow `data-refresh.yml` runs `fetch`, `build`, `validate`, `publish` and a coverage check on
  GitHub Actions only while it is enabled. Its
  [Actions page](https://github.com/tryph0n/public-money-fr/actions/workflows/data-refresh.yml)
  shows whether it is enabled; see [How it works](#how-it-works).
- Site: <https://tryph0n.github.io/public-money-fr/>. A static site on GitHub Pages, in French. Its
  pages do not show the tables yet; the page "À propos des données" links to the files of each
  published dataset. It is deployed after `CI` passes on a commit of `main`, and after each run of
  `data-refresh`.
- Docs: a getting-started page with the quick start; how-to guides (add a source, act on a "Data
  refresh failed" or "Pinned source changed upstream" issue, turn the monthly schedule on again,
  extract the rows of a manual source, type the rows of a pinned document, write a project table,
  report a data error); explanation
  pages (the methods of fetch, parse and check, the State budget model, the import boundary); and
  reference pages (the data catalogue, the data dictionary of the tables, the coverage and quality
  of the tables with the traps of each source, the command help, the programme and mission changes
  of the State budget, the pipeline reference, the revenue sources and the staff sources with the
  years and stages of the revenue and staff tables and why the others are missing, and the API
  reference of `core`).

Dataset of project 2,
[`sam-bot/public-money-finance`](https://huggingface.co/datasets/sam-bot/public-money-finance)
(see [The three questions](#the-three-questions)): `build` writes one table,
`budget_growth_forecasts`: for each budget year from 1999 to 2025, the growth of real GDP that the
budget bill relied on (given in its economic, social and financial report; for 2000, in the bill
itself), the growth that happened
(`real_growth` of `macro_fr`, AMECO) and the error. `uv run python -m core build finance` writes it
in `data/build/finance/`, after it writes `macro_fr`, which it reads, in `data/build/core/`.

Not built yet:

- The shared table `performance_indicators` (`core/tables/schemas.py`): no builder writes it yet.
- The other tables of the three projects (see [The three questions](#the-three-questions)): no
  builder writes to the datasets `security` and `election`, and the dataset `finance` holds one
  table.
- Next steps: the [milestones](https://github.com/tryph0n/public-money-fr/milestones).

## Links

- Documentation: <https://public-money-fr.readthedocs.io/en/latest/>. Read the Docs builds it from `main`.
- Data catalogue, with the producer, licence and date of last update of each source: <https://public-money-fr.readthedocs.io/en/latest/catalogue.html>.
- Data dictionary, with the columns of each table: <https://public-money-fr.readthedocs.io/en/latest/_generated/data_dictionary.html>.
- Dataset: the page of [`sam-bot/public-money-core`](https://huggingface.co/datasets/sam-bot/public-money-core)
  on Hugging Face shows its card, a viewer of its tables, and how to read the tables with DuckDB and
  pandas. `sam-bot` is the Hugging Face account
  of the author.
- Dataset of project 2: the page of
  [`sam-bot/public-money-finance`](https://huggingface.co/datasets/sam-bot/public-money-finance)
  on Hugging Face shows its card, a viewer of its table, and how to read it with DuckDB and pandas.
- Coverage and quality of the tables, with the traps of each source: <https://public-money-fr.readthedocs.io/en/latest/_generated/coverage.html>.
- Site: <https://tryph0n.github.io/public-money-fr/>. Its pages do not show the tables yet.

## Use the tables

The [data dictionary](https://public-money-fr.readthedocs.io/en/latest/_generated/data_dictionary.html)
gives the columns of each table and their units, and the
[State budget model](https://public-money-fr.readthedocs.io/en/latest/state_budget_model.html)
defines the stages and the title groups of `state_budget_lines`. Three questions that the tables
answer:

- How do the credits that Parliament voted for a programme compare with what the State spent?
  In `state_budget_lines`, take the rows of one `programme_code` and one `credit_type` (`AE`,
  commitment credits, or `CP`, payment credits) at the `stage` `voted` and at the `stage`
  `executed`: the sum of `amount_eur` over `title_group` gives the two amounts of each `year`. Join
  `nomenclature` on `year` and `programme_code` for the `programme_label`, the `mission_label` and
  the `mission_family`; the page
  [Programme and mission changes](https://public-money-fr.readthedocs.io/en/latest/nomenclature_changes.html)
  lists, from one year to the next, the programmes that appear or disappear and those whose
  mission label, mission family or budget part changes.
- How many jobs did Parliament authorise for a programme, and how many did it use? In
  `state_employment`, `fte` (full-time equivalents worked, not euros) at the `stage` `voted` and
  at the `stage` `executed`, for one `year` and `programme_code`; the table holds both stages for
  2017 to 2023. The page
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

From the folder of a clone (see [Quick start](#quick-start)), this command reads
`state_budget_lines` from the dataset and prints, for each year, the payment credits of the
general budget that the finance law voted and that the State spent, in euros. A public dataset
needs no Hugging Face account and no token.

```sh
uv run python - <<'EOF'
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

Each refresh can change the values, so this README quotes none. The section "Use the data" of the
dataset card gives a query with DuckDB, and how to read a fixed version of a table.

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
4. `validate` checks the tables against their schemas, the builders and the manifest, and the
   sources of the rows against the source ids of each file.
5. `publish` uploads the tables of each dataset to Hugging Face, with a card made from the manifest.

The workflow `.github/workflows/data-refresh.yml` runs `fetch --skip-manual`, a check of the pinned
files and the tests, saves the downloaded files in the Actions cache, then restores them for a
second `fetch` that downloads only a file that is missing or differs, `build`, `validate`, `publish`
and a check of the coverage summaries. It skips only the datasets that read a changed pin or a
source whose host did not answer, and the datasets that read a table of those: it reports a changed
pin in its own issue (for a file read by periods whose periods read did not change, it only adds a
line to the summary of the run), and a host that did not answer makes the run fail after the
publish (before it, with nothing published, when the fetch passes its time limit). It is set to run
on the first day of each month and by hand. Details: section [Monthly
refresh](https://public-money-fr.readthedocs.io/en/latest/develop.html#monthly-refresh) of the docs.

Stack, from `pyproject.toml`: Python, pandas, pandera, PyArrow, python-calamine, PyYAML,
huggingface-hub and Jinja2; pytest, Ruff and mypy for the checks; Sphinx, MyST-Parser and Furo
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

Build the static site: `uv run python -m web.build`, which writes the five pages into `data/site/`
(git-ignored). Preview it: `uv run python -m http.server -d data/site`, then open
<http://localhost:8000>. The server does not exit: it serves the site until it is stopped.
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

AI coding agents write the code, the tests, the docs and the text of the issues, in a workflow that the author designed. The author builds each issue with an orchestrator agent, reads it, and takes the design decisions. For each issue, a builder agent writes the commit, a separate verifier agent checks it against the issue, and a corrector agent fixes what the verifier finds. Each pull request lists its claims with the test or run that proves each one ([pull request template](.github/pull_request_template.md)). Hooks and CI run the mechanical checks. A pull request is merged after the independent check of its commits and a green CI; the author reads each one, sometimes after the merge.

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

The font files of `web/static/fonts/` are not under Apache-2.0: they are renamed subsets of Source
Serif 4 and Source Sans 3 by Adobe, under the SIL Open Font License 1.1. The licence text of each
one sits next to it (`OFL-pmf-serif.txt`, `OFL-pmf-sans.txt`) and the site links to both.
