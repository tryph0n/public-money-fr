# Common rules of the three tests

Project 2, public finances, asks three questions about the budget of the French State, one for each
test. This page gives the rules that the three tests share, with the reason of each. They are
written once, here, because two pages of the site that set their own rule for one figure can give
two values for one fact.

| Test | Question | What it compares | Method |
| --- | --- | --- | --- |
| 1 | Does the execution follow the vote? | the voted budget and its execution, for the spending, the revenue and the staff | [Test 1: vote and execution](test_1_vote_and_execution.md) |
| 2 | Is the voted budget consistent with the public finances? | the voted budget and rules A, B and C | [Test 2: the voted budget](test_2_voted_budget.md) |
| 3 | Is the execution consistent with the public finances? | the outturn and rules A, B and C | [Test 3: the execution](test_3_execution.md) |

The page [Highlights](highlights_rules.md) gives the thresholds of the list of the gaps that its
rules select, and the page [Wording rules](wording_rules.md) the words that the site uses and does
not use.

## Which rule serves which test

Tests 2 and 3 use the same three rules, so that the voted budget and its execution are compared with
the same references. The tests differ only in the figure that they compare. A pair with no input is
« non calculable », and the site shows it as such with its reason.

| Rule | Question | Test 2, the voted budget | Test 3, the execution |
| --- | --- | --- | --- |
| A, commitments | Is the balance, or the debt, the one that the State planned? | balance: calculable from the finance law for 2014; debt: « non calculable » | balance and debt: calculable |
| B, arithmetic of the debt | Is the primary balance high enough to keep the debt ratio stable? | « non calculable » | calculable |
| C, growth forecasts | Was the forecast of the budget close to what happened? | calculable | calculable, the same figures as in test 2 |

The inputs of each pair and the reason of each « non calculable » are in the table of the page of
the test.

(accounting-worlds)=
## Three accounting worlds, never in one chart

The public accounts use three accounting systems, here called worlds. One chart holds the figures
of one world only, and its title or its source line names that world.

| World | Name on the site | Rule of the world | Tables |
| --- | --- | --- | --- |
| Budget accounting of the State | « comptabilité budgétaire de l’État » | what the State cashes and pays in the year, and the jobs of the year in ETPT (full-time equivalent worked over the year) | `state_budget_lines`, `state_revenue_lines`, `state_employment`, `state_monthly`, `legislative_texts` |
| General accounting of the State | « comptabilité générale de l’État » | what the State earns, owes and owns, whatever the date of payment | `state_balance_sheet` |
| National accounts | « comptabilité nationale », with « administrations publiques » for the balance and the debt | the whole economy, here general government: the State, its agencies, the local authorities and social security, with the definitions of the European Union | `macro_fr`, `fiscal_commitments`, `budget_growth_forecasts` |

The first two are the two sets of accounts of article 27 of the organic law on finance laws
(LOLF): *"L'Etat tient une comptabilité des recettes et des dépenses budgétaires et une
comptabilité générale de l'ensemble de ses opérations."* ([version quoted](#version-of-the-lolf)).

Reason: one word has a different value in each world. The balance of 2024 is an example:

| World | Balance of 2024, billion euros | Table and row |
| --- | --- | --- |
| Budget accounting of the State | −155.9 | `legislative_texts`, 2024, `Exécution`, `Solde budgétaire` |
| General accounting of the State | −123.7 | `state_balance_sheet`, 2024, `income_statement`, `SOLDE DES OPÉRATIONS DE L'EXERCICE (XVI - XII)` |
| National accounts, general government | −169.1 | `macro_fr`, 2024, `net_lending`, sector `S13`, unit `eur`, source `ameco-net-lending` |

The three figures are right, and their differences measure no saving and no overspending. So a page
never subtracts a figure of one world from a figure of another, and does not use one to check the
other. A page that needs two worlds shows two charts, and names the world of each.

### The two series in no world

Two series of `macro_fr` belong to none of the three worlds. The site gives each its own chart and
its own name:

| Series | What it is | Name on the site |
| --- | --- | --- |
| `state_debt` | the negotiable securities that the State issued and has not repaid, at the end of each month; for the securities indexed to inflation, the amount includes the rise of the capital accrued so far; the budget documents call this amount « valeur actualisée » (Agence France Trésor) | « dette négociable de l’État » |
| `long_term_rate` | the monthly market rate of the long-term bonds of the French State (Maastricht criterion, Eurostat) | « taux de marché à long terme » |

