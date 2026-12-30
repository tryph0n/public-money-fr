# Test 1: vote and execution

Test 1 asks whether the execution of the budget follows the vote. It compares what Parliament
voted in the initial finance law with what the State did, for the spending, the revenue and the
staff. The signs, the missing values and the worlds are in the
[common rules](tests_common_rules.md).

Every figure of this page is in one world, the budget accounting of the State:

| Chart of the site | Tables | Unit |
| --- | --- | --- |
| Spending, voted and executed | `state_budget_lines` | euros, payment credits (CP) |
| Path from the voted to the opened credits | `state_budget_lines` | euros, payment credits (CP) |
| Revenue, voted and collected | `legislative_texts`, and `state_revenue_lines` for the sections of 2024 | euros |
| Staff, voted and executed | `state_employment` | ETPT, full-time equivalent worked over the year |
| Flows from the revenue to the missions | `legislative_texts`, `state_budget_lines` and `nomenclature` | euros, cash |

## Spending

For each year, programme and title group:

```text
gap_eur = executed - voted
gap_pct = gap_eur / |voted| × 100
```

- `|voted|` is the voted amount without its sign. Every comparison of this page divides by it,
  because the tables hold some amounts as negative (the [levies on revenue](#revenue)): so the two
  columns of a row always have the same sign.
- `voted` and `executed` are the stages of `state_budget_lines` with these names, with
  `credit_type` `CP`. CP are the payments of the year. Commitment credits (AE) can cover several
  years, so their gap does not say what the year cost.
- `voted` is the initial finance law. The amending laws of the year are not in it, because the test
  compares with the first vote of the year. They are a step of the
  [path](#path-from-the-voted-to-the-opened-credits).
- The grain is the programme, because *"Les crédits sont spécialisés par programme ou par
  dotation"* (LOLF, article 7, II, [version quoted](tests_common_rules.md#version-of-the-lolf)): the
  money of one programme cannot pay for another without a formal act.
- The title group separates the staff costs (`T2`) from the other titles (`other`). An amount with
  no title in the file is `unsplit`: a programme with an `unsplit` amount is compared on its total
  only.
- `gap_eur` and `gap_pct` of a programme, or of one of its title groups, are « non calculable » when
  `voted` or `executed` has no row, and `gap_pct` also when `voted` is zero
  ([missing values](tests_common_rules.md#missing-values)). A mission, a budget part and a year
  follow the rule of the [totals](#totals).

Example: programme 176, « Police nationale », in 2024 (`state_budget_lines`, year 2024, programme
176, `CP`, source `plrg-2024-execution`):

| Title group | `voted`, euros | `executed`, euros | `gap_eur` | `gap_pct` |
| --- | --- | --- | --- | --- |
| `T2` | 11,205,346,827.00 | 11,528,797,142.60 | +323,450,315.60 | +2.9 % |
| `other` | 1,727,378,298.00 | 1,914,442,984.51 | +187,064,686.51 | +10.8 % |
| Both | 12,932,725,125.00 | 13,443,240,127.11 | +510,515,002.11 | +3.9 % |

For both groups: 13,443,240,127.11 − 12,932,725,125.00 = 510,515,002.11, and 510,515,002.11 /
12,932,725,125.00 = 0.0395, so +3.9 %. The programme spent more than the initial vote.

(path-from-the-voted-to-the-opened-credits)=
### Path from the voted to the opened credits

A gap does not mean that the State spent without a right to do so: laws, decrees and orders change
the credits during the year. From 2023, the site shows this path next to the gap:

```text
opened = voted + amending_laws + carried_over + regulatory_moves
         + funds_attached + asymmetric_fungibility
```

The example of programme 176 in 2024, both title groups (same table and source, one row for each
stage and title group):

| Stage | Euros |
| --- | --- |
| `voted` | 12,932,725,125.00 |
| `amending_laws` | +309,129,995.00 |
| `carried_over` | +71,683,441.00 |
| `regulatory_moves` | +36,785,111.00 |
| `funds_attached` | +111,859,439.29 |
| `asymmetric_fungibility` | 0.00 (−34,536,803.00 in `T2`, +34,536,803.00 in `other`) |
| `opened` | 13,462,183,111.29 |

The executed 13,443,240,127.11 euros are below the opened credits. The definition of each stage is
in the [State budget model](state_budget_model.md#0-grain-and-columns). The stages of a programme add
up to `opened` within one euro, except in 2023 for programmes 200 and 833, whose voted amount is
rounded to the million euros in the source of `opened` (differences of 417,135 and 246,721 euros).

The path starts in 2023, a limit of the source: for 2010 to 2022 the execution files of the
Direction du budget give the credits used only, and the files of the DGFiP give the changes of the
year from 2023.

One stage needs a sentence on the site. `executed` holds the spending that the fonds de concours
and the attributions de produits pay (money given to the State for a set use, or paid for a service
of the State), and `voted` does not, because the finance law gives
them apart. So a part of the gap of some programmes is money that came with its own revenue:
programme 203, « Infrastructures et services de transports », has in 2024 a gap of 4,217.9 million
euros between 4,381.0 voted and 8,598.9 executed, with 4,562.8 of `funds_attached`.

(totals)=
### Totals

A total is a mission, a budget part, a year, or a programme over its title groups. It is the sum of
all the rows that each stage holds, also when a programme or a title group has a row in one stage
only:

```text
gap_eur of a total = sum of its executed rows - sum of its voted rows
```

- **Reason.** A programme that a later law opened was not in the first vote, so its spending is a
  part of the distance between the vote and the execution. A total without it would hide that part.
- **The gap of the programme itself stays « non calculable »**, because it has no first vote to
  compare with.
- **The site names these programmes next to the total**, with their amount: those that have a row in
  one stage only, and those whose voted amount is zero and whose executed amount is not. The reader
  then sees which part of the gap had no first vote. The list « Écarts marquants » gives the
  programmes with no first vote that spent more than 100 million euros in a year
  ([rule 5 of the highlights](highlights_rules.md#rule-5-programmes-with-no-credits-in-the-voted-budget)).

Example: the budget général in 2020, `CP`.

| Programmes | `voted`, euros | `executed`, euros | `gap_eur` | `gap_pct` |
| --- | --- | --- | --- | --- |
| With both stages | 478,344,751,829.00 | 498,781,666,473.04 | +20,436,914,644.04 | +4.3 % |
| 336, 356, 357, 358 and 360 | no row | 41,917,503,578.28 | « non calculable » | « non calculable » |
| 351, 551 and 552 | 190,000,000.00 | no row | « non calculable » | « non calculable » |
| Total | 478,534,751,829.00 | 540,699,170,051.32 | +62,164,418,222.32 | +13.0 % |

The State reads the year in the same way. The settlement bill for 2020 gives +46.0 billion euros for
the net spending of the budget général, from 343.7 in the initial finance law to 389.7 executed
([bill n° 4090](https://www.assemblee-nationale.fr/15/pdf/projets/pl4090.pdf), p. 74 of the PDF
file). This gap holds the 41.8 billion of the mission « Plan d’urgence face à la crise sanitaire »
(programmes 356, 357, 358 and 360), which the initial law did not have. Two differences of scope
explain why its figures are not those of the example:

- The bill leaves out the refunds (programmes 200 and 201). Without them the table gives the same
  389.7 billion executed, and 337.7 voted.
- The bill adds the forecast of the fonds de concours to the voted amount, and `voted` does not have
  it. This is the difference of 6.0 billion between 343.7 and 337.7
  ([report n° 4195](https://www.assemblee-nationale.fr/15/pdf/rapports/r4195.pdf), p. 31).

A programme of the budget général with a vote and no execution is a real case, not a hole in the
data. In 2020, 551 and 552 hold provisions that go to other programmes during the year, and 351
spent nothing. Programme 337, « Conduite et pilotage des politiques du logement et de l’habitat
durable », is another one: in 2017 its vote is 780,741,065.00 euros, and a decree moved all of it to
programme 217 during the year, as in the four years before
([Cour des comptes, budget execution of 2017](https://www.ccomptes.fr/sites/default/files/2018-05/NEB-2017-Egalite-territoires-logement.pdf),
p. 45 and note 109). Programme 217 then has 2,269,350,641.00 voted and 3,022,826,085.00 executed.
The two sides cancel in the total of the budget général. They do not cancel in the total of a
mission, because the two programmes are in two missions.

The execution files of 2016 to 2022 give no row for a programme of the budget général that has a
voted amount above zero and spent nothing. The files before and after give 0 for it. So the gap of
programme 337 is −100.0 % in 2015 and « non calculable » in 2016 and 2017 for the same fact.

A missing row that is a hole of the source is another matter, and the site computes no gap with it.
The two next sections give these cases.

(budget-parts-of-each-year)=
### Budget parts of each year

A total names the budget parts that it covers, and compares only the parts that both stages hold in
that year. Reason: a total over a part that a year lacks reads as a cut. The rule differs from the
one of a programme with one stage, because the money of the part was voted and spent, and the source
lacks one of the two amounts.

| Stage | Budget général (`BG`) | Loan accounts (`CCF`) | Special accounts (`CAS`) | Annex budgets (`BA`) |
| --- | --- | --- | --- | --- |
| `voted` | 2010 to 2025, [2010 in part](#the-budget-general-of-2010) | 2010 to 2025 | 2010 to 2025, except 2015 | 2010 to 2025, except 2015 |
| `executed` | 2010 to 2025 | 2010 to 2025 | 2010 to 2025 | 2017 to 2025 |
| the five stages of the path, and `opened` | 2023 to 2025 | 2023 to 2025 | 2023 to 2025 | 2023 to 2025, without `carried_over` and `funds_attached` |

So the gaps of the budget général, alone or with the loan accounts, run from 2011 to 2025 without
a hole. Those of the loan accounts alone start in 2010. The reason of each empty cell is on the page
[Coverage and quality](_generated/coverage.md) and in the section
[Voted 2010, 2015 and 2023](state_budget_model.md#voted-2010-2015-and-2023) of the State budget
model.

(the-budget-general-of-2010)=
### The budget général of 2010

The gap of the budget général of 2010 is « non calculable » at each level: programme, mission and
total. The site shows the two amounts with this reason. The source has no file of the finance law
for 2010, so the voted amounts come from the column of the year before in the file of the law for
2011. This column is not the vote of 2010 as Parliament passed it:

- **It uses the programmes of 2011**, and the executed amounts those of 2010. Example: programme
  175, « Patrimoines ». The law for 2010 gives it 1,249,040,209 euros
  ([text adopted n° 383](https://www.assemblee-nationale.fr/13/pdf/ta/ta0383.pdf), état B, p. 225 of
  the PDF file), the table 855,912,013.00. The executed amount is 1,300,191,615.00, so the gap would
  be +51.9 % with the table, and it is +4.1 % with the law.
- **It leaves out the mission « Plan de relance de l’économie »**, 4,102,000,000 euros, which the
  law for 2011 does not have. The law for 2010 gives 379,420,937,490 euros in total and the table
  375,318,937,490.00: the difference is this mission.

The limit comes from the source. The Direction du budget publishes no dataset of the finance law
for 2010, and its dataset of the law for 2011 (`loi-de-finances-intiale-2011-budget-general`,
columns `aelf_2010` and `cplf_n1`) gives the amounts of 2010 in the programmes of 2011. To compute
no gap at all is a choice of the project: most programmes have the amount of the law, but the file
does not say which ones, and a total of both kinds is not the vote.

Programmes 722 and 723 of the special accounts are « non calculable » in 2010 for the first reason:
the table gives the voted amount of both on programme 723. The gaps of the other special accounts,
of the loan accounts and of their totals are calculable in 2010. The budget général becomes
calculable when the table holds the amounts of état B of the law for 2010.

## Revenue

The same two formulas compare the voted revenue, which is a forecast, with the collected revenue:

```text
gap_eur = collected - voted
gap_pct = gap_eur / |voted| × 100
```

Both amounts must be of the same concept: the same line, the same place in the hierarchy, and both
net of the refunds and tax reliefs of the State. Two tables give such pairs, and a pair never takes
one amount from each:

| Table | Voted | Collected | Years |
| --- | --- | --- | --- |
| `legislative_texts`: five taxes, their total, the non-tax revenue, the net total | `LFI` | `Exécution` | 2013 to 2025 |
| `state_revenue_lines`: the sections (`hierarchy_level` 3) and the totals of the categories (level 4) | stage `voted` | stage `collected` | 2024 only, because no file of another year gives a collected amount that its notice says is net ([Revenue sources](revenue_sources.md)) |

Example: the corporate tax in 2024. The two tables give it with two scopes:

| Pair | Voted, euros | Collected, euros | `gap_eur` | `gap_pct` |
| --- | --- | --- | --- | --- |
| `state_revenue_lines`, level 3, `line_code` 13, `Impôt sur les sociétés (total)` | 74,129,445,041.00 | 59,399,055,048.61 | −14,730,389,992.39 | −19.9 % |
| `legislative_texts`, `Impôt sur les sociétés` | 72,046,845,041.00 | 57,420,121,750.89 | −14,626,723,290.11 | −20.3 % |

The first pair is section 13 of the file, with its three lines: 1301, the tax itself; 1302,
`Contribution sociale sur les bénéfices des sociétés`; 1303, the contribution that the Caisse des
dépôts et consignations pays in place of the tax. The second pair is line 1301 alone. Both are
right. A gap from the voted amount of the second to the collected amount of the first gives
−17.6 %, which has no meaning, because the two amounts do not cover the same lines.

The levies on revenue have a sign of their own. `state_revenue_lines` holds them as negative amounts
(sections 31 and 32 and their total), because they reduce the revenue. So a negative gap means that
the State passed on more than voted. In 2024 their total is −66,667,449,534.00 voted and
−67,733,238,791.80 collected: `gap_eur` is −1,065,789,257.80 and `gap_pct` −1.6 %.
`legislative_texts` holds the same levies as positive amounts, and there the same fact is a gap of
+1.6 %.

Five limits come from the source, the files of the DGFiP, and the site says so where they apply:

- A line below a section (levels 0 to 2), such as line 1301, has no gap in `state_revenue_lines`: it
  is « non calculable ». The file of 2024 gives a voted amount for these lines, but 0 as the net
  collected amount of each of them, while their sections are not zero. This 0 is an amount that the
  file does not give, and a gap computed with it would be −100 %.
- The fonds de concours of 2024 are compared on their total (level 4) only, because the file gives
  the voted amount on one row of level 3 and the collected amounts on two others.
- From 2023 the net totals of the budget général are net of the refunds of State taxes only;
  before, they are also net of the refunds of local taxes. A series by year crosses a break between
  2022 and 2023.
- The voted tax revenue of 2024 in `state_revenue_lines` is 7,791,909,018 euros above the finance
  law, because the file gives 0 for its line 18, and labels that line as a second total of section
  17 ([Check of the tax totals](revenue_sources.md#check-of-the-tax-totals)). The site leaves this
  row out of the comparison by section.
- Four totals of `legislative_texts` differ from the sum of their lines. The site shows them with a
  mark ([rule 4 of the highlights](highlights_rules.md#rule-4-totals-that-differ-from-their-lines)).

## Staff

The same two formulas compare the staff of `state_employment`, in ETPT (column `fte`):

```text
gap_etpt = executed - voted
gap_pct  = gap_etpt / |voted| × 100
```

Example: programme 176 in 2023 (`state_employment`, year 2023, programme 176): `voted` 151,019.79
and `executed` 149,687.47, so the gap is −1,332.32 ETPT, or −0.9 %.

- The two stages exist together from 2017 to 2023. For the other years the gap is « non calculable »;
  the page [Staff sources](staff_sources.md) gives the reason of each.
- A total follows the rule of the [totals](#totals) of the spending. In 2017 programme 337 has
  12,288 voted ETPT and no executed value, because its jobs moved to programme 217 (28,681 voted,
  40,682 executed). The gap of the budget général is −32,778 ETPT with all the rows. Without
  programme 337 it would be −20,490, because its jobs would count in the execution and not in the
  vote.
- In 2023 the cell of the executed staff of programme 147, « Politique de la ville », is empty in
  the file of the Direction du budget. Its gap is « non calculable », and the total stays: other
  columns of the row give 0 for the missing value, and the programme has 0.25 executed ETPT in 2022
  and 0.47 in 2024. The site names the programme next to the total, with its 291 voted ETPT.
- The staff of programme 230, « Vie de l'élève », does not compare across 2023. The file counts the
  staff paid on personnel credits (« titre 2 »), and the State paid a part of the staff that
  supports disabled pupils (AESH) on other credits of the same programme: 41,056 ETPT in 2022,
  beside 35,107 in the count
  ([RAP 2023](https://www2.assemblee-nationale.fr/static/16/pdf/RAP2023_BG_Enseignement_scolaire_EC.pdf),
  p. 160). They all moved to personnel credits in 2023 and 2024
  ([answer to written question 10088](https://www.assemblee-nationale.fr/dyn/17/questions/QANR5L17QE10088)),
  with a part of the « assistants d'éducation » (3,065 ETPT in 2023, RAP 2023, p. 153). The
  programme goes from 61,385 executed ETPT in 2022 to 122,023 in 2025. The total of the State goes
  from 1,914,696 to 1,985,329 with it, and from 1,853,311 to 1,863,306 without it. The rise also
  holds created jobs. So the site gives no highest value for the years, and says why.
  A first move of 6,400 ETPT dates from 2018
  ([Senate report](https://www.senat.fr/rap/l17-108-314/l17-108-3141.pdf), p. 23).
- The gap of one year does not have this break: the voted and the executed staff follow the same
  rule. In 2023 the staff moved more slowly than the vote planned, which is a part of the gap of
  programme 230, −6,667 ETPT (RAP 2023, p. 154; the published table gives −6,666, because the RAP
  counts one more transferred job). The euros of the programme do not have it either, because the
  State paid these jobs from the same programme before.
- An ETPT is not a person: one person who works half of the time for the whole year, or full time
  for half of the year, is 0.5 ETPT.
- The figure of a programme is its voted staff, not a ceiling. The finance law fixes the ceilings
  of jobs by ministry and by annex budget (LOLF, article 34), so the site writes « plafond » for
  these only.

## Flow chart from the revenue to the missions

The flow chart shows, for one executed year, where the money of the budget général came from and
where it went. Its rules, each with its reason:

- **One node in the middle.** Every inflow goes to the budget général and every outflow leaves it.
  No line joins a revenue to a mission, because a revenue is not earmarked: *"L'ensemble des
  recettes assurant l'exécution de l'ensemble des dépenses, toutes les recettes et toutes les
  dépenses sont retracées sur un compte unique, intitulé budget général"* (LOLF, article 6).
- **Budget parts.** The chart is about the budget général (`BG`). The special accounts and the
  annex budgets are in it only by their balance, one flow each, because `Solde budgétaire` holds
  them. A balance above zero is an inflow and a balance below zero an outflow.
- **Net of the refunds of State taxes.** The tax revenue is net of the refunds of State taxes, and
  the spending leaves out programme 200, which pays them. Reason: the totals of the source are net
  of them, and a tax that the State gives back pays for no mission. A refund on one side only would
  break the balance.
- **The refunds of local taxes are an outflow in every year** (programme 201, mission family
  `Tax refunds and relief`), because the State bears the local taxes that are refunded, reduced or
  written off. Until 2022 the source deducts them from the tax revenue too. So for 2013 to 2022 the
  chart adds the line `Remboursements et dégrèvements d'impôts locaux` of `legislative_texts` back
  to the taxes: this line equals the executed CP of programme 201, and the chart keeps one rule for
  all its years. For 2022: 323,283.6 + 6,982.2 = 330,265.8 million euros.
- **The levies on revenue** (`PSR au profit des collectivités territoriales`, `PSR au profit de
  l'Union européenne`) are two outflows, because the State collects this money and passes it on.
- **The fonds de concours** (`Fonds de concours et attribution de produits`) are an inflow, because
  the executed spending holds what they pay.
- **The deficit** is `Solde budgétaire` with its sign reversed, one inflow named « déficit
  budgétaire de l’État ». It is not the balance of the budget général with its sign reversed,
  because `Solde budgétaire` also holds the special accounts and the annex budgets. It is not the
  borrowing of the year either: the State also borrows to repay the debt that falls due.

```text
inflows  = taxes + non-tax revenue + fonds de concours + deficit + balances above zero
outflows = executed CP of the missions + levies on revenue + balances below zero
```

Example: 2024, in million euros (`legislative_texts`, `Exécution`; for the missions,
`state_budget_lines`, `BG`, `executed`, `CP`, all programmes but 200):

| Inflow | Amount | Outflow | Amount |
| --- | --- | --- | --- |
| Taxes (`Total recettes fiscales`) | 325,679.3 | Missions | 443,413.3 |
| Non-tax revenue (`Total recettes non fiscales`) | 23,211.6 | Levies on revenue (`Total prélèvements sur recettes`) | 67,733.2 |
| Fonds de concours | 8,309.2 | Special accounts (`Solde des comptes spéciaux`, −2,350.0) | 2,350.0 |
| Annex budgets (`Solde des Budgets annexes`, +366.4) | 366.4 | | |
| Deficit (`Solde budgétaire`, −155,930.0) | 155,930.0 | | |
| Total | 513,496.5 | Total | 513,496.5 |

In the same year the balance of the budget général alone is −153,946.4: 325,679.3 + 23,211.6 +
8,309.2 − 443,413.3 − 67,733.2.

**Tolerance.** A year is shown when its inflows and outflows differ by at most 5 million euros.
Else the site shows no chart for it and gives the gap, because a chart that does not balance shows
money that does not exist. Reason for 5 million:

- The two sides come from two producers, the DGFiP and the Direction du budget, so they are not
  equal to the cent. In the 13 years 2013 to 2025 the largest gaps are 3.07 million (2022) and 1.66
  million (2014), and the others are below 0.02 million. The tolerance keeps these years.
- It still catches a missing flow, with one exception: the mission family `Public transformation and
  civil service` in 2018, its first year (1.8 million). Every other flow that is not zero is at
  least 7.5 million (`Solde des Budgets annexes`, 2021).
- It is about one hundred-thousandth of the total of a year, below the last digit that a chart in
  billion euros shows.

**How the site draws it** (`web/pages/budget_flows.py`, page « Recettes et solde budgétaire »):

- One scale for all the years, so that the reader who changes the year also sees the total change.
  A year at its own scale would fill the same width whatever its total. The limit of this choice:
  with the largest total at 528 billion euros (2023), a flow under about 5 billion on a wide page,
  or 9 billion on a narrow one, is a line of two pixels, thicker than its amount. One pixel would
  fall between two pixels of the screen and lose the contrast of 3:1 of WCAG 2.2 (1.4.11). The
  note under the chart gives the two limits, and the name of each flow gives its amount.
- A mission that spent at least 10 billion euros in at least one year of the table has its own band
  in each year in which it spent something; the band « Autres missions » holds the others. One rule
  for each year apart would make a mission come and go around the limit, and the reader would read a
  cut that did not take place. The table under the chart gives every mission, the ones of that band
  included. The bands have the order of their total over all the years, the same in each year.
- The node has the name of the budget général, but its total is above the net spending that the site
  gives under that name, because the levies and the balances are outflows too. The page says it for
  the last year, and only when these outflows are the whole difference. The older years have no such
  sentence: until 2022 the net spending of the source also leaves out the refunds of local taxes.
- A mission has the latest name of its family, because the names change over the years. The family
  `Tax refunds and relief` is « Remboursements et dégrèvements d’impôts locaux », because the chart
  leaves out the refunds of State taxes that the mission also holds.
