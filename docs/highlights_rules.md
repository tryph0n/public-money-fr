# Highlights: rules and thresholds

The page « Écarts marquants » of the site lists the largest gaps of project 2. Four rules make the
list, each with a threshold, and nothing else adds an item or removes one. Reason: a list that a
person chooses is an opinion, and a list from fixed rules can be checked and computed again. This
page gives each rule, its threshold with the reason, and the number of items that it gives.

- An item gives the rule, the year, the object (a programme, a revenue line, a total or a year), the
  figures that triggered the rule, and links to the page that shows them and to their sources. It
  has no adjective, and gives no cause, because the rules measure a gap and not why it exists
  ([wording rules](wording_rules.md)).
- "More than" is strict: a figure equal to the threshold gives no item.
- The comparison uses the values of the tables, not the rounded values of the page.
- A figure that is « non calculable » gives no item, because a rule cannot be checked on it.
- The list is in the order of the rules, then from the largest gap to the smallest. The size of the
  gap is the absolute `gap_eur` for rules 1, 2 and 4, and for rule 3 the distance between the largest
  and the smallest of its three figures.

The counts of this page come from the tables of the
[worked examples](tests_common_rules.md#data-of-the-examples). A later publish can change them, and
the thresholds stay.

| Rule | Threshold | Items |
| --- | --- | --- |
| [1, programmes](#rule-1-a-programme-far-from-its-vote-three-years-running) | more than 10 % and more than 100 million euros, in each of three years running | 98 (33 programmes), 2012 to 2025 |
| [2, revenue](#rule-2-revenue-far-from-its-voted-forecast) | total of a year: more than 4 %; line: more than 10 % | 5 totals, 21 lines from 2013 to 2025 and 4 sections of 2024 |
| [3, rules A, B and C](#rule-3-the-three-rules-disagree) | one figure above +0.5 point and one below −0.5 point | 6 years of 24, 2002 to 2025 |
| [4, totals](#rule-4-totals-that-differ-from-their-lines) | more than 1 euro | 4 totals of 77, 2013 to 2025 |

## Rule 1: a programme far from its vote, three years running

A programme is listed for year t when, in each of the years t − 2, t − 1 and t, in payment credits
(CP) and both title groups together ([test 1](test_1_vote_and_execution.md#spending)):

```text
|gap_pct| > 10 %   and   |gap_eur| > 100,000,000 euros
```

The sign can change from one year to the next, because the question is whether the vote describes the
execution. A programme that stays above the thresholds for five years gives three items, one for
each last year. A programme is followed by its code, because its name can change. The rule covers the
four budget parts.

Reasons:

- **Three years running**, because one year can have one cause, such as a crisis or a late payment,
  while three years show that the vote does not describe the programme.
- **10 %.** During the year the government can move up to 2 % of the credits of a programme to
  another one of the same ministry (LOLF, article 12,
  [version quoted](tests_common_rules.md#version-of-the-lolf)), and carry over up to 3 % of them to
  the next year, a ceiling that a finance law can raise (article 15, II,
  [text n° 694 of 2021](https://www.assemblee-nationale.fr/dyn/15/textes/l15t0694_texte-adopte-seance.pdf)).
  So a gap of 5 % can come from the ordinary management of the credits, and 10 % is twice that.
  Where a finance law raises the ceiling, a larger gap can come from the credits carried over too.
  The item then stays, because the rule measures the gap and not its cause. In the tables, half of
  the gaps of a programme and year are below 3.5 %, 42 % are above 5 % and 28 % are above 10 %.
- **100 million euros**, because a percent alone lists small programmes: 249 items instead of 98.
  This floor leaves out half of the gaps above 10 % (355 of 683), but only 4 % of their euros.

| Threshold tested | Items | Programmes |
| --- | --- | --- |
| 5 % and 100 million | 143 | 39 |
| **10 % and 100 million** | **98** | **33** |
| 15 % and 100 million | 74 | 25 |
| 10 %, no amount | 249 | 69 |
| 10 % and 50 million | 138 | 46 |
| 10 % and 200 million | 65 | 24 |

Items by last year, 2012 to 2025: 4, 3, 4, 7, 8, 6, 4, 5, 5, 10, 11, 12, 11, 8. The budget général
gives no item in 2012, because its gaps of 2010 are
[« non calculable »](test_1_vote_and_execution.md#the-budget-general-of-2010). The special
accounts give no item in 2015 to 2017, because they have no voted amount in 2015, and the annex
budgets give none before 2019, because they have no executed amount before 2017
([budget parts of each year](test_1_vote_and_execution.md#budget-parts-of-each-year)).

Limits of the rule, which the site gives next to its items:

- **A programme with no first vote is never an item**, whatever it spent. Its voted amount is zero
  or has no row, so its `gap_pct` is « non calculable ». Examples: programmes 356, 357 and 358,
  opened for the health crisis (17,806.2, 11,809.3 and 8,304.0 million euros executed in 2020, no
  voted row), programme 854 (4,448.5 million executed in 2010, zero voted) and programme 362
  (1,215.1 million executed in 2025, zero voted). The reader finds this spending on the page of test
  1: it is in the gap of the total of the year, and the list next to the total names each programme
  with its amount ([totals](test_1_vote_and_execution.md#totals)).
- **A transfer between two programmes can make two items.** Programmes 337 (2015) and 217 (2015 to
  2017) are on the list because the credits voted on the first are spent on the second
  ([totals](test_1_vote_and_execution.md#totals)).

Example: programme 203, « Infrastructures et services de transports », year 2024
(`state_budget_lines`, `CP`, stages `voted` and `executed`).

| Year | `voted`, euros | `executed`, euros | `gap_eur` | `gap_pct` |
| --- | --- | --- | --- | --- |
| 2022 | 3,869,523,158.00 | 8,755,147,928.19 | +4,885,624,770.19 | +126.3 % |
| 2023 | 4,372,626,282.00 | 8,624,021,063.00 | +4,251,394,781.00 | +97.2 % |
| 2024 | 4,381,048,913.00 | 8,598,907,595.68 | +4,217,858,682.68 | +96.3 % |

The three years are above both thresholds, so the programme is an item of 2024. The item names the
fonds de concours of the programme next to the gap, because they explain much of it: 4,562.8 million
euros in 2024 (stage `funds_attached`).

## Rule 2: revenue far from its voted forecast

The rule reads the voted and the collected revenue of [test 1](test_1_vote_and_execution.md#revenue):

```text
total of a year:  |gap_pct| > 4 %      `Total recettes nettes du budget général`
line:             |gap_pct| > 10 %     the lines below
```

The lines are, for 2013 to 2025, the five tax lines of `legislative_texts` and `Total recettes non
fiscales`; and, for 2024, the sections of `state_revenue_lines` (level 3) that give the detail of
two of these lines: 12, 14 and 17 are parts of `Autres recettes fiscales`, and 21 to 26 add up to
`Total recettes non fiscales`. Sections 11, 13, 15 and 16 are left out, because each holds the tax
of one of the other lines, and the same gap would be listed twice. A section can be an item when
the line that holds it is not, because the gaps of the sections partly cancel each other: in 2024
the two lines are +1.0 % and +2.2 % from their forecast. The fonds de concours are not a line of
the rule, because the file of the DGFiP gives 0 as their voted amount before 2024, although the
State forecasts them (6.0 billion euros for 2020, [test 1](test_1_vote_and_execution.md#totals)).
The levies on revenue are not either, because they are money that the State passes on.

Reasons:

- **4 % for the total.** It lists the five years in which the gap is more than 0.5 point of GDP
  (2013, 2020, 2021, 2022 and 2024), the size that the LOLF calls important for the balance of one
  year (rule 3). A percent is used and not points of GDP, because the reader of the page sees the
  percent. The list is not sensitive: each threshold from 3.4 % to 4.8 % gives the same five years.
- **10 % for a line.** The gaps of the lines are larger than the gap of the total, because they
  partly cancel each other. 10 % is the percent of rule 1, so one figure means "far from the vote"
  on both sides of the budget.
- **No amount for the lines**, because it would change nothing: the smallest voted line is 1,181.8
  million euros (section 24, 2024), so 10 % of any line is above the 100 million of rule 1.

| Threshold tested | Items |
| --- | --- |
| Total, 3 % | 9 |
| **Total, 4 %** | **5** |
| Total, 5 % | 4 |
| Line, 5 % | 36 lines and 5 sections |
| **Line, 10 %** | **21 lines and 4 sections** |
| Line, 15 % | 13 lines and 4 sections |
| Line, 20 % | 8 lines and 2 sections |

Lines by year at 10 %, 2013 to 2025: 2, 0, 0, 0, 2, 1, 2, 3, 4, 2, 2, 1, 2. The four sections of 2024
are 12 (−19.2 %), 21 (+51.6 %), 23 (−29.8 %) and 25 (−16.2 %).

Example: 2024 (`legislative_texts`, `LFI` and `Exécution`). The total is −6.0 % from its forecast
([rule C](test_3_execution.md#rule-c-the-realism-of-the-forecasts)), so the year is an item. The line
`Impôt sur les sociétés` is −20.3 % from its forecast
([test 1](test_1_vote_and_execution.md#revenue)), so it is an item too.

## Rule 3: the three rules disagree

Rules A, B and C of [test 3](test_3_execution.md) each give one figure for a year. The definition
uses these figures only:

```text
A = deviation of net_lending     points of GDP
B = pb - pb*                     points of GDP
C = growth_error                 points of growth

disagree(t):  max(A, B, C) > +0.5   and   min(A, B, C) < -0.5
```

The three figures have the same reading: above zero, the year is better than the reference of the
rule (a smaller deficit than planned, a primary balance above the stable one, more growth than
forecast), and below zero it is worse. So the rules disagree when one is clearly above and another
clearly below. The deviation of the debt is not used, because its sign has the opposite reading and
it adds the gaps of earlier years. A year is checked only when the three figures exist: 2002 to 2025.

Reason for 0.5 point: a sign alone is not enough, because a gap of 0.02 point has a sign and says
nothing. The LOLF calls a gap of the structural balance important when it is *"au moins 0,5 % du
produit intérieur brut sur une année donnée ou au moins 0,25 % du produit intérieur brut par an en
moyenne sur deux années consécutives"* (article 62, II,
[text n° 694 of 2021](https://www.assemblee-nationale.fr/dyn/15/textes/l15t0694_texte-adopte-seance.pdf),
p. 31 and 32). The rule checks one year at a time, so it takes the size that the law gives for one
year, for its three figures. The size of 0.25 point is for an average over two years; the table
gives its result for one year. The law uses both for the structural balance, so using one for A, B
and C is a choice of the project.

| Threshold tested | Years | Which |
| --- | --- | --- |
| 0 (signs only) | 13 | also 2018, with A = −0.02, B = +0.35 and C = −0.05 |
| 0.25 | 9 | 2004, 2006, 2007, 2010, 2011, 2017, 2021, 2022, 2023 |
| **0.5** | **6** | **2004, 2010, 2011, 2017, 2021, 2022** |
| 0.75 or 1.0 | 4 | 2004, 2010, 2021, 2022 |

Example: 2022.

| Figure | Computation | Rows |
| --- | --- | --- |
| A | −4.74363 − (−5.3) = +0.56 | `macro_fr`, 2022, `net_lending`, `pct_gdp`, `ameco-net-lending`; `fiscal_commitments`, target year 2022, `net_lending`, `stability-programme-france-2021` (April 2021, p. 77, tableau 2A) |
| B | −2.82449 − (−4.28143) = +1.46 | `macro_fr`, the rows of [rule B](test_3_execution.md#rule-b-the-arithmetic-of-the-debt) for 2022 and 2021: interest 50,934,000,000, debt 2,828,781,300,000, GDP 2,653,997,200,000 and 2,508,102,300,000, debt ratio 112.8 |
| C | 2.716762 − 4.0 = −1.28 | `budget_growth_forecasts`, 2022, `resf-plf-2022`, p. 54 |

A and B are above +0.5 and C is below −0.5: the deficit was smaller than planned and the primary
balance high enough, with less growth than forecast. The item says these figures and no more.

## Rule 4: totals that differ from their lines

A total of `legislative_texts` is listed when it differs from the sum of its lines:

```text
|total - sum of its lines| > 1 euro
```

Three totals of each text (`LFI` and `Exécution`) and year are checked: `Total recettes fiscales`
against its five tax lines, `Total dépenses nettes du budget général` against its seven lines by
nature, and `Total prélèvements sur recettes` against its two lines. These are the totals whose lines
the file gives.

Reason for 1 euro: a total is a sum, so any real difference is an anomaly of the file, whatever its
size. The table rounds each amount to the cent, so a difference of some cents can come from rounding.
The threshold is not sensitive: the smallest difference that it finds is 4.2 billion euros, and the
73 other totals equal the sum of their lines within one cent.

The rule gives 4 items in 77 totals. The gap is the total minus the sum of its lines:

| Text and year | Total | Gap, euros |
| --- | --- | --- |
| `LFI` 2022 | `Total prélèvements sur recettes` | −4,154,832,129.00 |
| `Exécution` 2019 | `Total dépenses nettes du budget général` | −6,346,594,872.56 |
| `Exécution` 2020 | `Total dépenses nettes du budget général` | −53,609,283,519.60 |
| `Exécution` 2021 | `Total dépenses nettes du budget général` | −37,054,557,970.63 |

Example: `LFI` 2022. The total is 69,600,282,114.00. Its lines are 4,154,832,129.00 (`PSR au profit
des collectivités territoriales`) and 69,600,282,114.00 (`PSR au profit de l'Union européenne`), so
the gap is 69,600,282,114.00 − 73,755,114,243.00 = −4,154,832,129.00.

The total of the net spending of `LFI` 2015 is not checked, because the file has no value for its
lines. These items are limits of the source: the file `textes législatifs open data_2013-2023.csv` of
the DGFiP holds the value of another cell in each of them ([Methods](methods.md), section "Parse",
gives which). The project shows the published total with a mark next to the sum of its lines, and
corrects neither. The page « Écarts marquants » also links
[Coverage and quality](_generated/coverage.md), which lists the other traps of each source.