Reason: each has a near neighbour in a world, and a reader takes one for the other. At the end of
2024 the negotiable debt is 2,601.6 billion euros (`macro_fr`, December 2024, `state_debt`), the
financial debts of the balance sheet are 2,648.4 (`state_balance_sheet`, 2024, section
`liabilities`, `Total dettes financières`) and the debt of general government is 3,306.1
(`macro_fr`, 2024, `gross_debt`, `S13`, `eur`, source `insee-debt-sector`). In the same way, the
market rate is the price of a new loan, not the rate that is paid on the whole debt, which is the
`r` of [rule B](test_3_execution.md#rule-b-the-arithmetic-of-the-debt).

(signs)=
## Signs

Each gap is what happened minus what was voted or planned (for rule A of test 2, what was voted
minus what was planned), so a positive gap means "more than voted or planned", with one exception in
the table below, the levies on revenue. The site keeps the sign of the tables, because a figure with
a changed sign cannot be found again in the download. A percentage divides the gap by the voted
amount without its sign, so it always has the sign of the gap.

| Figure | Positive | Negative |
| --- | --- | --- |
| Balance (`net_lending`, `primary_balance`, `Solde budgétaire`) | surplus | deficit |
| Debt (`gross_debt`, `state_debt`) | always positive | |
| Test 1: `gap_eur`, `gap_pct` | more spent, collected or employed than voted | less |
| Test 1, levies on revenue in `state_revenue_lines`, which holds them as negative amounts | less passed on than voted | [more passed on than voted](test_1_vote_and_execution.md#revenue) |
| Rule A, balance | a smaller deficit, or a larger surplus, than planned | a larger deficit than planned |
| Rule A, debt | more debt than planned | less debt than planned |
| Rule B: `pb - pb*` | the primary balance is above the one that keeps the debt ratio stable | it is below |
| Rule C: `growth_gap` and the revenue gap | more growth or revenue than forecast | less |
| Flow chart | every flow, the deficit included | none |

The same sign can thus describe opposite facts: a gap of +1 point is a smaller deficit for the
balance and a larger debt for the debt. So each chart says in words what its positive side means.

(non-calculable)=
## Missing values

- A figure whose input is missing is « non calculable », and the site gives the reason. A missing
  amount is not zero: a gap computed with a zero in its place would show a cut or an increase that
  did not take place.
- A percentage of a voted amount of zero is « non calculable » too, because a division by zero has
  no result. The gap in euros stays, because it has one.
- A total stays calculable when one of its programmes is in one stage only, because it adds all the
  rows of each stage. The site names that programme next to the total
  ([totals](test_1_vote_and_execution.md#totals)).
- A chart shows a missing year as an empty place with its reason, never as a bar of height zero and
  never as a line that joins the years on each side.

## Euros of each year

The amounts in euros are the euros of their year. No table and no page corrects them for inflation, so a
part of the difference between two years can come from prices.

## Origin of each limit

Each limit that a page states says where it comes from:

- A limit of the source, an error or a gap, names the producer and the file. Example: "The voted
  amounts of 2015 lack the annex budgets, because the file of the finance law for 2016 of the
  Direction du budget (`LFI2016-T2_HT2-BA-Programme.csv`) has no 2015 column."
- A limit that the project chose says so, with its reason. Example: "The project compares the
  spending in payment credits (CP), not in commitment credits (AE), because the balance of the year
  counts the payments."
- When the project treats a limit of the source in its own way, the page gives both. Example: "In
  the file `textes législatifs open data_2013-2023.csv` of the DGFiP, the total of the net spending
  executed in 2021 is not the sum of its lines. The project shows the published total with a mark,
  next to the sum of its lines, because it corrects no published value."

Reason: the reader must know who can fix a limit. Only the producer can correct its file, and a
choice of the project can be discussed in the repository.

## No government on the charts

No chart of the three tests names a government or marks its dates. Reason: a band of dates behind
the gaps reads as a ranking of the governments, and the tests do not measure that. One
government can prepare a budget that another one executes, and a gap also has causes that no
government decides, for example the growth of the year. Showing the governments as neutral date bands
is an open option ([issue 322](https://github.com/tryph0n/public-money-fr/issues/322)).

(version-of-the-lolf)=
## Version of the LOLF

The LOLF is the organic law n° 2001-692 of 1 August 2001 on finance laws. The pages of the tests and
the [State budget model](state_budget_model.md) quote its French text from the
[page of the Senate](https://www.senat.fr/reglement/pouvoirs_publics75.html), which gives the
version after the organic law n° 2013-906 of 11 October 2013.

The organic law n° 2021-1836 of 28 December 2021 changed the LOLF for the finance laws from 2023. It
leaves each sentence quoted from the page of the Senate as it was. This was checked in the two texts
that the Assemblée nationale adopted,
[n° 647](https://www.assemblee-nationale.fr/dyn/15/textes/l15t0647_texte-adopte-seance.pdf) at the
first reading, for the articles that the Senate adopted unchanged, and
[n° 694](https://www.assemblee-nationale.fr/dyn/15/textes/l15t0694_texte-adopte-seance.pdf) for the
others. The Conseil constitutionnel then struck out only words about article 26
([decision n° 2021-831 DC](https://www.conseil-constitutionnel.fr/decision/2021/2021831DC.htm)).

Two articles that the page [Highlights](highlights_rules.md) uses did change or are new in 2021:
article 15, II, on the credits carried over, and article 62, on the deviations of the balance. That
page cites them from text n° 694.

The organic law n° 2024-1177 of 13 December 2024 then changed article 2 only, which these pages do
not quote ([decision n° 2024-873
DC](https://www.conseil-constitutionnel.fr/decision/2024/2024873DC.htm)).

(data-of-the-examples)=
## Data of the worked examples

Each formula has a worked example that a reader can compute again by hand. Its numbers come from
the tables published on 25 December 2026, or from a document with its page:

- [public-money-core](https://huggingface.co/datasets/sam-bot/public-money-core/tree/54be4698515e59d3151d1f177b6e56f09c4710ca),
  revision `54be4698515e59d3151d1f177b6e56f09c4710ca`;
- [public-money-finance](https://huggingface.co/datasets/sam-bot/public-money-finance/tree/e75decfafb9106dbdf3a999bee664fbd0616752e),
  revision `e75decfafb9106dbdf3a999bee664fbd0616752e`, for `budget_growth_forecasts`.

The revision of `public-money-core` does not hold the rows `finance_law` of `fiscal_commitments`,
which the project added after that publish. [Test 2](test_2_voted_budget.md) uses one of them, and
gives the document and its page for it.

A later publish can change a number, because the producers revise past years. The revision keeps
the example computable: DuckDB and polars read
`hf://datasets/sam-bot/public-money-core@<revision>/data/<table>.parquet`.

A gap is computed on the values of the tables and rounded at the end, so a gap of rounded figures
can differ by one in the last digit. The columns of each table are in the
[data dictionary](_generated/data_dictionary.md).
