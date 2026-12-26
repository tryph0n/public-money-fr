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
gap_pct = gap_eur / voted × 100
```

- `voted` and `executed` are the stages of `state_budget_lines` with these names, with
  `credit_type` `CP`. CP are the payments of the year. Commitment credits (AE) can cover several
  years, so their gap does not say what the year cost.
- `voted` is the initial finance law. The amending laws of the year are not in it, because the test
  compares with the first vote of the year. They are a step of the
  [path](#path-from-the-voted-to-the-opened-credits).
- The grain is the programme, because *"Les crédits sont spécialisés par programme ou par
  dotation"* (LOLF, article 7, II,
  [text published by the Senate](https://www.senat.fr/reglement/pouvoirs_publics75.html)): the
  money of one programme cannot pay for another without a formal act. A figure by mission is the
  sum of its programmes.
- The title group separates the staff costs (`T2`) from the other titles (`other`). An amount with
  no title in the file is `unsplit`: a programme with an `unsplit` amount is compared on its total
  only.
- `gap_eur` and `gap_pct` are « non calculable » when `voted` or `executed` has no row, and
  `gap_pct` also when `voted` is zero ([missing values](tests_common_rules.md#missing-values)).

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
pay (money given to the State for a set use), and `voted` does not, because the finance law gives
them apart. So a part of the gap of some programmes is money that came with its own revenue:
programme 203, « Infrastructures et services de transports », has in 2024 a gap of 4,217.9 million
euros between 4,381.0 voted and 8,598.9 executed, with 4,562.8 of `funds_attached`.

### Budget parts of each year

A total names the budget parts that it covers, and compares only the parts that both stages hold
in that year. Reason: a total over a part that a year lacks reads as a cut.

| Stage | Budget général (`BG`) | Loan accounts (`CCF`) | Special accounts (`CAS`) | Annex budgets (`BA`) |
| --- | --- | --- | --- | --- |
| `voted` | 2010 to 2025 | 2010 to 2025 | 2010 to 2025, except 2015 | 2010 to 2025, except 2015 |
| `executed` | 2010 to 2025 | 2010 to 2025 | 2010 to 2025 | 2017 to 2025 |
| the five stages of the path, and `opened` | 2023 to 2025 | 2023 to 2025 | 2023 to 2025 | 2023 to 2025, without `carried_over` and `funds_attached` |

So a series from 2010 to 2025 over the same parts is the budget général, alone or with the loan
accounts. In 2010, 26 programmes of the budget général have an `executed` amount and no `voted`
one, because amending laws opened them during the year: their gap is « non calculable ». The reason
of each empty cell is on the page [Coverage and quality](_generated/coverage.md) and in the section
[Voted 2010, 2015 and 2023](state_budget_model.md#4-stages) of the State budget model.

## Revenue

The same two formulas compare the voted revenue, which is a forecast, with the collected revenue:

```text
gap_eur = collected - voted
gap_pct = gap_eur / voted × 100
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
−17.6 %, which is the gap of nothing.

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
gap_pct  = gap_etpt / voted × 100
```

Example: programme 176 in 2023 (`state_employment`, year 2023, programme 176): `voted` 151,019.79
and `executed` 149,687.47, so the gap is −1,332.32 ETPT, or −0.9 %.

- The two stages exist together from 2017 to 2023. For the other years the gap is « non calculable »;
  the page [Staff sources](staff_sources.md) gives the reason of each.
- An ETPT is not a person: one person who works half of the time for the whole year, or full time
  for half of the year, is 0.5 ETPT.
- The figure of a programme is its voted staff, not a ceiling. Parliament votes the ceilings of jobs
  by ministry for the budget général (*"Ces plafonds sont spécialisés par ministère"*, LOLF, article
  7, III) and by annex budget, so the site writes « plafond » for these only.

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
  `Tax refunds and relief`), because the State pays them for the local authorities. Until 2022 the
  source deducts them from the tax revenue too. So for 2013 to 2022 the chart adds the line
  `Remboursements et dégrèvements d'impôts locaux` of `legislative_texts` back to the taxes: this
  line equals the executed CP of programme 201, and the chart keeps one rule for all its years. For
  2022: 323,283.6 + 6,982.2 = 330,265.8 million euros.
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
- It still catches a missing flow: the smallest flow that is not zero in these years is 7.5 million
  (`Solde des Budgets annexes`, 2021).
- It is about one hundred-thousandth of the total of a year, below the last digit that a chart in
  billion euros shows.
