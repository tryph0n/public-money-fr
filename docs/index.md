# public-money-fr

public-money-fr is a reproducible pipeline for open data on French public finances. Its commands
fetch the files of public sources and pin them, build tables from them, check the tables and
publish them as datasets on Hugging Face, with a card that names the producer and the licence of
each input.

```{include} ../README.md
:start-after: <!-- docs/index.md includes from here -->
:end-before: <!-- docs/index.md includes up to here -->
```

Where to start:

- To reuse the data: the [data catalogue](catalogue.md) gives the producer, licence and date of
  last update of each source, and [Licences and attributions](_generated/licences.md) gives what
  each licence asks of a reuser. The datasets, on Hugging Face in the `sam-bot` namespace, get at
  each publish the tables that `build` writes:
  [public-money-core](https://huggingface.co/datasets/sam-bot/public-money-core) the tables
  of the French State budget and accounts (the budget lines, the revenue lines, the staff of each
  programme, the nomenclature of the programmes, the balance sheet of the State, the budget
  situation of the State month by month and the totals of each year by legislative text), the
  macro-economic series of France (general government and its sub-sectors, GDP, the negotiable
  debt of the State and the long-term interest rate), the targets of the stability programmes, of
  the medium-term plan and its progress reports, and of the programming laws, and the voted balance
  of the finance laws; the dataset of project 2,
  [public-money-finance](https://huggingface.co/datasets/sam-bot/public-money-finance), the tables
  that the site shows, which the page [Public finance](public_finance.md) lists. The page of each
  dataset shows its card, whose section Tables lists the tables of its last publish, a viewer of its
  tables, and how to read them with DuckDB and pandas. The
  [data dictionary](_generated/data_dictionary.md) gives the columns of each table, and the page
  [Methods](methods.md) how each table is read from the files of its sources. The
  [common rules of the three tests](tests_common_rules.md) of project 2 say how its figures compare
  the vote, the execution and the state of the public finances, with one page for each test:
  [vote and execution](test_1_vote_and_execution.md), [the voted budget](test_2_voted_budget.md) and
  [the execution](test_3_execution.md). The page [Highlights](highlights_rules.md) gives the
  thresholds of the list of the gaps that its rules select, and the page
  [Wording rules](wording_rules.md) the words of the site, and the page
  [Site design](site_design.md) its names, colours, text, charts and tables. The page
  [Coverage and quality](_generated/coverage.md) shows which years, stages and budget parts the
  State budget tables hold, why the other cells are empty, and the traps of each source. The
  [State budget model](state_budget_model.md) gives the rules that turn the budget files into
  the budget lines and the nomenclature, and the stages of the staff table. The page
  [Programme and mission changes](nomenclature_changes.md) lists the
  changes of the programmes and missions from one year to the next, and the pages
  [Revenue sources](revenue_sources.md) and [Staff sources](staff_sources.md) give the file of each
  year and stage of the revenue and staff tables, or why there is none.
- To understand project 2, public finance: the page [Public finance](public_finance.md) gives its
  question, its three tests, its pages on the site and its tables.
- To reproduce the data: [Getting started](getting_started.md).
- To understand why the pipeline is built as it is: [Pipeline design](pipeline_design.md). To see all
  the diagrams of the project on one page: [Diagrams](diagrams.md).
- To contribute: the
  [contributing guide](https://github.com/tryph0n/public-money-fr/blob/main/CONTRIBUTING.md). To
  add the values of a document that exist only in its text, such as a PDF file or a law:
  [Type the rows of a pinned document](typed_rows.md).
- To maintain the monthly refresh: [After a "Data refresh failed" issue or a "Pinned source
  changed upstream" issue](refresh_failed.md),
  [Turn the monthly schedule on again](enable_schedule.md) and the reference of the
  [monthly refresh](develop.md#monthly-refresh).
- To visit the site: <https://tryph0n.github.io/public-money-fr/>. Its pages are in French. They
  show the data of project 2; the pages of the security and election projects show no data yet.

Links of the project:

- Source code: <https://github.com/tryph0n/public-money-fr>.
- On GitHub: [CONTRIBUTING.md](https://github.com/tryph0n/public-money-fr/blob/main/CONTRIBUTING.md),
  [SECURITY.md](https://github.com/tryph0n/public-money-fr/blob/main/SECURITY.md) and
  [LICENSE](https://github.com/tryph0n/public-money-fr/blob/main/LICENSE).

```{toctree}
:hidden:
:caption: Getting started

getting_started
```

```{toctree}
:hidden:
:caption: How-to guides

add_source
refresh_failed
enable_schedule
extract_rows
typed_rows
project_table
Report a data error <https://github.com/tryph0n/public-money-fr/issues/new?template=data-error.yml>
```

```{toctree}
:hidden:
:caption: Explanation

methods
state_budget_model
tests_common_rules
test_1_vote_and_execution
test_2_voted_budget
test_3_execution
highlights_rules
wording_rules
site_design
import_boundary
pipeline_design
diagrams
```

```{toctree}
:hidden:
:caption: Projects

public_finance
```

```{toctree}
:hidden:
:caption: Reference

catalogue
tables
_generated/data_dictionary
_generated/coverage
_generated/cli
nomenclature_changes
develop
revenue_sources
staff_sources
api/index
```

```{toctree}
:hidden:
:caption: Project links

Contributing guide <https://github.com/tryph0n/public-money-fr/blob/main/CONTRIBUTING.md>
Security policy <https://github.com/tryph0n/public-money-fr/blob/main/SECURITY.md>
_generated/licences
Roadmap <https://github.com/tryph0n/public-money-fr/milestones>
```
