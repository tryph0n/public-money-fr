# Published tables

The tables that `uv run python -m core build` writes, with what one row holds and the years that
each covers. The page follows the branch `main`. The [data dictionary](_generated/data_dictionary.md)
gives the columns and the key of each table, and the page [Coverage and quality](_generated/coverage.md)
the rows of each year for the tables of the State budget.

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
(see [The three questions](https://github.com/tryph0n/public-money-fr#the-three-questions)). The years below are those of that build.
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
[State budget model](state_budget_model.md)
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
| `budget_growth_forecasts` | the growth of real GDP, in per cent, that the budget bill of one year relied on, the growth that happened and their gap, in points of growth | 1999 to 2025 |
| `commitment_deviations` | the balance or the debt of general government that the State planned for one year, in the latest stability programme, programming law, medium-term plan or progress report on that plan dated before 1 October of the year before, against the balance that the initial finance law voted (`test` 2) or the outturn (`test` 3), and the gap in points of GDP; a row with no gap gives its reason | 2002 to 2026: gap with the vote 2014 to 2026, gap with the outturn 2002 to 2025; the growth of net primary expenditure has its plan only (2026) |
| `debt_arithmetic` | the primary balance of general government that would have kept the debt ratio at its level of the year before, the actual primary balance, in per cent of GDP, and their gap, in points of GDP, for one year | 1979 to 2025 |
| `highlights` | one gap of the tables of `finance` that a [fixed rule](highlights_rules.md) selects (a programme over a series of years, a revenue total or line, a published total or a year), with the figures that triggered the rule and the ids of their source files | 2004 to 2025 |
| `legislative_totals_check` | one total of `legislative_texts` (the levies on revenue, the net spending of the general budget, the tax revenue), as published, and, where the source gives its lines, their sum and a mark when the two differ by more than 1 euro, for one year and one text; the source gives no lines for the last amending law | 2013 to 2025 |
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

Accounting world of each table (the page [Common rules of the three tests](tests_common_rules.md#accounting-worlds) defines the three worlds), because a figure of one world does not compare with a figure of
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
page [Coverage and quality](_generated/coverage.md):
it gives the rows of each year, stage and budget part, says why an empty cell is empty, and
lists the traps and the changes made by the project for each source.

The executed credits and staff of 2021 and 2022 come from workbooks that a person downloads by
hand; the page Coverage and quality gives their files and the changes made to them.
