# Test 2: the voted budget

Test 2 asks whether the budget that Parliament votes is consistent with the public finances of the
country. A budget can be executed as it was voted ([test 1](test_1_vote_and_execution.md)) and
still be far from the plan of the State, or rest on a forecast that was not met. The voted budget
is the initial finance law, as in test 1.

The test applies rules A, B and C to the voted figures. [Test 3](test_3_execution.md) applies the
same rules to the outturn, and its page defines each rule in full. This page says what each rule
reads for the vote. The signs, the missing values and the worlds are in the
[common rules](tests_common_rules.md).

Every chart of test 2 is in national accounts: general government (the State, its agencies, the
local authorities and social security) for rule A, the whole economy for the growth of rule C.
Reason: the commitments of the State are about general government. The budget of the State in euros
(budget accounting) is on no chart of this test.

## Inputs of each rule

| Rule | Inputs for the vote | Result |
| --- | --- | --- |
| A, balance | voted: `fiscal_commitments`, `commitment_type` `finance_law`, `net_lending`, `pct_gdp` (the « solde effectif » of general government in the article liminaire of the finance law); planned: `fiscal_commitments`, `net_lending`, `pct_gdp`, the [plan of the year](test_3_execution.md#rule-a-the-commitments) | calculable from the finance law for 2014 |
| A, debt | none | « non calculable »: a debt ratio is a stock, so its gap to the plan does not measure the budget that the law votes |
| A, net primary expenditure | planned: `fiscal_commitments`, `net_primary_expenditure_growth` and `net_primary_expenditure_growth_council`; no voted value | « non calculable »: no table holds a voted value or an outturn of this indicator |
| B | none | « non calculable »: the rule needs the interest, the primary balance and the GDP that the law plans, and no table holds them |
| C, growth | `budget_growth_forecasts`: `forecast_growth`, `realised_growth`, `growth_error` | calculable for the budget years 1999 to 2025 |
| C, revenue | `legislative_texts`: `LFI` and `Exécution` | calculable for 2013 to 2025, shown by [test 1](test_1_vote_and_execution.md#revenue) |

The site shows each « non calculable » with its reason, because a section that is absent reads as a
section that was forgotten.

## Rule A: the voted balance against the plan

```text
deviation(t) = voted balance(t) - planned balance(t)          points of GDP
```

- **Voted balance.** The article liminaire of a finance law is a table at the head of the law. It
  gives the balance that the law plans for general government. Article 7 of the organic law
  n° 2012-1403 of 17 December 2012 asked for it, then, from the finance laws for 2023, article 1er H
  of the organic law on finance laws (LOLF)
  ([Senate, report n° 153 of 2021-2022](https://www.senat.fr/rap/l21-153/l21-15310.html);
  [Assemblée nationale, fiche n° 53](https://www.assemblee-nationale.fr/dyn/contenu/telechargement/629134/file/Fiche%2053%20-%20Examen%20LF.pdf)).
  The first initial finance law that has it is the law for 2014. The years before are
  « non calculable », because no article liminaire gives their voted value.
- **Which figure of the table.** The « solde effectif » of year t, in the column of the finance law.
  Another column can give year t in the programming law, which is a plan and not the vote. The
  structural balance is not used, because it rests on an estimate of the economic cycle and no table
  holds its outturn.
- **Planned balance.** The value that [rule A of test 3](test_3_execution.md#rule-a-the-commitments)
  chooses, with the same cut. Reason: with one plan for both tests, the difference between their
  two deviations is the difference between the vote and the outturn.
- **A value of a finance law never counts as a plan.** `fiscal_commitments` holds it with the type
  `finance_law`, and it is the vote that the rule compares.

Example: the finance law for 2025.

| Input | Value | Where |
| --- | --- | --- |
| Voted balance of 2025 | −5.4 | `fiscal_commitments`, `finance_law`, target year 2025, `net_lending`, `pct_gdp`, source `finance-law-2025`; finance law for 2025 (law n° 2025-127 of 14 February 2025), article liminaire, column « Loi de finances pour 2025 », row « Solde effectif », page 3 of the [text adopted by the Assemblée nationale](https://www.assemblee-nationale.fr/dyn/17/textes/l17t0042_texte-adopte-seance.pdf) |
| Planned balance of 2025 | −4.1 | `fiscal_commitments`, target year 2025, `net_lending`, `pct_gdp`, source `stability-programme-france-2024` (stability programme of April 2024, p. 66, tableau 2A) |

−5.4 − (−4.1) = −1.3 points of GDP: the law plans a larger deficit than the last plan before the
budget bill. For the same year test 3 gives −0.97, because the outturn is −5.07.

### Why the debt is « non calculable »

The debt of a year holds the deficits of all the years before. The gap of its ratio to a plan adds
the gaps of the earlier years, the growth of GDP in euros, which divides the debt, and the changes
of the statistical base. So a law that votes exactly the balance of the plan can still have a gap of
the debt, and this gap says nothing about the vote. Test 3 shows the gap of the debt, because it
asks what happened and not what a law decided.

## Rule B: « non calculable »

[Rule B](test_3_execution.md#rule-b-the-arithmetic-of-the-debt) asks whether the primary balance
keeps the debt ratio stable. Its inputs for year t are the interest, the primary balance and GDP in
euros, for general government. No table of the site holds the forecasts of these three amounts
made for the voted budget. The budget of the State does not replace them, because its interest and
its balance are in another world: cash, and the State alone.

The rule becomes calculable for the vote if these three forecasts are published with the budget and
then typed into the tables of the site.

## Rule C: the forecasts of the budget

[Rule C](test_3_execution.md#rule-c-the-realism-of-the-forecasts) compares each forecast of the
budget with what happened. It is the same in tests 2 and 3, figure for figure, because a forecast is
made once, before the vote.

Example: the bill for 2025 forecast a growth of 1.1 %, and the realised growth is 0.804518 %. The
error is 0.804518 − 1.1 = −0.295482 point (`budget_growth_forecasts`, year 2025, source
`resf-plf-2025`, p. 47 of the PDF file).
