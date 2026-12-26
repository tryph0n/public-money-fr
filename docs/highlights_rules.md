# Highlights: rules and thresholds

The page « Écarts marquants » of the site lists the gaps of project 2 that fixed rules select. It
does not list the largest gaps of the budget: some large gaps are in no rule
([limit of the list](#limit-of-the-list)). Rules 1 to 3 make the list, and rule 4 has its own block
([« Anomalies des sources »](#the-block-of-the-source-anomalies)). Each rule has a threshold, and
nothing else adds an entry or removes one. Reason: a list that a person chooses is an opinion, and a
list from fixed rules can be checked and computed again. This page gives each rule, its threshold
with the reason, and the number of entries that it gives.

- An entry gives the rule, the year (for rule 1, the first and the last year), the object (a
  programme, a revenue line, a total or a year), the figures that triggered the rule, and links to
  the page that shows them and to their sources. It has no adjective, and gives no cause, because
  the rules measure a gap and not why it exists ([wording rules](wording_rules.md)).
- "More than" is strict: a figure equal to the threshold gives no entry.
- The comparison uses the values of the tables, not the rounded values of the page.
- A figure that is « non calculable » gives no entry, because a rule cannot be checked on it.
- The list is in the order of rules 1 to 3, then from the largest gap to the smallest, and so is the
  block of rule 4. The size of the gap is the absolute `gap_eur` for rules 1, 2 and 4 (for rule 1,
  the `gap_eur` of the last year of the entry), and for rule 3 the distance between the largest and
  the smallest of its three figures.
- The thresholds are a choice of the project, because no law or standard sets a gap for one
  programme or one revenue line. Rules 2 and 3 borrow a figure of article 62 of the LOLF.

The counts of this page come from the tables of the
[worked examples](tests_common_rules.md#data-of-the-examples). A later publish can change them, and
the thresholds stay.

| Rule | Threshold | Entries |
| --- | --- | --- |
| [1, programmes](#rule-1-a-programme-far-from-its-vote-three-years-running) | more than 10 % and more than 100 million euros, in each of three years running | 38 (32 programmes), last years 2012 to 2025 |
| [2, revenue](#rule-2-revenue-far-from-its-voted-forecast) | total of a year: more than 0.5 point of GDP; line: more than 10 % | 5 totals and 21 lines, 2013 to 2025 |
| [3, rules A, B and C](#rule-3-the-three-rules-disagree) | one figure above +0.5 point and one below −0.5 point | 6 years of 24, 2002 to 2025 |
| [4, totals](#rule-4-totals-that-differ-from-their-lines) | more than 1 euro | 4 totals of 77, 2013 to 2025 |

Rules 1 to 3 give facts about the budget. Rule 4 finds errors of a file, so it has its own block of
the page, [« Anomalies des sources »](#the-block-of-the-source-anomalies).

## Limit of the list

The list is not the largest gaps. Programme 367 in 2022 (748 million euros voted, 11,457 million
spent) and programme 357 in 2021 (5,600 million voted, 26,772 million spent) are in no rule: each
has a voted amount above zero in that year only, so rule 1 reads one gap for each, and a series
needs three years. A rule for such a case would need a threshold with no source, because no law or
standard says how large a gap, or how many years of it, a list must hold.

## Series and entries

The rules on programmes give one entry for a series of years, not one item for each year:

- A series is a run of calendar years with no break, of one programme code. A year that fails the
  rule ends the series, and a new code is a new entry, because the tables use the code as key. A
  programme that leaves the thresholds and comes back has one entry for each series: two for 177,
  731, 821 and 852, three for 851.
- An entry names all its years above the thresholds. For rule 1, they run from the first year of
  the first group of three years to the last year: programme 203 has one entry, 2011 to 2025. A
  series that reaches the last year of the tables has no special mark, and the page does not say
  that it ended.
- An entry shows the figures of its last year, and the list is in the order of the absolute
  `gap_eur` of that year, because a reader then sees the figure that sorts the list.

## Rule 1: a programme far from its vote, three years running

A programme is in the list for a series of years in which, in each year, in payment credits (CP)
and both title groups together ([test 1](test_1_vote_and_execution.md#spending)):

```text
|gap_pct| > 10 %   and   |gap_eur| > 100,000,000 euros
```

and the series has at least three years. The sign can change from one year to the next, because the
question is whether the vote describes the execution. A programme is followed by its code, because
its name can change. The rule covers the four budget parts, with the scope below.

Scope:

- **The two reserves of the mission « Crédits non répartis » (551 and 552) are out.** The law makes
  them reserves (LOLF, article 7, I,
  [version quoted](tests_common_rules.md#version-of-the-lolf)): an order of the finance minister
  spreads 551 and a decree spreads 552 over the programmes (article 11). Their gap is their normal
  use, so it says nothing on a service that costs more or less than its vote.
- **Two kinds of programme have a label on the entry.** Each programme of the budget part `CCF`, the
  accounts that hold the loans and advances of the State (LOLF, article 24), has the label
  « prêts et avances », and programme 114 has the label « garanties ». Their credits do not measure
  a service that costs more or less than its vote. They stay in the list, with the label: 12 of
  the 38 entries have one (11 entries of 7 programmes of the part `CCF`, and 114 in 2021 to 2023).
  No other programme has a label.
- **Fonds de concours** (money that others pay in for a programme). An entry shows the gap, and next
  to it the gap without this money, for the years that have it (2023 and later):

  ```text
  gap without = executed − voted − funds_attached      in euros, and in percent of voted
  ```

  The entry stays, because the vote did not hold this money, and the rule never uses the gap without
  it to select. When the stage `funds_attached` has no row for the programme and the year, as for
  each year before 2023, the page says « non disponible ». 17 of the 38 entries end in 2023 or later
  and show both gaps.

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
  The entry then stays, because the rule measures the gap and not its cause. In the tables, half of
  the gaps of a programme and year are below 3.5 %, 42 % are above 5 % and 28 % are above 10 %.
- **100 million euros**, because a percent alone lists small programmes: 86 entries instead of 38.
  This floor leaves out half of the gaps above 10 % (355 of 683), but only 4 % of their euros.

| Threshold tested | Entries | Programmes |
| --- | --- | --- |
| 5 % and 100 million | 45 | 38 |
| **10 % and 100 million** | **38** | **32** |
| 15 % and 100 million | 27 | 24 |
| 10 %, no amount | 86 | 67 |
| 10 % and 50 million | 54 | 44 |
| 10 % and 200 million | 28 | 24 |
| 10 % and 100 million, two years running | 67 | 54 |
| 10 % and 100 million, four years running | 21 | 19 |

Entries by last year, 2012 to 2025: 3, 1, 0, 1, 3, 3, 1, 2, 1, 2, 4, 4, 6, 7. The budget général
has no entry that includes 2010, because its gaps of 2010 are
[« non calculable »](test_1_vote_and_execution.md#the-budget-general-of-2010). No entry of the
special accounts includes 2015, because they have no voted amount in 2015
([budget parts of each year](test_1_vote_and_execution.md#budget-parts-of-each-year)). The annex
budgets have no entry, because none of their gaps is above both thresholds in any year.

Limits of the rule, which the site gives next to its entries:

- **A programme with no first vote is never an entry**, whatever it spent. Its voted amount is zero
  or has no row, so its `gap_pct` is « non calculable ». Examples: programmes 356, 357 and 358,
  opened for the health crisis (17,806.2, 11,809.3 and 8,304.0 million euros executed in 2020, no
  voted row), programme 854 (4,448.5 million executed in 2010, zero voted) and programme 362
  (1,215.1 million executed in 2025, zero voted). The reader finds this spending on the page of test
  1: it is in the gap of the total of the year, and the list next to the total names each programme
  with its amount ([totals](test_1_vote_and_execution.md#totals)).
- **A transfer between two programmes can make two entries.** Programmes 337 (2013 to 2015) and 217
  (2013 to 2017) are on the list because the credits voted on the first are spent on the second
  ([totals](test_1_vote_and_execution.md#totals)).

Example: programme 174, « Énergie, climat et après-mines », year 2024 (`state_budget_lines`, `CP`,
stages `voted`, `executed` and `funds_attached`).

| Year | `voted`, euros | `executed`, euros | `gap_eur` | `gap_pct` | `funds_attached`, euros | gap without |
| --- | --- | --- | --- | --- | --- | --- |
| 2022 | 3,197,328,865.00 | 9,218,029,917.84 | +6,020,701,052.84 | +188.3 % | no row | « non disponible » |
| 2023 | 5,563,760,390.00 | 4,986,757,055.00 | −577,003,335.00 | −10.4 % | 177,334.19 | −577,180,669.19 (−10.4 %) |
| 2024 | 5,435,154,925.00 | 3,797,447,109.97 | −1,637,707,815.03 | −30.1 % | 0.00 | −1,637,707,815.03 (−30.1 %) |

Each year from 2019 to 2024 is above both thresholds, so the programme is one entry,
2019 to 2024, with the figures of 2024. The fonds de concours do not explain the gap: they are
0.00 euros in 2024 and 177,334.19 euros in 2023, for gaps of 1,638 and 577 million euros.

Example: programme 203, « Infrastructures et services de transports », 2022 to 2025.

| Year | `voted`, euros | `executed`, euros | `gap_eur` | `gap_pct` | `funds_attached`, euros | gap without |
| --- | --- | --- | --- | --- | --- | --- |
| 2022 | 3,869,523,158.00 | 8,755,147,928.19 | +4,885,624,770.19 | +126.3 % | no row | « non disponible » |
| 2023 | 4,372,626,282.00 | 8,624,021,063.00 | +4,251,394,781.00 | +97.2 % | 3,543,239,889.00 | +708,154,892.00 (+16.2 %) |
| 2024 | 4,381,048,913.00 | 8,598,907,595.68 | +4,217,858,682.68 | +96.3 % | 4,562,849,263.56 | −344,990,580.88 (−7.9 %) |
| 2025 | 4,426,244,402.00 | 8,284,706,524.41 | +3,858,462,122.41 | +87.2 % | 3,712,120,323.37 | +146,341,799.04 (+3.3 %) |

The programme is one entry, 2011 to 2025, with the figures of 2025. The entry stays although the gap
without the fonds de concours is below the thresholds in 2024 and 2025, because the vote did not
hold this money. The Cour des comptes writes of 2024: *"En 2024, les fonds de concours ont permis de
doubler la dotation initiale du programme 203"*
([budget execution note 2024, Écologie](https://www.ccomptes.fr/sites/default/files/2025-04/NEB-2024-Ecologie-developpement-mobilite-durables.pdf),
p. 69 of the file).

## Rule 2: revenue far from its voted forecast

The rule reads the voted and the collected revenue of [test 1](test_1_vote_and_execution.md#revenue):

```text
total of a year:  |gap| > 0.5 point of GDP   `Total recettes nettes du budget général`
line:             |gap_pct| > 10 %           the lines below
```

The gap of the total in points of GDP is its `gap_eur` divided by the GDP of the same year
(`macro_fr`, `gdp`, `eur`, `ameco-gdp`); the page shows the percent too. The lines are, for 2013 to
2025, the five tax lines of `legislative_texts` and `Total recettes non fiscales`. The sections of
`state_revenue_lines` (level 3), which exist for 2024 only, are not in the list, because the list
would treat 2024 differently from the other years. The fonds de concours are not a line of the rule,
because the file of the DGFiP gives 0 as their voted amount before 2024, although the State
forecasts them (6.0 billion euros for 2020, [test 1](test_1_vote_and_execution.md#totals)). The
levies on revenue are not either, because they are money that the State passes on.

Reasons:

- **0.5 point of GDP for the total.** It is the size that the LOLF calls important for the balance
  of one year (article 62, II, quoted at [rule 3](#rule-3-the-three-rules-disagree)), so the project
  does not choose the number. The article is about the balance of the public finances, not about
  revenue, so using its figure for revenue is a choice of the project. The threshold lists five
  years, and it is not sensitive: each threshold from 0.5 to 0.7 point gives the same five years
  (the next gap is 0.46 point, in 2014, and the smallest listed is 0.71).
- **10 % for a line.** The gaps of the lines are larger than the gap of the total, because they
  partly cancel each other. 10 % is the percent of rule 1, so one figure means "far from the vote"
  on both sides of the budget.
- **No amount for the lines**, because it would change nothing: the smallest voted line is 9,464.3
  million euros (`Taxe intérieure de consommation sur les produits énergétiques`, 2017), so 10 % of
  any line is above the 100 million of rule 1.

The five years of the total:

| Year | `gap_eur` | `gap_pct` | Points of GDP |
| --- | --- | --- | --- |
| 2013 | −15,105,996,186.32 | −4.8 % | −0.71 |
| 2020 | −36,644,077,272.39 | −11.9 % | −1.58 |
| 2021 | +33,815,681,684.31 | +11.9 % | +1.35 |
| 2022 | +39,483,016,017.87 | +12.8 % | +1.49 |
| 2024 | −22,295,152,889.70 | −6.0 % | −0.76 |

| Threshold tested | Entries |
| --- | --- |
| Total, 0.25 point | 10 years |
| **Total, 0.5 point** | **5 years** |
| Total, 0.75 point | 4 years |
| Total, 1.0 point | 3 years |
| Line, 5 % | 36 lines |
| **Line, 10 %** | **21 lines** |
| Line, 15 % | 13 lines |
| Line, 20 % | 8 lines |

Lines by year at 10 %, 2013 to 2025: 2, 0, 0, 0, 2, 1, 2, 3, 4, 2, 2, 1, 2.

Example: 2024 (`legislative_texts`, `LFI` and `Exécution`, `Total recettes nettes du budget
général`: 371,186,054,273.45 and 348,890,901,383.75 euros; `macro_fr`, 2024, `gdp`, `eur`,
`ameco-gdp`: 2,935,236,200,000 euros). The gap is −22,295,152,889.70 euros, which is −6.0 % of the
forecast ([rule C](test_3_execution.md#rule-c-the-realism-of-the-forecasts)) and −0.76 point of GDP,
so the year is an entry. The line `Impôt sur les sociétés` (72,046,845,041.00 voted and
57,420,121,750.89 collected) is −20.3 % from its forecast
([test 1](test_1_vote_and_execution.md#revenue)), so it is an entry too.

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

At 0.75 point, 2011 (A = +0.70, B = −2.54, C = +0.44) and 2017 (A = −0.66, B = −0.80, C = +0.58)
leave the list, because no figure of either year is above +0.75.

Example: 2022.

| Figure | Computation | Rows |
| --- | --- | --- |
| A | −4.74363 − (−5.3) = +0.56 | `macro_fr`, 2022, `net_lending`, `pct_gdp`, `ameco-net-lending`; `fiscal_commitments`, target year 2022, `net_lending`, `stability-programme-france-2021` (April 2021, p. 77, tableau 2A) |
| B | −2.82449 − (−4.28143) = +1.46 | `macro_fr`, the rows of [rule B](test_3_execution.md#rule-b-the-arithmetic-of-the-debt) for 2022 and 2021: interest 50,934,000,000, debt 2,828,781,300,000, GDP 2,653,997,200,000 and 2,508,102,300,000, debt ratio 112.8 |
| C | 2.716762 − 4.0 = −1.28 | `budget_growth_forecasts`, 2022, `resf-plf-2022`, p. 54 |

A and B are above +0.5 and C is below −0.5: the deficit was smaller than planned and the primary
balance high enough, with less growth than forecast. The entry says these figures and no more.

## The block of the source anomalies

Rule 4 finds errors of a file, not facts on the budget. The page « Écarts marquants » shows its
entries in a block of their own, « Anomalies des sources », apart from the list of rules 1 to 3.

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

The rule gives 4 entries in 77 totals. The gap is the total minus the sum of its lines:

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
lines. These entries are limits of the source: the file `textes législatifs open data_2013-2023.csv` of
the DGFiP holds the value of another cell in each of them ([Methods](methods.md), section "Parse",
gives which). The project shows the published total with a mark next to the sum of its lines, and
corrects neither. The page « Écarts marquants » also links
[Coverage and quality](_generated/coverage.md), which lists the other traps of each source.
