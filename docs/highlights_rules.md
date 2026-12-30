# Highlights: rules and thresholds

The page « Écarts marquants » of the site lists the gaps of project 2 that fixed rules select. It
does not list the largest gaps of the budget: some large gaps are in no rule
([limit of the list](#limit-of-the-list)). Rules 1, 2, 3 and 5 make the list, and rule 4 has its
own block ([« Anomalies des sources »](#the-block-of-the-source-anomalies)). Each rule has a threshold, and
nothing else adds an entry or removes one. Reason: a list that a person chooses is an opinion, and a
list from fixed rules can be checked and computed again. This page gives each rule, its threshold
with the reason, and the number of entries that it gives. The build writes the entries in the table
`highlights` of the dataset `finance` ([Methods](methods.md), section Highlights).

- An entry gives the rule, the year (for rules 1 and 5, the first and the last year, and the year of
  its figures), the object (a programme, a revenue line, a total or a year), the figures that
  triggered the rule, and links to
  the page that shows them and to their sources. It has no adjective, and gives no cause, because
  the rules measure a gap and not why it exists ([wording rules](wording_rules.md)).
- "More than" is strict: a figure equal to the threshold gives no entry.
- The comparison uses the values of the tables, not the rounded values of the page.
- A figure that is « non calculable » gives no entry, because a rule cannot be checked on it.
- The list is in the order of rules 1, 2, 3 and 5, then from the largest gap to the smallest, and so
  is the block of rule 4. The size of the gap is the absolute `gap_eur` for rules 1, 2 and 4 (for
  rules 1 and 5, the `gap_eur` of the year of its figures), and for rule 3 the distance between
  the largest and the smallest of its three figures. Two entries of the same rule with the same size
  follow the order of the programme code, then of the first year.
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
| [5, programmes with no credits in the voted budget](#rule-5-programmes-with-no-credits-in-the-voted-budget) | no payment credits in the initial finance law, and more than 100 million euros executed, in one year | 37 (36 programmes), years of the figures 2010 to 2025 |

Rules 1, 2, 3 and 5 give facts about the budget. Rule 4 finds errors of a file, so it has its own
block of the page, [« Anomalies des sources »](#the-block-of-the-source-anomalies).

## Limit of the list

The list is not the largest gaps. Programme 367 in 2022 (748 million euros voted, 11,457 million
spent) and programme 357 in 2021 (5,600 million voted, 26,772 million spent) are in no rule: each
has a voted amount above zero in that year only, so rule 1 reads one gap for each, and a series
needs three years. A rule for such a case would need a threshold with no source, because no law or
standard says how large a gap, or how many years of it, a list must hold.

## Series and entries

The rules on programmes give one entry for a series of years, not one item for each year:

- A series is a run of calendar years with no break, of one programme code. A year that fails the
  rule, is excluded or has no `executed` row ends the series. A new code is a new entry, because the
  tables use the code as key. A programme that leaves the thresholds and comes back has one entry
  for each series: two for 177, 731, 821 and 852, three for 851.
- An entry names all its years above the thresholds. For rule 1, they run from the first year of
  the first group of three years to the last year: programme 203 has one entry, 2011 to 2025. For
  rule 5, one year is enough, so they run from the first year of the series to the last: programme
  356 has one entry, 2020 to 2022. A series that reaches the last year of the tables has no special
  mark, and the page does not say that it ended.
- An entry shows the figures of one year, `figures_year` in the table: the last year of the series
  for rule 1, and the year of the largest `executed` amount for rule 5 (the most recent of two
  equal ones). The name of the programme, the files, the voted amount and the `gap_eur` are of that
  year, and the list is in the order of the absolute `gap_eur`, because a reader then sees the
  figure that sorts the list.
- Rule 1 keeps the last year, because its gap can change direction from one year to the next, so the
  last year gives the latest state of the series, and because the gap without the fonds de concours
  exists only from 2023: an older year would lose it. Rule 5 takes the largest year, because its
  list answers « how large was the spending with no voted credits », and the last year of a crisis
  does not say it: programme 356 spent 17,806.2 million euros in 2020 and 100.9 million in 2022.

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
  and show both gaps; the 21 others show « non disponible ».

Reasons:

- **Three years running**, because one year can have one cause, such as a crisis or a late payment,
  while a gap in each of three years does not come from one year alone.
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

- **A programme with no first vote is never an entry of this rule**, whatever it spent. Its voted
  amount is zero or has no row, so its `gap_pct` is « non calculable ». Rule 5
  ([programmes with no credits in the voted budget](#rule-5-programmes-with-no-credits-in-the-voted-budget))
  lists these programmes, when they spent more than 100 million euros in a year. Examples:
  programmes 356, 357 and 358, opened for the health crisis (17,806.2, 11,809.3 and 8,304.0 million
  euros executed in 2020, no voted row), programme 854 (4,448.5 million executed in 2010, zero
  voted) and programme 362 (1,215.1 million executed in 2025, zero voted). The reader finds this
  spending in the list of rule 5, and in the gap of the total of the year, where the list next to
  the total names each programme with its amount
  ([totals](test_1_vote_and_execution.md#totals)).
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
  of one year (article 62, II, quoted at [rule 3](#rule-3-the-three-rules-disagree)), so the number
  comes from the law. The article is about the balance of the public finances, not about revenue, so
  using its number for revenue is a choice of the project. The threshold lists five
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
forecast ([rule C](test_3_execution.md#rule-c-the-growth-forecasts)) and −0.76 point of GDP,
so the year is an entry. The line `Impôt sur les sociétés` (72,046,845,041.00 voted and
57,420,121,750.89 collected) is −20.3 % from its forecast
([test 1](test_1_vote_and_execution.md#revenue)), so it is an entry too.

## Rule 3: the three rules disagree

Rules A, B and C of [test 3](test_3_execution.md) each give one figure for a year. The definition
uses these figures only:

```text
A = deviation of net_lending     points of GDP
B = pb - pb*                     points of GDP
C = growth_gap                   points of growth

disagree(t):  max(A, B, C) > +0.5   and   min(A, B, C) < -0.5
```

The three figures have the same reading: above zero, the figure of the year is above the reference
of the rule (a smaller deficit than planned, a primary balance above the stable one, more growth
than forecast), and below zero it is below the reference. So the rules disagree when one is clearly
above and another clearly below. The deviation of the debt is not used, because its sign has the opposite reading and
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
entries in a block of their own, « Anomalies des sources », apart from the list of rules 1, 2, 3 and 5.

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

## Rule 5: programmes with no credits in the voted budget

Rule 1 can never list a programme that the first vote did not fund, because it has no gap in
percent. Rule 5 lists them. The page « Écarts marquants » shows them under the label « Programmes
sans crédits au budget voté ». A programme and a year are in the list when, in payment credits (CP)
and both title groups together ([test 1](test_1_vote_and_execution.md#spending)):

```text
voted = 0 or no row   and   executed > 100,000,000 euros
```

and the programme and the year are not in the [exclusions](#rule-5-exclusions). The finance law of
the year gives the programme no payment credits, or does not contain it, so the credits that the
programme spent were opened during the year or carried over from the year before.

Conditions, which the code of the site follows:

- **`voted` is the sum of the `voted` rows** of the programme and the year in `state_budget_lines`
  (`CP`, both title groups). No row, or a sum of 0.00, is the same case: 42 of the 45
  programme-years have no row, and 3 have 0.00 (programme 854 in 2010, programmes 362 and 363 in
  2025). In each of the 45, the law gives no credits ([how the project checked
  each case](#how-the-project-checked-each-case)).
- **`executed` is the sum of the `executed` rows**, and a programme with no `executed` row gives no
  entry. "More than" is strict, so an amount of exactly 100,000,000.00 euros gives no entry. A
  negative amount never passes the threshold, and the rule has no absolute value: among the
  programmes with no voted amount, the lowest `executed` amount is −29.0 million euros (programme
  834 in 2022), far from −100 million.
- **All budget parts**, with the exclusions below. The 45 programme-years are 33 of the budget
  général, 3 of the special accounts and 9 of the loan accounts (`CCF`).
- **One year is enough.** A series is an unbroken run of years, as in
  [Series and entries](#series-and-entries): a year with a voted amount above zero, or with an
  executed amount of 100 million or less, ends it. Programme 357 has two entries, 2020 and 2022,
  because the law for 2021 gives it 5,600 million euros.
- **Rule 1 can list the same programme** for the years that it had a vote, as 362 and 363 in
  2021 to 2024 (rule 1), then in 2025 (rule 5).

The entry gives:

- the programme, its code and its name of the year of the figures, the budget part, and the first
  and the last year of the series;
- the `executed` amount of the year in which the programme spent the most, which is its `gap_eur`,
  because the voted amount is zero or has no row. The list is in the order of this amount, from the
  largest to the smallest;
- the voted amount, as « aucun crédit voté » whether the table has a row of 0.00 or no row;
- no percent: the `gap_pct` is « non calculable », so the entry says so with its reason;
- the label « prêts et avances » for each programme of the budget part `CCF`, as in rule 1 (the
  accounts that hold the loans and advances of the State, LOLF, article 24). No other programme has
  a label: programme 114, « garanties », has no entry of this rule. 8 of the 37 entries have the
  label.

The text for the reader says what the figures show and no more:

> En 2020, l’État a dépensé 17 806,2 millions d’euros de crédits de paiement (ce que l’État peut
> payer dans l’année) pour le programme 356, alors que le budget voté de 2020 ne lui donnait aucun
> crédit. Ces crédits ont été ouverts en cours d’année ou reportés de l’année précédente.

The text follows the [wording rules](wording_rules.md): « budget voté » and not « LFI », and the
definition of the payment credits at the first use of the page. The project did not look up which
later law, decree or carry-over gave the credits of each entry, so the entry names none. The page
says once, above the list, « Cette liste ne montre pas des dépenses faites sans autorisation. »,
because a reader can take a gap with no vote for a spending with no authorisation, and the rule does
not measure that.

(rule-5-exclusions)=
### Exclusions

A fixed list of programme-years is out, because the table has no voted amount for them or has it
under another code, so « no row » does not say that the law gave no credits. The list is the same
for each build:

| Year | Programmes | Reason |
| --- | --- | --- |
| 2015 | the special accounts (`CAS`) and the annex budgets (`BA`), each programme | the table has no voted amount for these two parts in 2015 ([budget parts of each year](test_1_vote_and_execution.md#budget-parts-of-each-year)); 14 programme-years of the special accounts pass 100 million euros, none of the annex budgets |
| 2010 | 171, 210, 213, 311, 312, 315, 316, 317, 318 and 722 | the voted amounts of 2010 come from the file of the law for 2011, which lacks these programmes or gives their credits under another code ([voted 2010](state_budget_model.md#voted-2010-2015-and-2023)); six of them pass 100 million euros (171, 210, 315, 316, 317 and 722) |

Without the list, 20 of 65 programme-years would rest on a vote that the source lacks, not on a law
that gives no credits. The ten codes of 2010 leave the list when the table holds the voted amounts
of the law for 2010 ([issue 399](https://github.com/tryph0n/public-money-fr/issues/399)). A
programme-year that the law votes is added to the exclusions, with its reason, and the counts
follow.

### Thresholds

The amount is 100 million euros, the floor of rule 1, so the project chooses no number after
seeing the results. In 2020, the four programmes of the budget général that pass it (356, 357, 358
and 360) executed 41.8 billion euros, of the 62.2 billion euros of the gap of the budget général
([totals](test_1_vote_and_execution.md#totals)), and rule 1 lists none of them.

| Threshold tested | Programme-years | Programmes | Entries |
| --- | --- | --- | --- |
| 50 million | 51 | 38 | 41 |
| **100 million** | **45** | **36** | **37** |
| 200 million | 39 | 32 | 33 |
| 500 million | 31 | 25 | 26 |
| 1 billion | 22 | 18 | 19 |
| 100 million, two years running | | | 5 |
| 100 million, three years running | | | 3 |
| 100 million, no exclusions | 65 | | |

At more than 1 billion, 23 programme-years leave the list, six of them with exactly 1,000 million
euros (programmes 320, 321, 325, 329 and 864 in 2010, and 367 in 2021). A rule of two years running
would keep 5 entries of 37, and one of three years 3: the 32 others have one year only.

Entries by year of the figures, 2010 to 2025: 15, 2, 3, 0, 0, 0, 2, 0, 0, 0, 6, 5, 2, 0, 0, 2.

### How the project checked each case

A programme with no `voted` row is not a proof that the law gave it no credits, because the row can
be missing in the source. So the project read each of the 45 programme-years in the annex of the
initial finance law of its year: état B, which lists the credits of the budget général by mission
and programme, and the annex of the special accounts and of the loan accounts (état D in these
eight laws). The annexes give names and no code. The project searched each programme by its name
in the table `nomenclature`. As a control, it found in each law programmes that the law does vote,
with their amounts, so the reading of the annex works. Two results are possible:

- **absent**: the name is not in the annex (32 programme-years);
- **zero**: the programme is in the annex with 0 for the authorisations of commitment and 0 for the
  payment credits (13 programme-years).

None of the 45 is voted. The law for 2010 does not contain programme 854, for which the table has
0.00. For programmes 362 and 363 in 2025, the table has 0.00 and the law has their two lines with 0.

| Year | Text of the law | Programme-years | Result |
| --- | --- | --- | --- |
| 2010 | [text adopted n° 383](https://www.assemblee-nationale.fr/13/ta/ta0383.asp), état B; [n° 360](https://www.assemblee-nationale.fr/13/ta/ta0360.asp), état D | 15 | absent |
| 2011 | [text adopted n° 574](https://www.assemblee-nationale.fr/13/ta/ta0574.asp), état D | 2 | absent |
| 2012 | [text adopted n° 808](https://www.assemblee-nationale.fr/13/ta/ta0808.asp), états B and D | 3 | absent |
| 2016 | [text adopted n° 648](https://www.assemblee-nationale.fr/14/ta/ta0648.asp), états B and D | 2 | absent |
| 2020 | [text adopted n° 374](https://www.assemblee-nationale.fr/dyn/15/textes/l15t0374_texte-adopte-seance.pdf), états B and D | 7 | absent |
| 2021 | [text adopted n° 538](https://www.assemblee-nationale.fr/dyn/15/textes/l15t0538_texte-adopte-seance.pdf), états B and D | 8 | 6 zero, 2 absent (367 and 371) |
| 2022 | [text adopted n° 737](https://www.assemblee-nationale.fr/dyn/15/textes/l15t0737_texte-adopte-seance.pdf), états B and D | 6 | 5 zero, 1 absent (379) |
| 2025 | [final text n° 48 of the Sénat](https://www.senat.fr/leg/tas24-048.pdf), état B | 2 | zero |

The état D of 2010 is read in the text n° 360 (first reading), because the final text n° 383 does
not print it.

### Example: programme 356 in 2020

Programme 356, « Prise en charge du dispositif exceptionnel de chômage partiel à la suite de la
crise sanitaire », mission « Plan d’urgence face à la crise sanitaire »
(`state_budget_lines`, `CP`, stages `voted` and `executed`, budget part `BG`).

| Year | `voted`, euros | `executed`, euros | `gap_eur` | `gap_pct` | Initial law |
| --- | --- | --- | --- | --- | --- |
| 2020 | no row | 17,806,210,860.95 | +17,806,210,860.95 | « non calculable » | absent: no mission « Plan d’urgence face à la crise sanitaire » in état B, p. 487 to 492 |
| 2021 | no row | 2,601,087,108.95 | +2,601,087,108.95 | « non calculable » | 0 and 0, état B, p. 373 |
| 2022 | no row | 100,903,437.41 | +100,903,437.41 | « non calculable » | 0 and 0, état B, p. 271 |

The `executed` amount is on the title group `other`, with no row of title 2. The year 2020 is above
100 million euros, and so are 2021 and 2022 (2022 by 0.9 million), so the programme is one entry,
2020 to 2022, with the figures of 2020, its largest year (17,806.2 million euros). It is the first
of the list, which is in the order of this amount. The control in the law for 2020 is programme 185,
« Diplomatie culturelle et d’influence », with 716,943,811 euros of payment credits in the same
annex (p. 487).
