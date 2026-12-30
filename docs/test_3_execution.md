# Test 3: the execution

Test 3 asks whether what happened is consistent with the public finances of the country. It applies
three rules to the outturn of each closed year:

- rule A: did the balance and the debt follow the commitments of the State?
- rule B: was the primary balance high enough to keep the debt ratio stable?
- rule C: were the forecasts of the budget close to what happened?

[Test 2](test_2_voted_budget.md) applies the same rules to the vote. The signs, the missing values
and the worlds are in the [common rules](tests_common_rules.md).

Every chart of test 3 is in national accounts: general government (`S13`: the State, its agencies,
the local authorities and social security) for rules A and B, the whole economy for the growth of
rule C. A year is closed when `is_forecast` of `macro_fr` is false: AMECO gives its forecasts in the
same series, and a forecast is not an outturn.

## Inputs of each rule

| Rule | Inputs for the outturn | Result |
| --- | --- | --- |
| A, balance | outturn: `macro_fr`, `net_lending`, `pct_gdp`, source `ameco-net-lending`; planned: `fiscal_commitments`, `net_lending`, `pct_gdp` | calculable from 2002 |
| A, debt | outturn: `macro_fr`, `gross_debt`, `pct_gdp`, source `ameco-gross-debt`; planned: `fiscal_commitments`, `gross_debt`, `pct_gdp` | calculable from 2002 |
| A, net primary expenditure | planned: `fiscal_commitments`, `net_primary_expenditure_growth` and `net_primary_expenditure_growth_council` | « non calculable »: no table holds the outturn |
| B | `macro_fr`: `interest_expenditure` (`eur`) and `primary_balance` (`pct_gdp`), source `ameco-net-lending`; `gdp` (`eur`), source `ameco-gdp`; `gross_debt` of `S13` (`eur` and `pct_gdp`), source `insee-debt-sector` | calculable from 1979 |
| C, growth | `budget_growth_forecasts`: `forecast_growth`, `realised_growth`, `growth_gap` | calculable for the budget years 1999 to 2025 |
| C, revenue | `legislative_texts`: `LFI` and `Exécution` | calculable for 2013 to 2025, shown by [test 1](test_1_vote_and_execution.md#revenue) |

Each series is selected by its `source_id`, because `macro_fr` holds rows of Insee and of AMECO with
the same indicator and unit.

## Rule A: the commitments

```text
deviation(t) = outturn(t) - planned(t)                        points of GDP
```

The rule covers two indicators, `net_lending` and `gross_debt`, because these are the two figures
that both the plans and the outturn give. The tables join on `indicator` and `unit`: they use the
same names, and `macro_fr` also holds the two indicators in euros. The growth that the plans forecast
(`real_growth`) is not used here, because rule C reads the forecast of the budget itself.

### The plan of a year

The planned value of an indicator for year t is the one of the latest document of
`fiscal_commitments` that gives this indicator for year t and is dated strictly before 1 October of
year t − 1. This day is the cut.

- **One plan for each indicator.** Some documents give year t for the growth only: the document of
  January 2001 for 2002, and the progress report of April 2026 for 2027 to 2029. They do not replace
  the plan of the balance or of the debt, because they give no value for it.
- **Two planned values in one computation come from one document**: the latest before the cut that
  gives both, else the result is « non calculable ». Reason: the figures of a document form one
  scenario, and a mix of two documents is a scenario that nobody planned. No rule of this page needs
  this today: rule A computes one deviation for each indicator, and rules B and C read no value of
  this table. In the tables the balance and the debt come from the same document in each year,
  except 2002: its balance is from December 1998 and its debt from January 2001, which gives no
  balance for 2002.
- **Which documents count.** Those whose `commitment_type` is `stability_programme`,
  `programming_law` or `medium_term_plan` (the plan and its progress reports). In each, the State
  sets targets for several years. The list is closed, and a new type counts only when this page adds
  it. The type `finance_law` of the same table does not count: it is the balance that a finance
  law voted, a vote and not a plan.
- **Why a cut.** A document that comes after the budget bill did not guide it. It can repeat the
  figures of the bill, and the rule would then compare the budget with itself.
- **Why 1 October.** The bill of year t is filed *"au plus tard le premier mardi d'octobre"* of year
  t − 1 (LOLF, article 39, [version quoted](tests_common_rules.md#version-of-the-lolf)), and 1
  October is the earliest day that this can be. The cut is the same each year, so it does not move
  with a late bill, such as the bill for 2025, filed on 10 October 2024. The exact day weighs little:
  no document of the table is from August or September.
- **A programme with two scenarios.** Eight programmes, from December 1998 to November 2007, give
  two scenarios of growth. The plan is the figure of the scenario with the lower growth. Reason: it
  is the cautious one, and the Commission takes it as the reference scenario in its assessments of
  the programmes of December 2006 and November 2007. The government can prefer the other one: the
  programme of January 2001 calls it the objective. The page [Methods](methods.md), section "Plans
  of the State against votes and outturns", lists the eight programmes.
- **What the cut leaves out.** A document dated between the cut and the vote is not the plan of the
  next year. The plan of October 2024 is an example. It gives −5.0 for 2025, which is the balance of
  the budget bill itself (`resf-plf-2025`, p. 59 of the PDF file). With this plan the deviation of
  2025 would be −0.07 instead of −0.97, and the change from the programme of April 2024 would not
  show. The progress report of April 2025 then replaces it for 2026, so the plan of October 2024 is
  the plan of no year. A programming law voted in December is not the plan of the next year either.
- **How the cut reads the dates.** `document_date` is the date of the law for a programming law, and
  the first day of the month for the other documents that count. The plan of October 2024 has the
  date 2024-10-01, the day of the cut for 2025, so the comparison is strict: a document of that day
  is not taken. A strict cut on the first day of a month needs only the month of a document, so the
  days that are not known change no result.
- **Never an estimate.** The files of the Commission also give the year before each programme, which
  is an estimate and not a target. The cut leaves these rows out by itself, because a document dated
  before 1 October of t − 1 comes before year t starts.

The first year is 2002, because no document of the table dated before the cut gives `net_lending` or
`gross_debt` for an earlier year. The site shows the document and its date for each planned value,
because a plan can be old: the plan of 2021 is the programme of April 2019, and the plan of 2002 is
the balance of December 1998 and the debt of January 2001.

### The outturn

The outturn is the latest release of AMECO, not the first estimate of the year, because no table
holds the first estimates. A later release can revise a past year and its deviation, so the site
gives the date of the release (30 November 2026 for the examples of this page). The source is AMECO
and not Insee, because rule B takes the primary balance and GDP from the same release.

Example: 2025.

| Indicator | Outturn (`macro_fr`, 2025) | Planned (`fiscal_commitments`, target year 2025, source `stability-programme-france-2024`) | Deviation |
| --- | --- | --- | --- |
| `net_lending` | −5.06818 (`ameco-net-lending`) | −4.1 (p. 66, tableau 2A) | −5.06818 − (−4.1) = −0.97 |
| `gross_debt` | 115.68192 (`ameco-gross-debt`) | 113.1 (p. 69, tableau 4) | 115.68192 − 113.1 = +2.58 |

The deficit is 0.97 point of GDP larger than planned, and the debt 2.58 points higher.

**Limits.** The deviation of the debt adds the gaps of the earlier years, so it is not the result of
one budget. A deviation also holds the changes of the national accounts since the plan, because the
plan uses the definitions of its time and the outturn those of today. The rule says how far the
outturn is from the plan, not why.

## Rule B: the arithmetic of the debt

The debt ratio is the debt divided by GDP. Interest makes it rise, and growth makes it fall. The
rule computes the primary balance (the balance without the interest) that keeps the ratio at its
level of the year before, and compares the actual primary balance with it:

```text
r(t)   = interest(t) / debt(t-1)                              fraction
g(t)   = GDP(t) / GDP(t-1) - 1                                fraction, GDP at current prices
pb*(t) = d(t-1) × (r(t) - g(t)) / (1 + g(t))                  per cent of GDP
gap(t) = pb(t) - pb*(t)                                       points of GDP
```

`d` is the debt ratio and `pb` the primary balance, both in per cent of GDP. `r` and `g` are fractions
(0.02 for 2 %), because a percentage in their place gives a result that is wrong by a factor of 100.

The formula comes from the change of the debt. The debt of a year is the debt of the year before,
plus the interest, minus the primary balance. Divided by GDP, this is
`d(t) = d(t-1) × (1 + r(t)) / (1 + g(t)) - pb(t)`, and `pb*` is the `pb` that gives `d(t) = d(t-1)`.

A gap below zero means that the primary balance was too low to keep the ratio stable, and a gap
above zero that it was higher than needed.

Example: 2025 (`macro_fr`).

| Input | Value | Row |
| --- | --- | --- |
| Interest of 2025 | 65,720,900,000 euros | 2025, `interest_expenditure`, `eur`, `ameco-net-lending` |
| Debt at the end of 2024 | 3,306,097,000,000 euros | 2024, `gross_debt`, `S13`, `eur`, `insee-debt-sector` |
| GDP of 2025 | 2,991,055,900,000 euros | 2025, `gdp`, `eur`, `ameco-gdp` |
| GDP of 2024 | 2,935,236,200,000 euros | 2024, `gdp`, `eur`, `ameco-gdp` |
| Debt ratio of 2024 | 112.6 | 2024, `gross_debt`, `S13`, `pct_gdp`, `insee-debt-sector` |
| Primary balance of 2025 | −2.87093 | 2025, `primary_balance`, `pct_gdp`, `ameco-net-lending` |

```text
r   = 65,720.9 / 3,306,097                         = 0.019879
g   = 2,991,055.9 / 2,935,236.2 - 1                = 0.019017
pb* = 112.6 × (0.019879 - 0.019017) / 1.019017     = 0.095
gap = -2.871 - 0.095                               = -2.97
```

The primary balance of 2025 is 2.97 points of GDP below the one that keeps the ratio stable. The
ratio rose by 3.1 points, from 112.6 to 115.7 (2025, same series).

### Series and years

- **The debt is the Insee series in every year**, and the other inputs are AMECO. The Insee series is
  in one base (national accounts, base 2020) for the whole period. The AMECO debt (`gross_debt`,
  source `ameco-gross-debt`) is the same to the nearest 0.1 billion euros from 1995, but it is 6.1 to
  18.5 billion above from 1978 to 1994, and `gross_debt_linked` joins former definitions. A change of
  base inside the series would read as a change of the debt, so a year is never filled with AMECO.
- **The national accounts before 2019 are back cast**: Insee computed the past years again in base
  2020
  ([Insee, fiche méthodologique n° 17](https://insee.fr/fr/metadonnees/source/fichier/fichemethodo17_B2020_retropolation.pdf)).
- **The interest is the AMECO series**, `interest_expenditure` of `S13` from `ameco-net-lending`
  (code `UYIGE`, « Interest: general government », under the definition of the excessive deficit
  procedure). In the AMECO release of 30 November 2026 it equals the interest `D.41` of Insee in
  each year from 1995 to 2025
  ([table 3.201](https://www.insee.fr/fr/statistiques/8988845)); from 1978 to 1994 the two differ
  by at most 0.17 billion euros (1993). The 64.7 billion euros that Insee gives for 2025 in
  [Insee Première n° 2106](https://www.insee.fr/fr/statistiques/8997691) is another measure,
  without the correction for financial intermediation services indirectly measured
  (« hors correction Sifim »). With the correction it is 65.7. The choice does not change the gap:
  the primary balance is the net lending plus the interest (AMECO `UBLGI`,
  « net lending excluding interest », is `UBLGE` plus `UYIGE` in the file), so for the same net
  lending another interest moves `pb` and `pb*` by the same amount. With 64.7 in 2025 and the net
  lending kept, `pb` is −2.905, `pb*` is 0.061 and the gap is still −2.97.
- **The first year is 1979**, because `r` and `pb*` need the debt of the year before, and the Insee
  debt starts in 1978.

### What the rule ignores

The debt also changes for reasons that are not in the balance of the year, for example a loan that
the State gives, a share that it sells, cash that it keeps or a debt that it takes over. These are
the stock-flow adjustments. The rule ignores them, because it asks about the primary balance only.
Their size is the part of the change that the gap does not explain:

```text
adjustment(t) = d(t) - d(t-1) + gap(t)
```

Example: 115.7 − 112.6 + (−2.97) = +0.1 point in 2025, so the gap explains almost all of the rise.

- Before 1996 the adjustments raise the debt in most years: 1.2 points of GDP a year on average from
  1979 to 1995, with a maximum of 3.6 in 1982, against 0.2 on average from 1996 to 2025. In these
  years the gap explains less of the change of the ratio. A later year can have a large one too:
  about 5 points in 2009.
- In 1995 the debt rose much more than the deficit (adjustment of about 2.8 points). That year, the debt
  of the structures that took over the impaired assets of the Crédit Lyonnais is added to the public
  debt: the Établissement public de financement et de restructuration (EPFR), created by the law
  n° 95-1251 of 28 November 1995, and the Consortium de réalisation (CDR). In an article of 1999,
  Insee put this debt at 186 billion francs at the end of 1995, 2.4 % of the GDP of that year, and
  counted in the balance of 1995 a capital transfer of 45.5 billion francs (0.6 % of GDP) for the
  same operation
  ([Insee, Économie et Statistique n° 321-322, encadré 3, p. 38](https://www.insee.fr/fr/metadonnees/source/fichier/cmptes_natio_sect_instit.pdf)).
  What is counted in the balance is in the gap and not in the adjustment. The State bears the losses
  ([Cour des comptes](https://www.ccomptes.fr/sites/default/files/EzPublish/SyntheseInterventionEtatCriseSecteurFinancier.pdf)).
  The page marks the year « 1995 : Crédit lyonnais » on the chart and gives no share of the
  adjustment of 1995.

A stable ratio is a point of comparison, not a target that this site sets.

## Rule C: the growth forecasts

```text
gap(t) = realised(t) - forecast(t)
```

The rule is the same for tests 2 and 3, because the forecast is that of the bill as filed, before
the vote; the government can change it during the debate. It has two parts, in two worlds, so they
are never on one chart.

**Growth**, in points of growth, national accounts. `budget_growth_forecasts` gives the growth of GDP
in volume that each budget bill relied on. Its column `growth_gap` is `realised_growth` minus
`forecast_growth`. The forecast is the one of the bill and not of the stability programme, because
the budget is built on it. The realised growth is the latest release of AMECO, as in rule A. The page
[Methods](methods.md), section "Growth forecasts of the budget bills", says how each forecast is
read.

Example: 2025 (`budget_growth_forecasts`, year 2025, source `resf-plf-2025`, p. 47 of the PDF file).
The bill forecast 1.1 and the realised growth is 0.804518, so the gap is 0.804518 − 1.1 =
−0.295482 point: the growth was 0.3 point lower than forecast.

- A budget year from 1999 to 2025 with no row is « non calculable », because an empty place reads as
  a gap of zero.
- The date of the forecast of 1999, 8 October 1998, is an upper bound, because no record of the
  filing date of that bill was found. The site says so next to the date.

**Revenue**, in euros, budget accounting of the State. The voted revenue is the forecast of the
revenue, and the gap is the `gap_eur` of [test 1](test_1_vote_and_execution.md#revenue). The site
computes it once, on the page « Recettes et solde budgétaire », and the pages of tests 2 and 3 link that page,
because a second computation can give a second value.

Example: `legislative_texts`, 2024, `Total recettes nettes du budget général`. `LFI` is
371,186,054,273.45 euros and `Exécution` 348,890,901,383.75, so the gap is −22,295,152,889.70
euros, or −6.0 % of the forecast.
