# Public finance

Each year, Parliament votes the budget of the French State. This law says how much the State may
spend in the year, and how much money it expects to collect. At the end of the year, the real amounts
are often different. Project 2 puts the vote and the real amounts side by side for each year, and
compares them with the debt and the deficit of all public bodies. A reader can then see each gap,
and check it in the official files.

This page is the overview of project 2: its question, its tests, its pages on the site and its
tables. The results are on the site, in French.

## The question

How do what successive governments announce, what Parliament votes and what the State spends and
collects compare? And how do they compare with the State's finances at that time?

## The three tests

The project divides this question into three tests. Three words have a fixed meaning in them:

- The **voted budget** is the first budget law of the year. Later changes are not in it.
- The **execution** is what the State spent and collected in the year.
- The **public finances** are the balance and the debt of all public bodies together: the State, its
  agencies, the local authorities and social security. The balance is what they collect minus what
  they spend.

| Test | Question | Method | Pages of the site |
| --- | --- | --- | --- |
| 1 | Does the execution follow the vote? | [Test 1: vote and execution](test_1_vote_and_execution.md) | [« Dépenses »](https://tryph0n.github.io/public-money-fr/depenses.html), [« Recettes et solde budgétaire »](https://tryph0n.github.io/public-money-fr/recettes-et-solde.html) |
| 2 | Is the voted budget consistent with the public finances? | [Test 2: the voted budget](test_2_voted_budget.md) | [« Cohérence du budget voté »](https://tryph0n.github.io/public-money-fr/budget-vote.html) |
| 3 | Is the execution consistent with the public finances? | [Test 3: the execution](test_3_execution.md) | [« Cohérence de l’exécution »](https://tryph0n.github.io/public-money-fr/budget-execute.html) |

Tests 2 and 3 use the same three rules. Rule A compares the balance of all public bodies,
and in test 3 their debt too, with the plans that the State published. Rule B asks if this balance,
without the interest on the debt, is high enough to keep their debt stable as a share of the output
of the country (GDP). Rule C compares the forecasts of the budget with what happened. When a rule has
no figure to compare, the site says so and gives the reason.

The page [Common rules of the three tests](tests_common_rules.md) gives what the tests share: the
signs, the missing values, and the three accounting systems, which the site never puts in one chart.
A test measures a gap. It does not say why the gap exists ([wording rules](wording_rules.md)).

## The other pages of the site

- [« Vue d’ensemble »](https://tryph0n.github.io/public-money-fr/finances-publiques.html) is the
  first page to read. It shows, for each year, what the State had, what the budget law voted and what
  the State spent.
- [« Patrimoine et dettes de l’État »](https://tryph0n.github.io/public-money-fr/ce-que-l-etat-possede-et-doit.html)
  shows the balance sheet of the State, its negotiable debt (the securities that it issued to borrow
  and has not repaid), the cost of the debt in the budget, and the long-term market interest rate,
  which is the price of a new loan.
- [« Toutes les administrations publiques »](https://tryph0n.github.io/public-money-fr/administrations-publiques.html)
  shows the deficit and the debt of all public bodies, and the part of each group of bodies.
- [« Écarts marquants »](https://tryph0n.github.io/public-money-fr/ecarts-marquants.html) lists the
  gaps that fixed rules select. The page [Highlights](highlights_rules.md) gives these rules.

## The tables

Each page reads tables of the dataset
[public-money-finance](https://huggingface.co/datasets/sam-bot/public-money-finance). The project
computes them from the shared tables of the dataset
[public-money-core](https://huggingface.co/datasets/sam-bot/public-money-core), which hold the
figures of the official files. The growth forecasts of `budget_growth_forecasts` are the exception:
they come from the documents of each budget, with no shared table between.

| Page | Tables of `finance` | Shared tables behind them |
| --- | --- | --- |
| « Vue d’ensemble » | `state_budget_three_way`, `budget_balance_years`, `revenue_vote_execution`, `spending_voted_executed_programme` | `legislative_texts`, `state_budget_lines`, `nomenclature` |
| « Dépenses » | `spending_voted_executed`, `spending_voted_executed_programme`, `state_budget_three_way`, `staff_voted_executed` | `state_budget_lines`, `legislative_texts`, `state_employment`, `nomenclature` |
| « Recettes et solde budgétaire » | `revenue_vote_execution`, `revenue_sections_vote_execution`, `budget_balance_years`, `budget_balance_months`, `legislative_totals_check`, `budget_flows` | `legislative_texts`, `state_revenue_lines`, `state_monthly`, `state_budget_lines`, `nomenclature` |
| « Cohérence du budget voté » | `commitment_deviations`, `budget_growth_forecasts` | `fiscal_commitments`, `macro_fr` |
| « Cohérence de l’exécution » | `commitment_deviations`, `debt_arithmetic`, `budget_growth_forecasts` | `fiscal_commitments`, `macro_fr` |
| « Patrimoine et dettes de l’État » | `state_balance_totals`, `state_negotiable_debt`, `state_debt_interest`, `long_term_rate_monthly` | `state_balance_sheet`, `state_budget_lines`, `macro_fr` |
| « Toutes les administrations publiques » | `general_government` | `macro_fr` |
| « Écarts marquants » | `highlights`, `spending_voted_executed_programme` | `legislative_texts`, `state_budget_lines`, `nomenclature`, `fiscal_commitments`, `macro_fr` |

- The [data dictionary](_generated/data_dictionary.md) gives the columns of each table and their
  units.
- The page [Methods](methods.md) says how each table is computed, and the page
  [Coverage and quality](_generated/coverage.md) gives its sources and their faults.
- The page [« À propos des données »](https://tryph0n.github.io/public-money-fr/a-propos-des-donnees.html)
  of the site gives the main limits of the data, in French.
