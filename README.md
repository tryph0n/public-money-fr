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
   they compare with the State's finances at that time?
3. **Election 2027** (Project 3, `projects/election_2027`): How do the figures that the
   candidates put forward compare with the published accounts of France?

## How it works

```mermaid
flowchart TB
    manifest["Source manifest<br>core/sources/*.yaml"] --> fetch["fetch"]
    fetch --> pins["Pin check<br>sources.lock.json"]
    pins --> build["build"]
    manual["Files downloaded<br>by hand<br>and typed values"] --> extract["extract"]
    extract --> rows["Committed rows<br>core/sources/rows/"]
    rows --> build
    build --> validate["validate"]
    validate --> publish["publish"]
    publish --> hf["Hugging Face<br>datasets"]
    hf --> site["Static site<br>GitHub Pages"]
```

1. The source manifest (`core/sources/*.yaml`) gives the producer, the access, the licence and
   the date of last update of each source. The docs build makes the data catalogue from it.
2. `fetch` downloads the sources into `data/raw/` and pins each file in `sources.lock.json`. In the
   monthly refresh, the pin check (`core/fetch/pins.py`) compares these pins with the committed ones
   before the build.
3. `build` runs the table builders of the entry point group `public_money_fr.builders`
   (`pyproject.toml`) and writes Parquet tables in `data/build/<dataset>/`. For a source
   downloaded by hand, a builder reads the rows that `extract` writes, from the file or from values
   that a person typed, and that are committed.
4. `validate` checks the tables against their schemas, the builders and the manifest, and the
   sources of the rows against the source ids of each file.
5. `publish` uploads the tables of each dataset to Hugging Face, with a card made from the manifest.
6. `web.build` reads the published tables and writes the static site, which the workflow
   `.github/workflows/pages.yml` puts on GitHub Pages.

