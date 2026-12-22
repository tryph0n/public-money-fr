# Staff sources

The table `state_employment` holds the staff of the State in full-time equivalents worked (ETPT)
by programme, year and stage. This page says, for each year from 2010 to 2025 and each stage,
which file gives the rows or why the table has none. The reasons are not in the data, so the
page is written by hand. The rules of the load are in the [State budget model](state_budget_model.md)
and in the [methods](methods.md); the sources are in the [data catalogue](catalogue.md); the row
counts are on the page [Coverage and quality](_generated/coverage.md).

The stages are `bill` (the column of the bill), `amendments` (the amendments to the bill),
`voted` (the finance law) and `executed` (the staff of the settlement, from the settlement files
and the annual performance reports). A year of the table is loaded for the general budget (`BG`)
and for the annex budgets (`BA`); the programmes of the special accounts and the loan accounts
are not loaded. The unit of each file is proved in the change note of its source, in the dataset
card.

"None" means that no file is registered. The search for the files of the years with none was done
on 27 November 2026 on `data.economie.gouv.fr` and `data.gouv.fr`
([issue 148](https://github.com/tryph0n/public-money-fr/issues/148)); it does not prove that no
source exists. A bill is the stage `bill`, never `voted`.

| Year | Stage | File (manifest id) | Rows, or the reason why there are none |
| --- | --- | --- | --- |
| 2010 | `bill` | none | No row: no staff file of the year (see `voted`). |
| 2010 | `amendments` | none | No row: no staff file of the year (see `voted`). |
| 2010 | `voted` | none | No row. No staff file known (search of 27 November 2026, issue #148). The 2011 file has a field `etplf_2010`, the previous year, which is not loaded because it leaves out staff that the law counts: it sums to 1,995,676 ETPT, against 2,007,291 in article 39 of the finance law for 2010 (-11,615; tolerance 568). Programmes 185 and 209 are 0 on every record, but the budget report of the Senate gives them 1,236 and 2,667 ETPT. Programmes 139, 140 and 230 are 1,252, 6,171 and 274 ETPT below the bill for 2010; the probable cause is that the field leaves out the trainee posts removed in September 2010, which the law still counts for eight months (7,646 ETPT; their ministry is 7,647 ETPT below the law), but no source found states it. |
| 2010 | `executed` | none | No staff file known (search of 27 November 2026, issue #148). |
| 2011 | `bill` | `voted-2011-staff` | 52 rows (52 BG, 0 BA). Column of the bill of the same file as `voted`. |
| 2011 | `amendments` | `voted-2011-staff` | 52 rows (52 BG, 0 BA). Column of the amendments of the same file as `voted`. |
| 2011 | `voted` | `voted-2011-staff` | 52 rows (52 BG, 0 BA). Dataset `loi-de-finances-initiale-2011-emplois-temps-plein`, field `etplf`; general budget only. No file gives the annex budgets of 2011. |
| 2011 | `executed` | none | No staff file known (search of 27 November 2026, issue #148). |
| 2012 | `bill` | `voted-2012-staff-bg`, `voted-2012-staff-ba` | 55 rows (52 BG, 3 BA). Column of the bill of the same file as `voted`. |
| 2012 | `amendments` | `voted-2012-staff-bg`, `voted-2012-staff-ba` | 55 rows (52 BG, 3 BA). Column of the amendments of the same file as `voted`. |
| 2012 | `voted` | `voted-2012-staff-bg`, `voted-2012-staff-ba` | 55 rows (52 BG, 3 BA). Datasets `lfi-2012-dotation-bg-en-etp-par-programme` and `lfi-2012-dotation-ba-en-etp-par-programme`, field `etplf`. |
| 2012 | `executed` | none | No staff file known (search of 27 November 2026, issue #148). |
| 2013 | `bill` | `voted-2013-staff-bg`, `voted-2013-staff-ba` | 57 rows (54 BG, 3 BA). Column of the bill of the same file as `voted`. |
| 2013 | `amendments` | `voted-2013-staff-bg`, `voted-2013-staff-ba` | 57 rows (54 BG, 3 BA). Column of the amendments of the same file as `voted`. |
| 2013 | `voted` | `voted-2013-staff-bg`, `voted-2013-staff-ba` | 57 rows (54 BG, 3 BA). Datasets `lfi-2013-dotation-bg-en-etp-par-programme` and `lfi-2013-dotation-ba-en-etp-par-programme`, with the correction of the section {ref}`Voted 2013 <voted-2013>`. |
| 2013 | `executed` | none | No staff file known (search of 27 November 2026, issue #148). |
| 2014 | `bill` | `voted-2014-staff-bg`, `voted-2014-staff-ba` | 59 rows (56 BG, 3 BA). Column of the bill of the same file as `voted`. |
| 2014 | `amendments` | `voted-2014-staff-bg`, `voted-2014-staff-ba` | 59 rows (56 BG, 3 BA). Column of the amendments of the same file as `voted`. |
| 2014 | `voted` | `voted-2014-staff-bg`, `voted-2014-staff-ba` | 59 rows (56 BG, 3 BA). Datasets `lfi-2014-dotation-en-etpt-par-programme-du-budget-general-...` and `lfi-2014-dotation-en-etpt-par-programme-des-budgets-annexes-...`, field `etpt_lf`. |
| 2014 | `executed` | none | No staff file known (search of 27 November 2026, issue #148). |
| 2015 | `bill` | none | No row: the vote of the year comes from the files of 2016, which give the vote only (see `voted`). |
| 2015 | `amendments` | none | No row: the vote of the year comes from the files of 2016, which give the vote only (see `voted`). |
| 2015 | `voted` | `voted-2016` | 52 rows (50 BG, 2 BA). Files `LFI2016-ETP-BG-Programme.csv` and `LFI2016-ETP-BA-Programme.csv`, column `ETPLF 2015`, the previous year, by action and job category, summed by programme. No staff file of the finance law for 2015 is known (search of 27 November 2026, issue #148), and `state_budget_lines` makes the same choice for 2015. The column uses the programme codes of 2016. |
| 2015 | `executed` | none | No staff file known (search of 27 November 2026, issue #148). |
| 2016 | `bill` | `voted-2016` | 52 rows (50 BG, 2 BA). Column of the bill of the same file as `voted`. |
| 2016 | `amendments` | `voted-2016` | 52 rows (50 BG, 2 BA). Column of the amendments of the same file as `voted`. |
| 2016 | `voted` | `voted-2016` | 52 rows (50 BG, 2 BA). Files `LFI2016-ETP-BG-Programme.csv` and `LFI2016-ETP-BA-Programme.csv`, column `ETPLF`, by action and job category, summed by programme. |
| 2016 | `executed` | none | No staff file known (search of 27 November 2026, issue #148). |
| 2017 | `bill` | `voted-2017` | 52 rows (50 BG, 2 BA). Column of the bill of the same file as `voted`. |
| 2017 | `amendments` | `voted-2017` | 52 rows (50 BG, 2 BA). Column of the amendments of the same file as `voted`. |
| 2017 | `voted` | `voted-2017` | 52 rows (50 BG, 2 BA). Files `LFI2017-ETP-BG-Programme.csv` and `LFI2017-ETP-BA-Programme.csv`, column `ETPLF`, by action and job category, summed by programme. |
| 2017 | `executed` | `execution-2017` | 51 rows (49 BG, 2 BA). File `PLR2017-Exec-Min_T2_HT2_ETPT-BG_BA.csv`, column `EXEC ETPT 2017 RAP 2017`. |
| 2018 | `bill` | `voted-2018` | No row: the file gives one column, the voted law, and no bill or amendments. |
| 2018 | `amendments` | `voted-2018` | No row: the file gives one column, the voted law, and no bill or amendments. |
| 2018 | `voted` | `voted-2018` | 51 rows (49 BG, 2 BA). File `LFI_2018_T2_HT2-ETPT-BG_CAS_CCF_BA_PROG_MIN.csv`, one ETPT column. |
| 2018 | `executed` | `execution-2018-staff` | 51 rows (49 BG, 2 BA). Dataset `projet-de-loi-de-reglement-2019-plr-2019`, field `exec_etpt_2018_rap_2018`. |
| 2019 | `bill` | `plf-2019-bill` | 51 rows (49 BG, 2 BA). File `PLF 2019 budget de l’État - décompte des emplois équivalent temps plein (ETP) par ministère.csv` (by programme, although its title says by ministry), column `ETPT PLF 2019`. 126 of its 177 rows have an empty cell and give no row. Compared with article 43 of the bill. |
| 2019 | `amendments` | `voted-2019-staff` | No row: the file gives one column, the voted law, and no bill or amendments. The voted 2019 dataset gives `voted` only. |
| 2019 | `voted` | `voted-2019-staff` | 51 rows (49 BG, 2 BA). Dataset `loi-de-finances-initiale-pour-2019-lfi-2019`, field `etpt_lfi_2019`. The other dataset of the year (`...-2019-lfi-2019-1`) holds credits only. |
| 2019 | `executed` | `execution-2019` | 51 rows (49 BG, 2 BA). Sheet of `PLR2019-emplois.xls`, column `ETPT EXEC`. |
| 2020 | `bill` | `plf-2020-bill` | 51 rows (49 BG, 2 BA). File `PLF_2020_Emplois.csv`, column `etp`, which is in ETPT. Programme 112 is a published 0 and gives a row of 0. Compared with article 42 of the bill. |
| 2020 | `amendments` | `voted-2020` | No row: the file gives one column, the voted law, and no bill or amendments. |
| 2020 | `voted` | `voted-2020` | 51 rows (49 BG, 2 BA). File `LFI2020-Emplois.csv`, one ETPT column. |
| 2020 | `executed` | `execution-2020` | 52 rows (50 BG, 2 BA). Sheet of `PLR2020-emplois.xls`, column `ETPT EXEC`. |
| 2021 | `bill` | `plf-2021-bill` | 51 rows (49 BG, 2 BA). File `PLF_2021_emplois.csv`, column `ETPT PLF`. Programme 192 is a published 0 and gives a row of 0. Compared with article 37 of the bill. |
| 2021 | `amendments` | `voted-2021` | No row: the file gives one column, the voted law, and no bill or amendments. |
| 2021 | `voted` | `voted-2021` | 50 rows (48 BG, 2 BA). File `LFI2021-Emplois.csv`, one ETPT column. |
| 2021 | `executed` | `rap-synthese-2021` | 50 rows (48 BG, 2 BA). Sheet `Emplois` of the RAP synthesis workbook, rows of kind `Programme`, column `Réalisation (5)`. The cell of programme 352 is empty in the file, so it gives no row. |
| 2022 | `bill` | `plf-2022-bill` | 51 rows (49 BG, 2 BA). File `PLF_2022_emplois.csv`, column `etpt`. Compared with article 24 of the bill. |
| 2022 | `amendments` | `voted-2022` | No row: the file gives one column, the voted law, and no bill or amendments. |
| 2022 | `voted` | `voted-2022` | 51 rows (49 BG, 2 BA). File `LFI2022-Emplois.csv`, one ETPT column. |
| 2022 | `executed` | `rap-synthese-2022` | 51 rows (49 BG, 2 BA). Sheet `Emplois` of the RAP synthesis workbook, rows of kind `Programme`, column `Réalisation (5)`. |
| 2023 | `bill` | `voted-2023-staff` | 50 rows (48 BG, 2 BA). Column of the bill of the same file as `voted`. |
| 2023 | `amendments` | `voted-2023-staff` | 50 rows (48 BG, 2 BA). Column of the amendments of the same file as `voted`. |
| 2023 | `voted` | `voted-2023-staff` | 50 rows (48 BG, 2 BA). Dataset `etpt-par-ministere-mission-programme-pour-le-bg-et-les-ba-lfi-2023`, field `etpt_lfi_2023`, by job category, summed by programme. |
| 2023 | `executed` | `rap-synthese-2023` | 49 rows (47 BG, 2 BA). Sheet `Emplois` of the RAP synthesis workbook, rows of kind `Programme`, column `Réalisation (5)`. The cell of programme 147 is empty in the file, so it gives no row. |
| 2024 | `bill` | none | No row: no staff file of the year (see `voted`). |
| 2024 | `amendments` | none | No row: no staff file of the year (see `voted`). |
| 2024 | `voted` | none | No row. No staff file known (search of 27 November 2026, issue #148). The datasets `plf-2024-*` hold no staff column. |
| 2024 | `executed` | `rap-synthese-2024` | 51 rows (49 BG, 2 BA). Sheet `Emplois` of the RAP synthesis workbook, rows of kind `Programme`, column `Réalisation (5)`. |
| 2025 | `bill` | none | No row: no staff file of the year (see `voted`). |
| 2025 | `amendments` | none | No row: no staff file of the year (see `voted`). |
| 2025 | `voted` | none | No row. No staff file known (search of 27 November 2026, issue #148). The datasets `plf25-*` and `plf-2025-performance` hold no staff column. |
| 2025 | `executed` | `rap-synthese-2025` | 46 rows (44 BG, 2 BA). Sheet `Emplois` of the RAP synthesis workbook, rows of kind `Programme`, column `Réalisation (5)`. The cells of programmes 147, 149, 151, 181, 185 and 209 are empty in the file, so they give no row. |

## Files and columns that the table does not load

- A column of the previous year is not loaded, because each year is read from its own file and
  these columns restate the year before, with values that can differ (general budget: 2011,
  1,962,343 in its own file and 1,961,269 in the file of 2012; 2012, 1,922,505 and 1,899,207
  after the correction of a factor of 10; 2013, 1,903,061 and 1,903,051; 2016, 1,908,233 and
  1,908,105): `etplf_2011` (records of 2012), `etplf_2012` (2013), `etpt_lf_2013` (2014),
  `ETPLF 2016` (files of 2017) and `Réalisation (2)` (RAP sheets). There are three exceptions.
  The column `ETPLF 2015` of the files of 2016 gives voted 2015, because the year has no file
  of its own. The field `etplf_2010` of the records of 2011 is not loaded for 2010, because it
  leaves out staff that the law counts (see the row of 2010 above). The field `etplf_2011` of
  the annex budget records of 2012 (12,097 ETPT, against 12,118 in article 86 of the finance law
  for 2011) is not loaded, although the annex budgets of 2011 have no file of their own, because
  `state_budget_lines` reads the credits of 2011 from their own file.
- The RAP column `LFI + LFR (3)`, the voted law plus the amending laws, is not loaded: it is
  not a stage of the table.
- The annex budgets of voted 2011 (12,118 ETPT in article 86 of the law) have no file, so the
  table has no `BA` row for 2011.
- The credit datasets of the settlement of 2010 to 2016 (by title, or by mission, ministry and
  spending category) and the `plrg` datasets of 2023 to 2025 hold no staff file; the credit
  datasets of the Cour des comptes of 2012 to 2015 hold credits only.
- The datasets of bills (`plf-2024-*`, `plf25-*`, `plf-2025-performance`) have no staff column.
  `plf-2027-operateurs-emplois-remuneres-par-l-etat` is the staff paid by the operators, not
  the staff of the State.
- A cell that is empty in the file gives no row: the project never reads an empty cell as zero.
  The cases are named in the table above (bill 2019, executed 2021, 2023 and 2025), and the rows of the
  files with no programme code, which are totals, are not loaded.

(voted-2013)=
## Voted 2013

The two datasets of the Direction du budget for 2013 (`lfi-2013-dotation-bg-en-etp-par-programme`
and `lfi-2013-dotation-ba-en-etp-par-programme`) are wrong on the portal data.economie.gouv.fr:

- for the general budget, the field `etplf` is ten times the voted total: it sums to
  19,030,610 on the programme records, against 1,903,061 in the file `LFI 2013 Dotation BG en
  ETP par Ministère .csv` of the Direction du budget by ministry (dataset
  `lfi-2013-dotation-bg-en-etp-par-ministere`), which gives the right totals;
- for the annex budgets, the portal read thousands as decimals (`3.016` for 3,016): the sum is
  1,589.281 against 11,860 in the file by ministry.

The table corrects both. For the general budget, `bill` is `etpplf`, `amendments` is `etpamt`
and `voted` is their sum, as for 2023; `etplf` is not loaded. For the annex budgets, a value with
a fractional part is multiplied by 1,000. The build stops if a sum of the table differs from the
totals of the file by ministry (bill 1,903,453, amendments -392, voted 1,903,061). This
correction is a choice of the project, not a correction by the producer.
The unit of 2013 is proved by the field `etpt_lf_2013` of the records of
2014, which sums to 1,903,051 for the general budget.

## Check of the staff totals

For each year and stage that the table loads and that a document states, the sum of the table
by budget part is compared with the figure of that document:

- `voted`: the ceiling of authorised jobs of the finance law, in ETPT, for each of the general
  budget and the annex budgets, for 2011 to 2023. The figures are those of the
  texts adopted by the assemblies, not of the promulgated texts, which the legal site refused to
  serve to a script.
- `executed`: the staff figure of the settlement bill (the `Exposé général des motifs`, with the
  ETPT of the general budget and of the annex budgets) for 2017 to 2025. The figures of 2017 by
  budget part come from the bill of 2018 (n° 1947); the bill of 2017 (n° 980) gives only the
  State total. The settlement bills of 2021 to 2024 were rejected. The bill of 2025 was rejected
  by the Assemblée nationale on 9 June 2026 and adopted by the Sénat on 22 June 2026; no
  promulgation was found on 21 December 2026. For these years the figure is the one of the bill,
  and the files are the annexes of that bill.

The finance bill has its own ceiling article. The `bill` stage of 2019 to 2022 is compared with
it (articles 43, 42, 37 and 24 of the bills, from the files of the datasets of the bills); the
`bill` stage of the other years and the `amendments` stage are not. The parsers stop, for 2011 to
2014, 2016, 2017 and 2023, when the bill plus the
amendments is not the vote (for the general budget of 2013: when the sums differ from the totals
of the file by ministry).

The general budget and the annex budgets are each compared with their own figure. The voted
2011 is the general budget only: no file gives the annex budgets of 2011, so they are not
compared (the figure of the law, 12,118, is in the file of the figures, with the result "not
comparable").

The voted 2015 has no file of its own, so the check is the only control of its column `ETPLF 2015`,
against article 54 of the finance law for 2015: the general budget sums to 1,889,227 ETPT against
1,889,490 (-263, in the ministries of Écologie, -260, and Intérieur, -3; the cause is not known),
and the annex budgets to 11,609, as in the law. Both are within the tolerance below (1,022 and 9
cells). No original by programme exists to compare the rows with, so only the totals are checked.

The tolerance is 0.50 ETPT for each non-empty cell summed, the rule of the other totals of the
project. A row of the table is one non-empty cell in the files with one column (voted 2018 to
2022, bill 2019 to 2022, executed 2017 to 2020 and the RAP files), and the sum of the non-empty cells of its
programme in the files by action or job category (voted 2011 to 2017 and 2023), so
the number of cells is the number of rows of the file before the sum. For the general budget of
voted 2013 a voted row is the bill plus the amendments, two cells, so it counts two. The 0.50
is the rounding of a cell to the unit of its file, which holds for the files with whole numbers.
The files of voted 2022 and 2023 and of executed 2019 to 2025 give ETPT with decimals, so the
tolerance is looser than needed there. The parsers refuse a cell in scientific notation, so no
total holds one.

The check does not see a missing or doubled programme that is smaller than the tolerance: 10
programmes of the general budget for voted 2013 (up to 1,013 ETPT), 6 to 9 programmes for voted
2011, 2012 and 2014 to 2017 (up to 508), 3 for voted 2023 (up to 55), and programmes of at
most 24 ETPT in the other years. The tests of each parser compare the sums of the raw files with
fixed values.

The figures, with their document, article or page and URL, are in
`tests/fixtures/staff_totals/ceilings.csv`, and `tests/test_staff_totals.py` runs the check on
the files after each change of a parser. It needs the raw files, so the CI, which does not fetch
them, skips it, except for executed 2021 to 2025, whose rows are committed. It also skips on a
file that changed upstream and is not pinned yet.

One total fails: the executed annex budgets of 2018 are 11,010 in the table against 11,002 in the
bill of settlement of 2018, 8 ETPT above. The cause is one programme: programme 613 is 10,431
in the table (the settlement dataset of 2018) and 10,423 in the bill of 2018, and the bill of
2019, which restates 2018, prints 11,010 for the annex budgets of 2018, so the table agrees
with the later document. The test expects this result and names the programme.

The files of voted 2022 and 2023 and of executed 2019 to 2025 give ETPT with decimals, while the
law and the bills give whole numbers by ministry, so these totals differ from the figure by less
than 1 ETPT. One total differs by more and passes the tolerance: the executed general budget of
2019 is 1.19 below the bill (1,919,313.81 against 1,919,315). The difference is in one ministry,
higher education and research (programme 150): 7,039.60 in the file, 7,041 in the bill. Why the
two differ was not found.