The workflow `.github/workflows/data-refresh.yml` is set to run `fetch`, `build`, `validate`, `publish`
and a coverage check on the first day of each month and by hand; it skips only the datasets that
read a changed pin, a source whose host was unavailable, or a table of those. The section [Monthly
refresh](https://public-money-fr.readthedocs.io/en/latest/develop.html#monthly-refresh) of the docs
gives the edge cases. The page [Pipeline
design](https://public-money-fr.readthedocs.io/en/latest/pipeline_design.html) says why the pipeline is
built as it is, with a record for each main choice.

Stack, from `pyproject.toml`: Python, pandas, pandera, PyArrow, python-calamine, PyYAML,
huggingface-hub, Jinja2 and Altair; pytest (with pytest-xdist and Playwright), Ruff and mypy for
the checks; Sphinx, MyST-Parser and Furo for the docs.

## Status

At this commit, `uv run python -m core build` writes nine tables for the dataset
[`sam-bot/public-money-core`](https://huggingface.co/datasets/sam-bot/public-money-core) and
nineteen, `budget_growth_forecasts`, `commitment_deviations`, `debt_arithmetic`,
`legislative_totals_check`, `revenue_vote_execution`,
`revenue_sections_vote_execution`, `budget_balance_years`, `budget_balance_months`,
`state_budget_three_way`, `budget_flows`, `spending_voted_executed`,
`spending_voted_executed_programme`, `staff_voted_executed`, `general_government`,
`state_balance_totals`, `state_negotiable_debt`, `state_debt_interest`,
`long_term_rate_monthly` and `highlights`, for the dataset of project 2,
[`sam-bot/public-money-finance`](https://huggingface.co/datasets/sam-bot/public-money-finance)
(see [The three questions](#the-three-questions)). The years below are those of that build.
`publish` uploads the tables to Hugging Face, and the section Tables of the card of each dataset
lists the tables of its last publish, with their build date in the column Built on. A change of the
build reaches Hugging Face at the next publish that succeeds, so until then a table on the Hub can
hold other years or rows than the build of this commit.

Terms of the State budget tables: a stage is the step of the budget that an amount describes,
from the bill (`bill`) and the vote of the finance law (`voted`) to the execution (`executed`);
the budget part is the general budget (`BG`), the annex budgets (`BA`), the special allocation
accounts (`CAS`) or the financial loan accounts (`CCF`); the title group is title 2, staff costs
(`T2`), the other titles (`other`), or `unsplit` when the file gives no title; the credit type is
commitment credits (`AE`) or payment credits (`CP`). The page
[State budget model](https://public-money-fr.readthedocs.io/en/latest/state_budget_model.html)
defines them in full.

| Table | One row | Years, and years of each stage |
| --- | --- | --- |
| `state_budget_lines` | the credits, in euros, of one year, budget part, programme, title group, stage and credit type | 2010 to 2025: `voted` and `executed` 2010 to 2025; `bill` 2011 to 2025; `amendments` 2011 to 2014, 2016, 2017 and 2021 to 2023; the stages between the vote and the execution (`amending_laws`, `carried_over`, `regulatory_moves`, `funds_attached`, `asymmetric_fungibility` and `opened`) 2023 to 2025 |
| `state_revenue_lines` | the revenue, in euros, of the general budget for one year, line and stage | 2023 to 2025: `voted` and `amending_laws` 2023 and 2024; `collected` 2024; `collected_gross` 2023 to 2025 |
| `state_employment` | the staff, in full-time equivalents worked (ETPT), of one year, programme and stage | 2011 to 2025: `voted` 2011 to 2023; `bill` 2011 to 2014, 2016, 2017 and 2019 to 2023; `amendments` 2011 to 2014, 2016, 2017 and 2023; `executed` 2017 to 2025 |
| `nomenclature` | the labels of one programme and of its mission, and its mission family, for one year | 2010 to 2025 |
| `state_balance_sheet` | the amount, in euros, of one line of the balance sheet or of the income statement of the State, for one year and section | 2006 to 2024 |
| `state_monthly` | the amount, in euros, of one line of the budget situation of the State (the balance, the spending by nature, the revenue by tax) for one month, cumulative from January, so that December is the total of the year | 2013 to 2026 (the months up to the last one that a person pinned) |
| `legislative_texts` | the amount, in euros, of one line of the budget of the State (the balance, the spending by nature, the revenue by tax) for one year and one text: the initial finance law (`LFI`), the last amending law (`Dernière LFR/LFG`, 8 lines only) or the execution of the year (`Exécution`); a line with no value has no row | 2013 to 2025 |
| `macro_fr` | the value, in euros, per cent of GDP or per cent, of one macro-economic indicator of France for one year (and one month, for a monthly series), sector, unit and source (AMECO and Insee both give the balance and the debt of general government) | 1949 to 2028 (2026 to 2028 are forecasts; the monthly series: `state_debt` from 2009, `long_term_rate` from 1980, up to the last month that a person pinned) |
| `fiscal_commitments` | the value of one indicator (net lending, gross debt, growth of real GDP or of net primary expenditure) that one document (a stability programme, a programming law of public finances, an initial finance law (`finance_law`, the balance that the law voted for its own year), the medium-term plan of October 2024 or one of its progress reports; the programmes read from the file of the European Commission share one `document` and differ by `document_date`) planned for France for one target year | target years 1998 to 2029 |
| `budget_growth_forecasts` | the growth of real GDP, in per cent, that the budget bill of one year relied on, the growth that happened and the error, in points of growth | 1999 to 2025 |
| `commitment_deviations` | the balance or the debt of general government that the State planned for one year, in the latest stability programme, programming law or medium-term plan dated before 1 October of the year before, against the balance that the initial finance law voted (`test` 2) or the outturn (`test` 3), and the gap in points of GDP; a row with no gap gives its reason | 2002 to 2026: gap with the vote 2014 to 2026, gap with the outturn 2002 to 2025; the growth of net primary expenditure has its plan only (2026) |
| `debt_arithmetic` | the primary balance of general government that would have kept the debt ratio at its level of the year before, the actual primary balance, in per cent of GDP, and their gap, in points of GDP, for one year | 1979 to 2025 |
| `highlights` | one gap of the tables of `finance` that a [fixed rule](https://public-money-fr.readthedocs.io/en/latest/highlights_rules.html) selects (a programme over a series of years, a revenue total or line, a published total or a year), with the figures that triggered the rule and the ids of their source files | 2004 to 2025 |
| `legislative_totals_check` | one total of `legislative_texts` (the levies on revenue, the net spending of the general budget, the tax revenue), as published, the sum of its lines and a mark when they differ by more than 1 euro, for one year and one text | 2013 to 2025 |
| `revenue_vote_execution` | the amount, in euros, of one revenue line in the initial finance law and in the execution of one year, and their gap; a line has no gap, with a reason, when its voted amount is not a forecast or its total does not equal its lines | 2013 to 2025 |
| `revenue_sections_vote_execution` | the amount, in euros, of one section or category total of the revenue of the State, voted and collected net of the refunds and tax reliefs of the State, for one year, and their gap; line 18 (the refunds of State taxes), the tax total and the parts of the fonds de concours have no gap, with a reason | 2024 |
| `budget_balance_years` | the budget balance of the State (`Solde budgétaire`), in euros, in the initial finance law and in the execution of one year, and their gap | 2013 to 2025 |
| `budget_balance_months` | the budget balance of the State, in euros, for one month, as the total from January and as the flow of the month | 2013 to 2026 (the months up to the last one that a person pinned) |
| `state_budget_three_way` | what the State had (net revenue minus the levies on revenue, plus the fonds de concours), the net spending of the initial finance law and the net spending of the execution, in euros, for one year; a total that differs from its lines keeps its published value, with a mark and the sum of its lines | 2013 to 2025 |
| `budget_flows` | one flow of the budget général, in euros, for one executed year: from an inflow (the taxes, the non-tax revenue, the fonds de concours, the deficit, a balance above zero of the special accounts or the annex budgets) to the budget général, or from it to a mission family, a levy on revenue or a balance below zero; the refunds of State taxes are on neither side and the refunds of local taxes are spending in every year; a year that does not balance within 5 million euros, or that lacks a line, has one row with no flow and a reason | 2013 to 2025 |
| `spending_voted_executed` | the payment credits, in euros, that the initial finance law voted and that the State executed, for one year, budget part, programme and title group, with their gap and the reason of a missing gap; for the latest years, also the steps from the vote to the credits opened | 2010 to 2025; the steps and the credits opened 2023 to 2025 |
| `spending_voted_executed_programme` | the same amounts for one year, budget part and programme, all title groups together | 2010 to 2025; the steps and the credits opened 2023 to 2025 |
| `staff_voted_executed` | the staff, in full-time equivalents worked (ETPT), that the initial finance law voted and that the State used, for one year, budget part and programme, with their gap and the reason of a missing gap | 2011 to 2025: both figures 2017 to 2023; voted alone 2011 to 2016; executed alone 2024 and 2025 |
| `general_government` | the deficit (net lending) and the Maastricht debt of general government, of its sub-sectors (central government, local government, social security funds) and of the State and the ODAC, the two parts of central government, in euros and in per cent of GDP, and the net debt of general government in euros, for one year, indicator, sector, unit and source; one producer for each value (the deficit of general government and the debt of the years after the Insee series: AMECO; the rest: Insee) | 1978 to 2028 (2026 to 2028 are forecasts of the deficit and the debt of general government; the net debt 1995 to 2025) |
| `state_balance_totals` | the total of the assets, of the liabilities and the net position of the balance sheet of the State, in euros, at the end of one year | 2006 to 2024 |
| `state_negotiable_debt` | the negotiable debt of the State, in euros, at the end of one month | January 2009 to the last month that a person pinned |
| `state_debt_interest` | the payment credits, in euros, executed in one year on the programme « Charge de la dette et trésorerie de l’État » (117) | 2010 to 2025 |
| `long_term_rate_monthly` | the long-term interest rate of France, in per cent a year, for one month | January 2006 to the last month that a person pinned |

Accounting world of each table, because a figure of one world does not compare with a figure of
another without a bridge (for example, the budget balance of the State is not the deficit of general
government): `state_budget_lines`, `state_revenue_lines`, `state_employment` (jobs, not euros),
`nomenclature`, `state_monthly` and `legislative_texts` follow the budget accounting of the finance
laws, as do the tables of `finance` that read them (`legislative_totals_check`,
`revenue_vote_execution`, `revenue_sections_vote_execution`, `budget_balance_years`,
`budget_balance_months`, `state_budget_three_way`, `budget_flows`, `spending_voted_executed`,
`spending_voted_executed_programme`, `staff_voted_executed`, this one in jobs and not in euros,
and `state_debt_interest`); `state_balance_sheet` and `state_balance_totals` follow the general
accounting of the State, on an accrual basis;
`macro_fr`, `fiscal_commitments`, `budget_growth_forecasts`, `commitment_deviations`,
`debt_arithmetic` and `general_government` follow the
national accounts (general government and its sub-sectors, GDP), except the two monthly series of
`macro_fr`, which are financial series: the negotiable debt of the State (Agence France Trésor) and
the yield of long-term government bonds; `state_negotiable_debt` and `long_term_rate_monthly` are
those two series, each in its own table. `highlights` holds both worlds: its rule 3 compares
figures of the national accounts, and its other rules amounts of the budget accounting.

A stage does not hold every budget part in each of its years. Before you use the figures, read the
page [Coverage and quality](https://public-money-fr.readthedocs.io/en/latest/_generated/coverage.html):
it gives the rows of each year, stage and budget part, says why an empty cell is empty, and
lists the traps and the changes made by the project for each source.

The executed credits and staff of 2021 and 2022 come from workbooks that a person downloads by
hand; the page Coverage and quality gives their files and the changes made to them.

Built on `main`:

- Commands (`core/cli.py`): `fetch`, `extract`, `build`, `validate` and `publish`, `nomenclature-page`, which
  writes the page Programme and mission changes, and `coverage`, which writes the committed row
  counts of the State budget tables by year (`docs/coverage/`, shown on the page Coverage and
  quality) or checks them; their help and their exit codes are on the page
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
credits of the general budget that the finance law voted and that the State spent, in euros. It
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
dataset card gives a query with DuckDB, and how to read a fixed version of a table.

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
