# Methods

This page says how the shared package `core` fetches, parses and checks the source data, and how
the tables of project 2 are computed (from the section Growth forecasts of the budget bills to the
section State stock marts). The page [Public finance](public_finance.md) is the overview of
project 2. The rules of the three tests of project 2 are on the page
[Common rules of the three tests](tests_common_rules.md). The methods of projects 1 and 3 are not
written yet.

## Fetch

Each source has one file in the source manifest (`core/sources/`), and the
[data catalogue](catalogue.md) lists them. `fetch` downloads the files of each source into
`data/raw/<source id>/` and pins the size and the SHA-256 of each file in `sources.lock.json`,
which is committed. A records export of a portal is stored in a fixed order, so its SHA-256
changes only when its records change. A file at a URL (kind `url_file`) whose answer holds the
time of the request is stored without that time (for an Insee SDMX answer, without the
`message:ID` and `message:Prepared` elements of its header), so its SHA-256 changes only when
its data change. A file that a host does not serve to a script (kind
`manual`) is downloaded by hand and checked against the SHA-256 of the manifest. The page
[Pipeline reference](develop.md#fetch-the-sources), section "Fetch the sources", gives the details.

## Parse

{py:mod}`core.parse.decoding` reads a delimited text file in UTF-16, UTF-8 or Windows-1252
(gzip-compressed or not), or in the encoding that its caller gives (ISO-8859-1 for the AMECO
files), with a `;` or `,` delimiter and preamble lines before the header, and
normalises its line ends. It keeps every cell as text, so a code such as `07` never becomes a
number. {py:mod}`core.parse.numbers` reads an
amount as an exact decimal, never as a float, and refuses a text that is not an exact amount
(a scientific notation or a lone `-` included) with an error that names the text, and the
file, the row and the column that the parser passes; the builders of the 2023 State budget and
revenue files read the cells that the producer rounded with `scientific_value` instead, as said
below. `to_euros` converts the amounts of a table to the exact
`amount_eur` type, and refuses an amount with more than 2 decimals. The shared tables store
`amount_eur` as a Parquet `decimal128(18, 2)`; a reader with pandas keeps the type with
`pd.read_parquet(path, dtype_backend="pyarrow")`.
{py:mod}`core.parse.records` reads the records of a data.economie.gouv.fr dataset with exact
amounts and text codes, and fails on a number written with an exponent.
{py:mod}`core.parse.budget_rows` maps the rows that a parser has read to `state_budget_lines`
rows and the label frame, by rules 1 to 3 of the State budget model, and fails on a missing
column, on a programme code that is not three digits and on an amount that is not a number,
with the source, and the row and the column for the last two. The loaders of `state_budget_lines`,
`state_employment`, `state_revenue_lines`, `state_balance_sheet`, `state_monthly` and
`legislative_texts` read each file inside `naming_file` ({py:mod}`core.tables.build`), which adds the name of the file to an
error that does not give it. The place of a bad cell is the one that the reader finds in the file:
the line, counted from 1, for a text file (also after a blank line or a quoted line break), the
row of the sheet for a workbook, the record number, counted from 1, for the records of a portal.
{py:mod}`core.parse.pivot` reads one file of generation G2 (a pivot export with a preamble): the
year of the line `Gestion` must be the expected year, which is the year of the manifest entry or
the year that the parser passes when the entry covers more than one year, and the budget part
comes from the line `Type budget` (`All` and the label of the special accounts and the loan
accounts together, in the bill for 2015, give none). It finds the header by its first cell
`Mission`, gives the header line, the credit type of the line above it (`AE` or `CP`) and the
rows with the column names stripped and in lower case, and fails on a budget part that it does
not know, on a header with no column `Programme`, on a data row whose programme code is not three
digits (a total row), and on an amount in scientific notation, with the file, the line and the
column. The index of the rows is their line in the file, so an error of a later step names the
line too. The layout of each kind of
file is in the [State budget model](state_budget_model.md), section "Layout of the G2 files". The
[State budget model](state_budget_model.md) gives the rules that the parsers of the State budget
files must apply to build the tables `state_budget_lines` and `nomenclature`. {py:mod}`core.tables.execution_2017` parses the 13 files of the
execution 2017 (`execution-2017`): the six files by mission give the budget général, the special
accounts and the loan accounts in AE and in CP, the staff file gives the five annex budgets, and
the files by ministry and the budget général rows of the staff file are checks of the totals.
{py:mod}`core.tables.execution_2018` parses the three records datasets of the execution 2018
(`execution-2018-msn`, `execution-2018-staff` and `execution-2018-min`, whose portal ids say 2019):
the dataset by mission gives the budget général, the special accounts and the loan accounts in AE
and in CP, the staff dataset gives the five annex budgets, and the dataset by ministry and the
other records of the staff dataset are checks of the totals.
{py:mod}`core.tables.voted_2018` parses the two attachments of the voted budget of 2018
(`voted-2018`): the credits file gives the budget général, the special accounts and the loan
accounts in AE and in CP, the staff file gives the five annex budgets, and its other rows are a
check of the totals. {py:mod}`core.tables.voted_2019` parses the records of the voted budget of 2019
(`lfi-2019-voted`), which give the budget général, the special accounts and the loan accounts, and
the voted staff records of 2019 (`voted-2019-staff`), whose 5 records of `Budgets annexes` give the
annex budgets (title 2 and other titles, in AE and in CP). On the full files, the totals of both
years equal the figures of the finance laws (états B, C and D, as adopted by the Assemblée
nationale).
{py:mod}`core.tables.voted_2020` parses the credits file of the voted budget of 2020
(`voted-2020`), which gives the four budget parts in AE and in CP, and its nomenclature file, which
gives the programme and mission labels (joined on the budget part and the code, because a code is
unique only within a part). Its staff file is read by {py:mod}`core.tables.voted_staff_one_column` for
`state_employment`, not here. The sums equal the finance law as adopted
by the Assemblée nationale (états B, C and D), within 0.50 euro for each non-empty amount cell: the
budget général differs by 1 euro in AE and in CP, and the data keeps the published figures.
{py:mod}`core.tables.voted_2021_2022` parses the credits file of the voted budget of 2021 and 2022
(`voted-2021`, `voted-2022`), which gives the four budget parts in AE and in CP with three stages:
the `PLF` columns give `bill`, the `AMD` columns give `amendments` and the `LFI` columns give
`voted`. The title group comes from the amount column (`T2` or `HT2`), not from `Code Titre`; the
column names are compared with the case ignored and the spaces collapsed, and the year is the year
of the manifest entry, because the file has no year column. The empty lines at the end of the 2021
file give no row. Two checks report and do not stop the load: the row check (the total column
equals the T2 plus the HT2 column, and the vote equals the bill plus the amendments, compared to the
euro) gives the two cells of programme 124 in 2022 (the vote is one euro above the sum, in AE and in
CP) and no other; the title group check against `Code Titre` finds no row that differs. The vote
equals the finance law as adopted by the Assemblée nationale (états B, C and D, texts 538 and 737)
in every part and credit type, except the budget général of 2021, which is one euro above the law
in AE and in CP, within 0.50 euro for each non-empty amount cell.
{py:mod}`core.tables.voted_2023` parses the records of the voted budget of 2023
(`voted-2023-credits`, generation G4), which give the four budget parts in AE and in CP with the
bill (`plf` fields) and the amendments (`amendements` fields). The title group comes from the
amount field (`t2` or `hors_t2`), not from `code_titre`, which is `4.0` on every record, and the
programme code is read as text (`166.0` gives `166`). The `voted` stage is computed: bill plus
amendments of each record, for each title group and credit type, because the six
`*_lfi_2023` fields and the two `check_*` fields of the dataset hold `4.0` on every record; they
are not read. The parser fails when the year in the field names is not the year of the manifest
entry, and the records reader fails on a number with an exponent (none in the stored file). The
computed vote equals the finance law as adopted by the Assemblée nationale (final text n° 51,
états B, C and D) in every part and credit type, with no difference. The computed
vote is also checked, for each programme and credit type, against the `LFI` column of the 2023 annex
files (`Annexe1-Etat_AE-2023.csv` and `Annexe1-Etat_CP-2023.csv` for the budget général,
`Annexe2-Etat_AE-2023.csv` and `Annexe2-Etat_CP-2023.csv` for the CAS and the CCF), summed over the
rows of the programme; the programme code is the three digits at the end of the `Programme` cell.
A programme with no row on one side counts as 0, and a programme whose `LFI` cell is in scientific
notation (200 in Annexe1, 833 in Annexe2) is not comparable and is listed with its cell. The check
reports and does not stop the load: the vote is loaded as published. On the stored files it finds
no difference.
{py:mod}`core.tables.execution_plr` parses the execution 2019 and 2020 (`execution-2019`,
`execution-2020`): the sheet `Credits` of each credits workbook (`.xls`, read with the engine
`python-calamine`) gives the four budget parts in AE and in CP, and the nomenclature workbook of
the year gives the programme and mission labels. The 8 footer rows of the 2020 sheet give no
row; its two total rows are a check of the sums (0.50 euro for each non-empty amount cell). The
sums of the other parts and credit types equal the settlement laws as adopted by the
Assemblée nationale, within 0.50 euro for each cell; the AE of the budget général (2019 and
2020) and the AE and CP of the annex budgets of 2020 differ from the law for some programmes,
and the data keeps the published figures.
{py:mod}`core.tables.rap_synthese` parses the executed stage of 2021 and 2022 (`rap-synthese-2021`,
`rap-synthese-2022`), two workbooks that a person downloads by hand (`.xls`, read with the engine
`python-calamine`): the sheet `Crédits` gives the four budget parts in AE and in CP, and the block
of the executed year is found by the second header row, not by a column number. The rows are
committed (`core/sources/rows/`), with the label frame of the programmes (the programme label and the code and label of its mission, for the nomenclature), so a build needs no raw file. An amount cell holds float noise
and is rounded to the cent. In the 2021 file, 20 rows (the budget part BA, the missions XC and XJ,
the programmes 612, 613, 614, 623, 624 and 12 of their actions) give a total that differs from
title 2 plus the other titles; the other titles are rebuilt as the total less title 2 and each
rebuilt row is logged. The 2022 file needs no rebuild. The sums of programmes, actions and sub-actions
equal their parent within 1 euro. The totals of the CAS and the CCF equal the figures of the
settlement bill; the other totals differ from it in a few programmes (by up to 3.1 million euros
for one programme), and the data keeps the figures of the workbooks. Neither bill was adopted: the
Assemblée nationale rejected the 2021 bill in the final reading (3 August 2022), and both chambers
rejected the 2022 bill in first reading (5 June and 3 July 2023), with no final reading.

{py:mod}`core.tables.execution_2010_2012` parses the execution 2010 to 2012 (generation G1): the
records datasets of data.economie.gouv.fr give one credit type each (AE or CP), in the wide shape
(columns `t1` to `t7`) or, for the AE dataset of the budget général of 2011, in the long shape
(`t_categorie`, `valeur`). The year is the single year of the manifest entry. No file has a part
column, so the part comes from the programme code, and a code of a part that the dataset does not
hold fails. The 2012 datasets hold the budget général, the CAS and the CCF together. No annex budget
is executed for these years. `total_general` is not loaded; the parser checks that each wide
record equals the sum of its title cells and fails on a difference. The sums equal the settlement
laws as adopted by the Assemblée nationale (article 4 for the budget général, article 6 for the
special accounts), within 0.50 euro for each non-empty amount
cell, except the AE of the budget général of 2010 and 2012, the CP of the budget général of 2012
and the AE of the CAS of 2010 and 2012,
and the data keeps the published figures.

{py:mod}`core.tables.execution_2013_2016` parses the 12 files by mission of the execution 2015 and
2016 (generation G2; `plr-2015-execution` and `execution-2016`): one file for each year, budget
part (BG, CAS, CCF) and credit type (AE, CP). The year, the part and the credit type come from
the file, and the year must equal the year of the manifest entry. The title columns differ from
file to file (`T4;T7` for the CCF of 2015), so `core.parse.pivot.title_cells_to_long` reshapes
them to one title column. `Total général` is not loaded; the parser checks that each row equals
the sum of its title cells and fails on a difference. The 12 sums equal the settlement laws
(article 4 for the budget général, article 6 for the special accounts) within 0.50 euro for each
non-empty amount cell, except the AE of the budget général of 2015: the file is 16,057.96 euros
under the law (tolerance 749), and the programmes 141, 156 and 181 differ by -17,440.82, -692.92
and +2,065.46 euros. The data keeps the published figures.

The same module parses the 4 files by mission of the execution 2013 and 2014 (`execution-2013` and
`execution-2014`): one file for each year and credit type (AE, CP), with the preamble `Type
budget;All`, so no file gives a part. The part comes from the programme code (700 to 799 is CAS,
800 to 899 is CCF, any other code is BG), a rule that gives the part of the preamble for every
programme of the 12 files of 2015 and 2016. A code from 600 to 699 fails with the file and the
programme, because no annex budget is executed in these files. The programmes 401 to 412 and 414
of 2014 are in budget général missions, so they are BG. The other checks are those of 2015 and
2016. The 12 sums equal the settlement laws (article 4 for the budget général, article 6 for the
special accounts) within 0.50 euro for each non-empty amount cell, except the budget général in AE
and CP of 2013 and 2014, the CAS in AE of 2014 and the CCF in AE of 2014. The programmes that
differ from the law are 19 of the budget général in AE of 2013 (the largest, 156, 203 and 141, by
+6,300.57, +5,456.50 and -3,950.42 euros), programme 178 in CP of 2013 (+15,367.29), 45 programmes
of the budget général in AE of 2014 (the largest, 107, 148 and 501, by +2,942,643.45, +2,315,433.84
and -1,660,000.00), programmes 501 and 102 in CP of 2014 (-1,660,000.00 and +2.53), programme 751
in AE of 2014 for the CAS (+5,627.04) and programme 833 in AE of 2014 for the CCF (-2,240,745.10).
The data keeps the published figures.

{py:mod}`core.tables.voted_2015_2017` parses the 6 files by action and title of the voted 2016 and
2017 (generation G2; `voted-2016` and `voted-2017`): one file for each year and budget part (BG,
CAS, CCF). The columns `AEPLF` and `CPPLF` give `bill`, `AEAMT` and `CPAMT` give `amendments`,
`AELF` and `CPLF` give `voted`, summed over the actions of a programme to the title group (title 2
gives `T2`, the other titles give `other`). The year is the finance-law year, the last year of the
entry, and the preamble must say it, so a file of another year fails. The columns of the year
before (`AELF 2015`, `CPLF 2015` in 2016) are checked to name the year before; the next paragraph
loads them. The parser checks that bill plus amendments equals the vote on each row, in AE and in CP, and
fails on a difference. An amendment of 0 gives a row of 0 and a negative amendment is kept. The 12
voted totals equal the finance laws to the euro (article 58 of the 2016 law and article 51 of the
2017 law for the budget général, état D for the special accounts and the loan accounts).

`parse_voted_year_before` of the same module loads voted 2015, which has no file of its own, from
the columns `AELF 2015` and `CPLF 2015` of the 2016 files of the budget général and the CCF
(`voted-2016`, `LFI2016-BG-Action_Titre.csv` and `LFI2016-CCF-Action_Titre.csv`). It gives `voted`
in AE and in CP, with year 2015, summed over the actions of a programme to the title group; the
columns have no bill and no amendments. The preamble must say 2016, and the columns must name
2015, so a file of another year fails. The CAS file gives no row of 2015 and the parser fails on
it, because its 2015 columns lack programme 762 (2,167,000,000 euros in AE and in CP in état D of
the law), so its sums are below the law. The programmes are those of the 2016 nomenclature, so a
programme that ended in 2015 has no row. A published 0 gives a row of 0: 6 programmes of the
budget général (336, 338, 345, 532, 542 and 551) and 5 of the CCF (811, 812, 813, 854 and 863)
have 0 in AE and in CP; all are in the 2015 law with 0 except programme 345, which état B does
not list. The 4 voted totals equal the 2015 finance law to the euro: article 50 of text n° 459 of
the Assemblée nationale for the budget général (411,138,245,923 euros in AE and 395,570,974,527
in CP) and état D of the same text for the CCF (114,520,656,434 and 114,260,656,434). The files
hold no amount in scientific notation. The Cour des comptes file `RBDE-2015-Ressource-budgetaire-CP.csv`
(`rbde-2015-check`, ODbL, never loaded into a table) is a check of the CP of each programme: the
sum of its column `Crédits CP ouverts par LFI` equals the voted 2015 CP for 116 of the 123
programmes of the budget général and 17 of the 22 of the CCF, and the others have 0 here and no
row there. A test runs this check when the raw files are present and pinned.

{py:mod}`core.tables.bill_2015_2018` parses the 5 files of the bills of 2015 and 2018 by action
and category (generation G2; `plf-2015-bill` and `plf-2018-bill`): in 2015, one file of the
budget général and one file of the special accounts and the loan accounts together, whose part
comes from the programme code (rule 2 of the State budget model); in 2018, one file for each
budget part (BG, CAS, CCF). The columns `AEPLF` and `CPPLF` give `bill`, summed over the actions
and the categories of a programme to the title group, which comes from the first digit of the
category. The columns of the vote of the year before (`AELF 2014` and `CPLF 2014` in 2015, `AELF
2017` and `CPLF 2017` in 2018) are not loaded, and the stage `amendments` stays empty for these
years, because no file gives it. An empty cell gives no row: in 2018, 113 rows have both bill
cells empty and 14 have one, and programme 863 has no row. The programmes with a vote and no row in
the bill files (345, 532 and 542 in 2015; 336, 338, 350, 532, 542, 796, 811 to 813, 854, 868 and
869 in 2018) have no row of 0. The 8 sums equal the totals of the bills to the euro: articles 32
(budget général) and 34 (the special accounts and the loan accounts together) of the bill for
2015 (text n° 2234 of the Assemblée nationale), articles 29 and 31 of the bill for 2018 (text
n° 235). A test runs this check when the raw files are present and pinned. Each bill source is an
entry of `SOURCES` in {py:mod}`core.tables.bill_sources`, with, for each file that the project reads,
a parser and a function that lists its non-empty bill cells (used by the totals check), and gives the
stage `bill` only. The files of the manifest entry with no entry in `files` (for example staff
files that `state_employment` reads) are skipped by the load, and each entry names them in
`skipped`: a test checks that, for each source, the files read and the files skipped have no file
in common and together are the files that the lockfile lists for its manifest entry (the
attachment titles, or `records.json` for a records dataset), and that the files read are not empty,
so that a file added to a manifest and forgotten in the entry fails the tests instead of going
unread. A later bill adds a parser module, a manifest entry and an entry there; a later file
of a registered dataset is added to the manifest entry if the entry does not list it yet, and to
`files` with its parser and its counter, or to `skipped`; the loaders of `state_budget_lines` and
`nomenclature` do not change.

{py:mod}`core.tables.annex` holds the code that the annex budget sources share, for the vote and for
the bills: `read_annex_records` and `annex_rows` for a records dataset, `parse_annex_file` for a CSV
file with a preamble (both `annex_rows` and `parse_annex_file` take the stage as a parameter), and the
checks of each row against its totals, with the step of the programme codes, of the totals and of the
mapping that every annex file shares in `map_annex_step` (`annex_rows`, the 2019 bill file and
`parse_annex_file`, which reads the preamble and then calls it): a file with two faults gives the programme
error first, and the message of a bad total names the source id and the lines, to which the build adds the
file name. The modules of the vote and of the bills import them from
there, and not from one another. `check_programmes`, which fails on a code that is not three digits
and on a programme of another budget part, is in {py:mod}`core.parse.budget_rows`, next to
`check_programme_codes`, and every parser that needs it imports it from there.

{py:mod}`core.tables.bill_annex` parses the annex budget (BA) files of the bills of 2013 to 2019:
the records datasets `plf-2013-bill-ba` and `plf-2014-bill-ba` (generation G1), the file `PLF 2015 -
Dotations des budgets annexes (BA) par mission et titre 2 autres titres.csv` of `plf-2015-bill` and
the files `PLF2016-BA-Msn-T2_HT2.csv`, `PLF2017-BA-Msn-T2_HT2.csv` and `PLF2018-BA-Msn-T2_HT2.csv`
of `plf-2016-bill`, `plf-2017-bill` and `plf-2018-bill` (generation G2, with a preamble), and the
file `PLF 2019 budget de l’État suivant titre 2 et hors titre 2 (T2 HT2).csv` of `plf-2019-bill`
(flat CSV with the header on the first line, the rows of every budget part, of which only the rows
`Budgets annexes` are read; its title 2 column `T2 AE=CP PLF 2019` gives the AE and the CP). They
give, for each of the five programmes (612, 613, 614, 623, 624), the credits of title 2 (`T2`) and
of the other titles (`other`), in AE and in CP; the columns of the totals are not loaded, and each
row is checked against the sum of its two columns. The file of the nomenclature by destination of
the same bill gives the programme label and the mission label of the five programmes for 2015 (no
amount is read from it), so that `nomenclature` has them. The stage `amendments` stays empty. The
sums of 2013 to 2016 are above the articles of the bills (article 47 of text n° 235 of the 14th
legislature for 2013, article 45 of n° 1395 for 2014, article 33 of n° 2234 for 2015, article 25 of
n° 3096 for 2016, Assemblée nationale) by the same amount in AE and in CP, and the whole difference
is programme 613: 192,000,000 euros in 2013, 165,500,000 in 2014, 165,840,000 in 2015 and
160,000,000 in 2016. The files are loaded as published; the totals test names the programme and the
two figures for each of these 8 figures. The sums of 2017 to 2019 equal the articles to the euro
(article 30 of n° 4061 for 2017, article 30 of n° 235 of the 15th legislature for 2018, article 40
of n° 1255 for 2019). In 2013 the records equal the vote of 2013 of the dataset `voted-2013-ba`, and
the title 2 of programmes 623 and 624 is 0 there; in 2014 the title 2 of the five programmes is 0;
in 2015 the title 2 columns differ a little from the staff costs of état C; in 2016 they are 0
except 631,890 euros in CP for programme 624, and in 2017 they are 0, where état C of the bill gives
staff costs for programmes 613 and 624; in 2018 and 2019 they equal the staff costs of état C, and
the empty title 2 cells of programmes 612, 614 and 623 give no row. The totals check of the pivot
files and of the 2019 file is one function of {py:mod}`core.tables.annex`. A missing named column or
field, a programme code that is not 3 digits or an amount that is not a number stops the build with
a message that names the file (and the row, or the line of a file, for the last two). A field
missing from one record is read as an empty cell; a field missing from every record stops the build.

{py:mod}`core.tables.bill_2019` parses the 3 files of the bill for 2019 (`plf-2019-bill`, budget
général, CAS and CCF, `PLF 2019 … par mission sur l’axe nature.csv`), a flat CSV with the header on
the first line, one row for each programme, action, sub-action and category. The columns `AE PLF
2019` and `CP PLF 2019` give `bill`, summed to the programme and the title group; the title group
comes from `Code Titre` (`2` gives `T2`, any other title gives `other`), the part from `Type de
Budget`, and the mission code and the labels from the file. An empty cell gives no row, and the
stage `amendments` stays empty. The 4 sums equal the totals of the bill for 2019 (text n° 1255 of
the Assemblée nationale) to the euro: article 39 (budget général: AE 478,982,562,794 and CP
464,478,733,313 euros) and article 41 (CAS and CCF together: AE 208,344,736,006 and CP
208,588,099,419 euros). The programmes 352, 797 and 798 have a vote and no row in the bill files,
so they have no row of 0. A missing named column, a programme code that is not 3 digits or an
amount that is not a number stops the build with a message that names the file (and the line for
the last two).

{py:mod}`core.tables.bill_2020` parses the 2 files of the bill for 2020 (`plf-2020-bill`:
`PLF_2020_Credits.csv` for the budget général, the CAS and the CCF, `PLF_2020_CreditsBa.csv` for
the annex budgets), long files of codes with the header on the first line, one row for each
programme, action, sub-action and category. The columns `aePlfNp1` and `cpPlfNp1` give `bill`,
summed to the programme and the title group; the part comes from `typeBudget`, the title group
from `titre` (else from the first digit of `categorie`), and the mission code from `mission`; the
files give no label, and the programme and mission labels of 2020 come from the other files of the
year, because the bill adds no programme to `nomenclature`. The 14 rows of the annex budgets have
no title and no category, so they give `unsplit`. An empty cell gives no row, the two lines of
separators at the end of the credits file are skipped, and the stage `amendments` stays empty.
The 8 sums equal the totals of the bill for 2020 to the euro (text n° 2272 of the Assemblée
nationale): article 38 (budget général: AE 501,162,462,802 and CP 478,009,018,493 euros), article
39 (annex budgets: AE 2,302,476,165 and CP 2,297,471,165 euros) and article 40 (CAS: AE
81,392,839,886 and CP 81,194,989,886 euros; CCF: AE 128,494,968,433 and CP 128,736,341,763 euros).
Programme 876 (CCF) has a vote and no row in the bill files, so it has no row of 0. A missing
named column, a programme code that is not 3 digits or an amount that is not a number stops the
build with a message that names the file (and the line for the last two).

{py:mod}`core.tables.bill_2024_2025` parses the records of the bills for 2024 and 2025
(`plf-2024-bill` and `plf-2025-bill`, datasets of the Direction du budget on
data.economie.gouv.fr), one record for each programme, action, sub-action, category and title of
the four budget parts. The fields `ae_plf` and `cp_plf` give `bill`, summed to the programme and
the title group; the part comes from `type_mission`, the title group from `code_titre`, and the
labels and the mission code from the record. The records have no year field, so the year comes
from the manifest entry. The fields `ae_prev_fdc_adp` and `cp_prev_fdc_adp` are forecasts of the
fonds de concours and attributions de produits, not credits of the bill, so they are not loaded
(7,142,920,853 euros in AE for the budget général of 2024). An empty amount gives no row, and the
stage `amendments` stays empty. The 16 sums equal the totals of the bills to the euro: articles 35
(budget général), 36 (annex budgets) and 37 (CAS and CCF) of the bill for 2024 (text n° 1680 of
the Assemblée nationale), articles 42, 43 and 44 of the bill for 2025 (text n° 324). The
programmes with a vote and no record (367, 834 and 877 in 2024; 367, 385, 834, 841 to 845 and 847
in 2025) have no row of 0. A missing field, a programme that is not a whole number of three digits
or an amount that is not a number stops the build with a message that names the file (and the
record for the last two). The producer states no licence for the dataset of 2024; its reuse rests
on articles L321-1 and L322-1 of the code des relations entre le public et l'administration, for
the amounts as for the labels and the codes. The entries of these two bills in `SOURCES` also name
their dataset in `mission_dataset`, so that the `nomenclature` build takes the mission codes of
2024 and 2025 from their label frames.

{py:mod}`core.tables.voted_annex_2016_2017` parses the 2 annex budget files of the voted 2016 and
2017 (generation G2; `voted-2016` and `voted-2017`, `LFI<year>-T2_HT2-BA-Programme.csv`), the only
G2 source of the credits of programmes 612, 613, 614, 623 and 624. The file has one row for each
programme; `AE Titre 2` and `CP Titre 2` give `T2`, `AE Autres titres` and `CP Autres titres`
(`autres titres` in 2017) give `other`, all `voted`, in AE and in CP, so each file gives 20 rows.
The column `Ministère` is not loaded. The year is the finance-law year, the last year of the
entry, the preamble must say it and the part `Budgets annexes`, so a file of another year or part
fails. The parser checks that `Total AE` and `Total CP` equal the sum of the two columns on each
row and fails on a difference, naming the source id and the lines (after the check of the programmes, as for every annex file); an
empty cell gives no row and a 0 gives a row of 0. The files hold no amount in scientific notation. The sums equal état C of the
finance laws (text n° 865 for 2017, 2,322,828,315 euros in AE and 2,312,473,315 in CP) except in
2016 (text n° 648: 2,303,164,320 and 2,297,181,534): the file is 160,000,000 euros above the law in
AE and in CP, all in programme 613 (1,697,046,987 and 1,696,626,130 against 1,537,046,987 and
1,536,626,130). The data keeps the published figures. The files give title 2 as 0 except
631,890 euros in CP for programme 624 in 2016, while état C gives staff costs for programmes 613
and 624 (see the warning in "State budget model").

{py:mod}`core.tables.voted_2010_2014` parses the voted budgets of 2010 to 2014 (generation G1). The
records datasets of the budget général, the CAS and the CCF give the bill (`aeplf`, `cpplf`), the
amendments (`aeamt`, `cpamt`) and the vote (`aelf`, `cplf`); the annex budget datasets of 2012 to
2014 give the vote from their title 2 and other-title columns. The budget part comes from the
dataset and a programme code of another part fails. The title group comes from `titre`, and in
2013 from the first digit of `categorie` (category 0 gives `other`). Each record is checked: bill
plus amendments must equal the vote, and an annex record must equal its total; a difference
fails. The columns of the year before are loaded only from the dataset of 2011, as voted 2010;
the parser fails when the year in their names is not the year before the finance law. The sums
equal the finance laws as adopted by the Assemblée nationale (état B, état D), except the annex
budgets of 2010 to 2014 (the next paragraph gives 2010 and 2011; programme 613 is above the law
by 160,000,000, 192,000,000 and 165,500,000 euros in 2012 to 2014, in AE and in CP) and the budget général of 2010,
where the mission "Plan de relance de l'économie" of the law has no record in the 2011 dataset.
The special accounts of 2010 equal état D of the first-reading text adopted by the Assemblée
nationale (n° 360), because état D of the final text (n° 383) shows dots: CAS 57,950,543,529
euros in AE and 57,955,543,529 in CP, CCF 72,419,668,620 in AE and 72,152,668,620 in CP, with a
difference of 0. The table of balance of the final text gives the CP of the two accounts as
57,956 and 72,153 millions of euros, as état D of the first reading; it has no AE column. The
data keeps the published figures.

{py:mod}`core.tables.voted_2011_annex` parses the voted annex budgets of 2010 and 2011 from the
one attachment of the 2011 annex budget dataset, which has no record: a CSV file by annex budget,
programme and action, with the bill, the amendments and the vote of 2011 and the vote of 2010
(columns `AELF 2010` and `CPLF 2010`). The file has no title column, so every row gets the
title group `unsplit`: the annex budgets of 2010 and 2011 have no title 2 split. The annex
budget and the programme are filled on the first row of their group; the lines
`Total <programme>`, `Total <annex budget>` and `Total` give no row, and each is checked against
the rows above it; a difference, a missing `Total` line or a line after the last `Total` fails.
The file must be that of 2011 (`GESTION;2011`), and a programme code outside 6xx fails.
The finance laws are the first-reading texts adopted by the Assemblée nationale (n° 360 for 2010
and n° 555 for 2011, état C), because the final texts (n° 383 and n° 574) show dots in place of
état C; the table of balance of the final texts agrees with the CP total of état C to the
million. The voted sums equal état C except, in 2010, programme 611 (above the law by
25,933,000 euros in AE and 22,568,000 in CP), programme 613 (above by 121,553,148 in AE and
121,552,948 in CP) and programme 614 (below by 965,000 in both); the totals are above the law by
146,521,148 euros in AE and 143,155,948 in CP. In 2011 only programme 613 differs, above the law
by 160,000,000 euros in AE and in CP. The data keeps the published figures.

{py:mod}`core.tables.execution_g5` parses the credit annex files of the settlement law of 2023 to
2025 (generation G5; `execution-2023`, `plrg-2024-execution` and `execution-2025`): for each year
the four files `Annexe1-Etat_AE`, `Annexe1-Etat_CP` (budget général) and `Annexe2-Etat_AE`,
`Annexe2-Etat_CP` (CAS and CCF), and `Annexe1-Etat_AE_CP` for the check by mission. Each column
gives a stage (`LFI` is `voted`, `LFR` is `amending_laws`, `Report_N-1`, `Mvts_reglementaires`,
`FDC_et_ADP` and `Fongibilite_asymetrique` give the next four, the total opened is `opened` and
the spending is `executed`); `Modif_Ouvertures`, `Modif_Annulations` and `Report_N+1` give no
stage. `Titre` gives the title group (title 2 is `T2`, the other titles are `other`) and any
other value fails. The year is the year of the manifest entry, and a file named for another year
fails. The 2023 rule: the `LFI` of 2023 gives no `voted` row, because voted 2023 comes from the
voted 2023 records; it stays in the opened check. The part of an `Annexe1` row comes from the
programme code and a code of 6xx, 7xx or 8xx fails; an `Annexe2` row takes the part of
`Categorie` in 2024 and 2025 (the two must agree with the code), and the code in 2023, which has
no such column. The code is the three digits at the end of the `Programme` cell. One cell of
`Annexe1-Etat_AE-2024.csv` (mission `Santé`) is cut before its code: it takes the code of the one
cell of `Annexe1-Etat_CP-2024.csv` with the same mission that starts with the same text, and the
parser fails if no cell or two cells match. `mission_code` is null, because the files give the
mission label only. A cell in scientific notation (the producer rounds an amount of 12 digits to
six significant digits) is loaded with the value it shows, and the totals that hold one are
reported as not comparable; there are 12 such cells, all in 2023 (programme 200 in `Annexe1`,
programme 833 in `Annexe2`, in `LFI`, the opened credits and the spending). Two checks report and
do not stop the load, with 0.50 euro for each cell summed: the opened credits of each row equal
the vote plus the five other stages (the largest difference is 0.50 euro, in `Annexe1` of 2023,
and 0 elsewhere), and the credits of each mission of `Annexe1-Etat_AE_CP` equal the sum of its
programmes (0 in 2024 and 2025; 1.20 euros in 2023, mission `Écologie, développement et mobilité
durables`, AE consumed; the mission `Remboursements et dégrèvements` is not comparable). The
data keeps the published figures.

{py:mod}`core.tables.execution_ba` parses the annex budget files of the same three years
(`BACEA-Dev_AEN`, `BACEA-Dev_CPN`, `BAPOIA-Synt_AE` and `BAPOIA-Synt_CP`, programmes 612 to 614
and 623 and 624) into rows of the part `BA`. A line gives rows only if its `Programme` cell
starts with a three-digit code and its `Libelle` starts with `Titre` and a digit (title 2 is
`T2`, titles 3 to 7 are `other`); the others are memo lines (`(V) Solde budgétaire`, `(II) Fonds
de concours`, `(IX) A déduire : Fonds de concours et ADP`, `Mode de réalisation de l'équilibre`
and the like) and are skipped. The initial credits give `voted` for 2024 and 2025 and are a check
for 2023; the two legislative columns of BACEA (opening and cancellation) sum to
`amending_laws` and the two regulatory columns to `regulatory_moves`; `Fongibilite_asymetrique`
and `Fongibilite_intertitres` give `asymmetric_fungibility`, the total gives `opened`, and the
net spending gives `executed` (`Depenses_nettes`, not `Depenses_constatees`). `Recyclage_d'AE`
gives no stage but is part of the opened AE of BACEA, so there the stages do not add up to
`opened`. Each column name is listed, and a column that the table does not name makes the parser
fail. The checks report and do not stop the load: on each title row `opened` equals the sum of
the columns between the initial credits and the total (0 difference on the 132 title rows of the 12
files), and the initial credits of 2023 equal voted 2023 of the voted 2023 records for the part
`BA` (AE 2,256,427,854 euros, CP 2,274,412,855). The totals loaded, BACEA plus BAPOIA, are
opened AE 2,385,869,688.65 euros in 2023, 2,678,685,326.35 in 2024 and 2,659,407,141.85 in 2025,
and executed AE 2,260,055,553.93, 2,459,879,826.78 and 2,509,010,652.89. The data keeps the
published figures.

{py:mod}`core.tables.state_budget` builds `state_budget_lines`: it reads each source with its
parser, takes the credit type and budget parts of the execution 2010 to 2012 sources from a table of
source ids, and the year of the voted annexes 2010 to 2014 from the manifest entry. Voted 2023 comes
only from `voted-2023-credits`. Two different sources for the same year, stage, budget part and
credit type fail the build, naming both source ids. The change notes of the parsers, and the notes
on voted 2023, on the rows not loaded and on the rounded cells, are declared by source id.

{py:mod}`core.tables.state_budget_totals` compares the totals of `state_budget_lines` of 2023 to
2025 (voted 2024 and 2025, executed 2023 to 2025; each budget part and credit type) with the figures
of the finance and settlement laws, kept with their law, article and URL in
`core/tables/state_budget_law_figures.csv`. The tolerance is 0.50 euro for each non-empty amount
cell summed. A total that includes a cell in scientific notation is compared with another margin,
the most that the rounding of those cells can lose (half a unit of the last digit that each shows,
500,000 euros for `1,37324E+11`): within it the total is not comparable, above it the total failed.
This is stricter than a rule that excludes such a total, which would hide a real gap of any size.
The cells are found in the raw files with `find_scientific_cells` and given to the total of their
file, line and column. The executed amount of the budget annexes is the net column in the BACEA
files and in BAPOIA CP; BAPOIA AE has one consumed column and no column of restored credits. In
each case it equals the law. Run it with `uv run python -m core.tables.state_budget_totals --table
<parquet> --raw-dir <raw> --lock <lock>`; the exit code is 1 if a total failed. The test
`test_no_total_of_the_built_table_fails_against_the_laws` runs it on the built table where the raw
files of the downloaded sources are fetched (it takes the files of the manual sources from the
committed rows, as `build` does, so `fetch --skip-manual` is enough), and is skipped elsewhere.

{py:mod}`core.tables.revenue` builds `state_revenue_lines` from the Annexe1 revenue files of the
general budget (`BG`): 2023 (`execution-2023`) gives `voted`, `amending_laws` and
`collected_gross`; 2024 (`plrg-2024-execution`) gives `voted`, `amending_laws`, `collected` and
`collected_gross`; 2025 (`execution-2025`) gives `collected_gross` only, because the file has no
voted or amending column. `collected` is loaded only where the notice says that the column is net
(2024). The 5 loaded cells of 2023 in scientific notation are loaded with the value they show, and
the 2025 cell that shows `-` gives no row.
The page [Revenue sources](revenue_sources.md) gives the file or the reason of each year and stage,
and the result of the check of the tax totals against the laws.

{py:mod}`core.tables.nomenclature` builds `nomenclature` from the label frames and the budget rows
of the State budget parsers, from the mission labels of the bills of 2024 and 2025 (`plf-2024-bill`,
`plf-2025-bill`) and from the mission codes of four datasets (the nomenclature lists of the finance
laws of 2011 and 2012, `nomenclature-2011` and `nomenclature-2012`, and the two bills). It keeps no
amount: the amounts of the two bills give the stage `bill` of `state_budget_lines`.
A bill can give programmes that no other file of its year gives (programmes 791
and 792 of 2019); the build lists them as `bill_only`. It gives one row for each year and programme
of the budget rows, merges the frames of a year (where each label of a year is the start of the
longest one, the longest label wins),
fills a null programme label of 2010 or 2015 from the next year, and any other null programme label
from the finance law of the year (`finance-law-2012` to `finance-law-2017`: the labels are typed by
hand with their état and their page, and {py:mod}`core.tables.nomenclature_finance_laws`
reads their committed rows; a label of a later year fills nothing), and takes `mission_family` from the two
reviewed files `core/tables/mission_families.csv` and `core/tables/programme_families.csv`. It fails
on a rule that the data breaks, and returns the lists of the labels that it filled or chose and of
the programmes of 2011, 2012, 2024 and 2025 whose mission code stays null (the dataset does not give
the programme, the table has no mission label, or the mission labels differ). The rules are in the
[State budget model](state_budget_model.md), rules 1 and 6. The builder
{py:mod}`core.tables.nomenclature_builder` registers it for the dataset `core`: it reads the sources
of `state_budget_lines` with the same parsers (for a manual source, its committed label frame
file), takes the mission labels and codes of the two bills from their label frames, adds the two
lists and the labels typed from the six finance laws, writes the table
and writes the lists of the build (`Nomenclature.to_folder`) to the folder `nomenclature` of the
build folder, `data/build/nomenclature` by default. The page [Programme and mission changes](nomenclature_changes.md) lists, for each
year, the programmes that appear, disappear or change mission label, family or budget part, and the
source of each label and code gap; the command `nomenclature-page` writes it from the lists of the
build (`Nomenclature.to_folder`).

Each row names the source of its values: `source_id` for the programme and its budget part,
`programme_label_source_id`, `mission_label_source_id` (also for the mission family) and
`mission_code_source_id`.

{py:mod}`core.tables.state_employment` builds `state_employment`, the State staff in ETPT by year,
budget part, programme and stage. A source of staff files is one entry of its dictionary `SOURCES`,
with a parser that returns the rows at the grain of its files and the change note of the source;
the build step sums the rows by programme and stage and leaves the check of the key to
`write_table`, so two sources for the same year, budget part, programme and stage fail the build.
{py:mod}`core.tables.voted_staff_2016_2017` reads the voted staff files by programme of 2016 and
2017 (`voted-2016` and `voted-2017`, four files): `ETPPLF` gives `bill`, `ETPAMT` gives
`amendments` and `ETPLF` gives `voted`; the total rows are not loaded, and the column of the
year before is loaded only for 2015 (`ETPLF 2015` of the files of 2016 gives `voted` of 2015, with
no `bill` and no `amendments`, because no staff file by programme of the finance law for 2015 is
known; the check of the totals compares its sums with article 54 of that law). The column
`ETPLF 2016` of the files of 2017 is not loaded, because 2016 is read from its own file. The
parser stops with a `PivotError` when a file of 2016 has no column `ETPLF 2015`, has two, has
one of another year, or repeats a column name. The parser stops, naming the row, when the bill
plus the amendments is not the vote (the rule `vote_problem` of
{py:mod}`core.tables.staff_rows`, as for the records of 2011 to 2014 and 2023) or when one or two
of the three cells are empty; a row with the three cells empty gives no row of the year of the
file. The files do not state their unit: they are loaded as ETPT because the sum of `ETPLF` of
the two files of a year equals the ceiling of authorised jobs of the finance law of that year
(1,919,744 in 2016, 1,944,325 in 2017), which is stated in ETPT.
{py:mod}`core.tables.voted_staff_one_column` reads the voted staff files with one row for each
programme and one column of ETPT (`voted-2018`: `ETPT LFI 2018` of the file that also holds the
credits; `voted-2020`, `voted-2021` and `voted-2022`: `LFI<year>-Emplois.csv`, column
`ETPT LFI <year>`) and, with the same columns as fields, the records of 2019 (`voted-2019-staff`,
178 records, one for each programme: `etpt_lfi_2019`, `type_de_budget`, `code_programme` and
`annee_lfi` give `voted`, the budget part, the programme and the year). The column or the field
gives `voted`; the credit columns and fields (the credits of 2019 are read from `lfi-2019-voted`
and from the same records, see above), the codes of the ministry and of the mission are not
loaded, and an empty cell or field gives no row (in 2018 the special accounts and the loan
accounts have none, and in 2019, 127 of the 178 records have none, among them all the records of the
special accounts and the loan accounts, so the table has 51 rows for 2019). The source of 2019 gives no `bill` and no
`amendments`. The column name says ETPT, and the sum of each file equals the ceiling of
authorised jobs of the finance law (1,960,333 in 2018, 1,943,108 in 2020, 1,945,129 in 2021 and
1,941,470 in 2022, which is the sum of the 2022 file, 1,941,469.82, to the rounding of its
cells); for 2019 the label of the field says `ETPT LFI 2019` and the description of the dataset
says that it gives the ceilings of jobs in ETPT of the State budget after the vote of the
Parliament; the table sums to 1,942,308 for the general budget and 11,208 for the annex budgets.
{py:mod}`core.tables.bill_staff` reads the bill staff file of 2019 to 2022 (`plf-2019-bill` to
`plf-2022-bill`, one file for each year in the dataset of the bill of the year;
`core.tables.bill_sources` skips the files of 2019 and 2020, whose datasets also give the credits that it reads). It uses `parse_staff_file` of {py:mod}`core.tables.staff_file` with the stage
`bill`, so the files have one row for each programme and one column of ETPT (`ETPT PLF 2019`, `etp`,
`ETPT PLF`, `etpt`); the file of 2019 gives its year in a phase cell (`PLF 2019`). An empty cell gives no row
and a published 0 gives a row of 0, and the lines of separators only of the files of 2021 and 2022
give none. A missing column, a programme code that is not three digits or a figure that is not a
number stops the build with a message that names the file and, for the last two, the line. The sum
of each file is compared with the ceiling of article 43, 42, 37 and 24 of the bill of its year, for
the general budget and for the annex budgets (`tests/test_staff_totals.py`); the column `etp` of 2020 is in ETPT
for this reason.
{py:mod}`core.tables.voted_staff_2023` reads the voted staff records of 2023 (`voted-2023-staff`,
one record for each programme and job category): `etpt_plf_2023` gives `bill`,
`etpt_amendements_2023` gives `amendments` and `etpt_lfi_2023` gives `voted`. The job categories
of a programme are summed for each stage, and the codes and labels of the ministry, the mission
and the job category, the programme label and `extraction_du` are not loaded. A record with the
three values empty gives no row. The build stops, naming every such record, on a record where the
bill plus the amendments differs from the voted law or where one or two of the three values are
empty, because the voted staff follows the rule of the credits of 2023. The portal gives no description of the
fields; the labels say ETPT.
{py:mod}`core.tables.voted_staff_records` reads the voted staff records of 2011 to 2014
(`voted-2011-staff`, `voted-2012-staff-bg`, `voted-2012-staff-ba`, `voted-2013-staff-bg`,
`voted-2013-staff-ba`, `voted-2014-staff-bg`, `voted-2014-staff-ba`, one record for each programme, action and job category), in two families
of field names that `FILES` holds as data: `etpplf`, `etpamt` and `etplf` (2011 to 2013), and
`etpt_plf`, `etpt_amt` and `etpt_lf` (2014) give `bill`, `amendments` and `voted`. The records
have no year and no budget field, so the year and the budget part come from the manifest entry
and the layout. The field of the previous year (`etplf_2010`, `etplf_2011`, `etplf_2012`, `etpt_lf_2013`) is
not loaded, the records with no programme (the total records of 2013 and 2014, with a mission that starts
with `Total`) give no row, and the other records are summed by programme for each stage; a record
with no programme and no total mission stops the build. The build stops, naming the source and
the programme, on a record where the bill plus the amendments differs from the voted law or where
one or two of the three values are empty, because such a record shows an error of the portal; a
record with the three values empty gives no row. The datasets of 2011 and
2012 say ETP; they are loaded as ETPT because the sum of `etplf` equals the ceiling of authorised
jobs of the finance law, which is stated in ETPT (1,962,343 for the general budget of 2011,
1,922,505 and 11,985 for the general and annex budgets of 2012). The datasets of 2014 say ETPT.
The source of 2011 has no annex budgets: no staff file of the annex budgets of 2011 is on the open
portals.
The records of 2013 (`voted-2013-staff-bg`, `voted-2013-staff-ba`) hold two errors of the portal,
which {py:mod}`core.tables.voted_staff_corrections` corrects between the read step and the rows
step of the parser. General budget: the field `etplf` is ten times the voted total (19,030,610
against 1,903,061), so `bill` is `etpplf`, `amendments` is `etpamt` and `voted` is `etpplf` plus
`etpamt`, as for 2023. Annex budgets: the portal read the dot between thousands as a decimal point
(`3.016` for 3,016), so each value with a fractional part is multiplied by 1,000; a whole number of
thousands (`2.0`) is not changed. After the correction, the sums of the table must equal the totals
that the Direction du budget gives by ministry, to the unit, else the build stops with an error
that gives the sum and the total: bill 1,903,453, amendments -392 and voted 1,903,061 for the
general budget (file `LFI 2013 Dotation BG en ETP par Ministère .csv` of the dataset
`lfi-2013-dotation-bg-en-etp-par-ministere`), and 11,860, 0 and 11,860 for the annex budgets
(record `Total général` of the dataset `lfi-2013-dotation-ba-en-etp-par-ministere`). The files by
ministry are not loaded, because the table is by programme. The datasets of 2013 say ETP; they are
loaded as ETPT because the voted total, 1,903,061 and 11,860, is the sum of the column `ETPT PLF` of
the attachments of the dataset `projet-de-loi-de-finances-pour-2012-plf-2012-donnees-des-annexes-projet-annuel-d`
for 2013, and the field `etpt_lf_2013` of the records of 2014 sums to 1,903,051 and 11,860. The
change note of each source names the error, the producer's file and the correction, and says that
the correction is a choice of the project.
{py:mod}`core.tables.executed_staff` reads the executed staff of 2017 to 2020, one value in ETPT
for each programme, in three shapes: the CSV file of 2017 (`execution-2017`, column
`EXEC ETPT 2017 RAP 2017`, whose header cell holds line breaks, so the names are compared with
each run of whitespace joined into one space), the records of 2018 (`execution-2018-staff`, field
`exec_etpt_2018_rap_2018`; the data is of 2018 although the portal id says 2019) and the
workbooks `PLR2019-emplois.xls` and `PLR2020-emplois.xls` (`execution-2019`, `execution-2020`,
column `ETPT EXEC`, read with the `calamine` engine). The value gives `executed`; the credit
columns, the codes of the ministry and the mission and the labels are not loaded. An empty cell
gives no row (in 2017 a programme with no staff; in the records of 2018 also each programme of a
special account or a loan account), and a row with a value in another budget part than the
general budget or the annex budgets stops the build, a rule of {py:mod}`core.tables.staff_rows`
that every staff parser shares. A float cell of a workbook is read with 15 significant digits, the
value that a spreadsheet shows (the file of 2020 holds 4113.8099999999995 for 4113.81). The column
name says ETPT. The totals of the voted and executed staff are compared with the finance laws and
the settlement bills; the page [Staff sources](staff_sources.md) gives the file or the reason of
each year and stage, and the result of that check.
{py:mod}`core.tables.rap_synthese` also reads the executed staff of 2021 to 2025 from the sheet `Emplois`
of the RAP synthesis workbooks (`rap-synthese-2021` to `rap-synthese-2025`; the workbooks of 2023 to
2025 are read for this sheet only): the rows of kind `Programme` give `executed` from the column
`Réalisation (5)`, found by its full name because `Réalisation (2)`, the previous year, has the same
name without the number. The rows of kind `Budget` and `Mission` are totals and the rows of kind
`Catégorie d'emploi` sum to their programme, so they give no row. The empty cell of programme 352 in
the file of 2021, of programme 147 in 2023 and of programmes 147, 149, 151, 181, 185 and 209 in 2025
gives none: the cells are empty in the files of the Direction du budget; the columns
`Ecart à LFI + LFR après transferts de gestion (5- (3+4)` and
`Impact des schémas d'emploi (5-4)-(2-1)-(6+7+8)` of these rows, where they hold a value, give 0 for
column (5), but the project never reads an empty cell as a zero. The text cells of the sheet
Emplois of the workbook of 2025 read with a NUL character after each character, which the parser
removes. The files do not
state their unit (a source limit of the Direction du budget): they are loaded as ETPT because column
(2) of the file of 2021, the executed staff of 2020, equals the `ETPT EXEC` of `PLR2020-emplois.xls`
for each of the 50 programmes that both files give with a value (the settlement file also lists
programmes 112, with 0 ETPT, and 192, with 899.49 ETPT, which the sheet does not), and column (2) of
the file of 2022 equals column (5) of the file of 2021 for 49 of the 50 programmes that both give
(programme 214: 26,063.9 against 26,064.9); column (2) of each of the files of 2023, 2024 and 2025
equals column (5) of the file before for 49, 49 and 48 programmes (the other cases: programme 214 in
2023, programmes 206 and 215 in 2025). The rows are committed
(`core/sources/rows/<source>/state_employment.jsonl`), so a build needs no raw file.

{py:mod}`core.tables.state_balance_sheet` reads the sheets `Bilan` and `Compte de résultat` of the
workbook `2006-2024 Bilan, CDR, solde.xlsx` (`state-balance-sheet`, engine `calamine`) into
`state_balance_sheet`. It finds the year columns from their headers (`31/12/2024 publié net`,
`2024 publié`), because the two sheets do not put a year in the same column. The header of each
sheet says "En millions d'euros", but some year columns are in euros. `UNITS` gives the unit of
each year column of each sheet (millions for 2006 to 2017 in both sheets, and for 2023 in `Bilan`),
and a year with no unit stops the build. Each amount is converted to euros and rounded to the cent
(`core.parse.numbers.workbook_cents`); an empty cell gives no row, and the extra spaces of the
labels are removed. A balance sheet line gets the section `assets`, `liabilities` or
`net_position` from its place against `TOTAL ACTIF (I)` and `TOTAL PASSIF (hors situation nette)
(II)`. An income statement line gets the group label of column B, carried down; a line given in
column B only gets none. The build stops when a total line (a label that starts with `Total` or
`TOTAL`, the net position and the result of the year) moves by a factor above 100 or below 0.01
between two neighbouring years, which is a unit error. It also stops when the net position of a
year differs from the total assets minus the total liabilities by more than one million euros.
`uv run python -m core.tables.state_balance_sheet --table <state_balance_sheet.parquet>` prints
the three totals of each year.

{py:mod}`core.tables.state_monthly` reads the two monthly files of the dataset
`situations-mensuelles-budgetaires-series-longues` (`Séries longues SMB_DGFiP_2013-2023.csv` and
`Serie longue SMB_DGFiP_2024-xx.csv`) into `state_monthly`, through the form `smb_month_columns` of
{py:mod}`core.sources.periods`, each up to its `last_update.through` (`2023-12` for the closed
file), so a month that the producer adds to the 2024 file changes no row until a person pins it.
The amounts are in euros and cumulative from January: December is the total of the year. The
files and the notice (`NOTICE EXPLICATIVE.pdf`) state neither, so the build checks the second: the
five spending lines by nature of the general budget never fall within a year, and the build stops
if one does. Each amount is rounded to the cent (`core.parse.numbers.round_to_cents`, a half cent
away from zero), because the producer publishes some amounts with 4 to 7 decimals. `hierarchy_level`
is the number of the column `Niveau hiérarchique`; the column `Niveau hiérarchique de la ligne` says
the same level as text and the build checks that the two agree. The build stops when a line lacks a
month from January 2013 to the last month read, and names the month. The ten empty rows of the 2013
to 2023 file give no row. The table keeps the values as
published, also where a total is not the sum of its parts: in September 2026 the published
`Total recettes nettes du budget général` is 219,136,720,375.64, and the sum of `Total recettes
fiscales` and `Total recettes non fiscales` is 269,997,985,377.18, a gap of 50,861,265,001.54
(`Solde budgétaire` agrees with the parts, not with the total). Every other total of the files
equals the sum of its parts to the cent, on the 166 months read on 24 December 2026.

{py:mod}`core.tables.legislative_texts` reads the two files of legislative texts of the same
dataset (`textes législatifs open data_2013-2023.csv` and `textes législatifs_2024-xx.csv`) into
`legislative_texts`, through the form `smb_year_columns` of {py:mod}`core.sources.periods`, each up
to its `last_update.through` (`2023` for the closed file), and stops when a year from the first to
the last is in no file or in both. The rules that the two tables share (the label columns, the
level, the rounding to the cent) are in {py:mod}`core.tables.budget_situation`. The column
`Texte législatif` gives `legislative_text`: `LFI` (the initial finance law), `Dernière LFR/LFG`
(the last amending law of the year, 8 lines: the balances and the totals) or `Exécution` (the
execution of the year, which is not a text). The amounts are in euros for the whole year. The files
and the notice do not state the unit, but the `LFI` amount of `Dotation des pouvoirs publics` for
2025, 1,137,842,143, is the credit opened for the mission Pouvoirs publics in the file
`Annexe1-Etat_AE_CP-2025.csv` of the source `execution-2025`, and 335 of the 338 `Exécution` amounts
equal the December amount of `state_monthly` within one euro. The `Exécution` amount of 2025 of
`Dotation des pouvoirs publics`, 1,137,842,146.81, is 3.81 euros above the credit consumed of the
mission in the same file (column `CP_Consommes`, 1,137,842,143), and `state_monthly` gives the
first amount for December 2025; for 2023 and 2024 the `Exécution` amount equals `CP_Consommes` of
the mission in the files of `execution-2023` and `plrg-2024-execution`, and the table keeps the
amounts as published. The producer publishes 102 amounts
with 3 to 8 decimals, and each is rounded to the cent. A cell with no value gives no row: the seven
lines of spending by nature of `LFI` 2015 are empty, while their total, 296,095,000,000, is given.
The level of a line can differ from one text to another and from `state_monthly`: `Total recettes
nettes du budget général` is at level 2 for `LFI` and `Exécution` and at level 1 for `Dernière
LFR/LFG` and in `state_monthly`; so a sum adds the lines of one text. The table keeps the values as
published, also where a total is not the sum of its lines. For `LFI` 2022, `PSR au profit de l'Union
européenne` holds the value of `Total prélèvements sur recettes`, 69,600,282,114, and `PSR au profit
des collectivités territoriales` the value of `Dépenses d’opérations financières`, 4,154,832,129.
For `Exécution`, `Total dépenses nettes du budget général` of 2019 is the value of 2018, and those of
2020 and 2021 are the sums of the seven lines of the year before, so they fall short of the sum of
their lines by 6,346,594,872.56, 53,609,283,519.60 and 37,054,557,970.63. The other 73 totals of
`Total prélèvements sur recettes`, `Total dépenses nettes du budget général` and `Total recettes
fiscales` for `LFI` and `Exécution` equal the sum of their lines within one cent, on 24 December
2026; `Dernière LFR/LFG` gives these totals without their lines.

{py:mod}`core.tables.macro_fr` is the one builder of `macro_fr`, because the build refuses two
builders of one table in one dataset: it has one function for each source, and each source that
joins the table adds its function, its source ids and its change notes there. The AMECO function,
{py:func}`core.tables.macro_fr_ameco.ameco_rows`, reads three chapter zips of the European
Commission (`ameco-net-lending`, `ameco-gross-debt` and `ameco-gdp`, not DBnomics, whose ODbL
share-alike term conflicts with the Licence Ouverte 2.0). It reads the header line and the lines of
the series of `access.series` only (`core.fetch.series.series_lines`), the lines that the series
checksum of the entry covers, and decodes them as ISO-8859-1, the encoding of the files. Each
series is read in national currency (`FRA.1.0.0.0.<code>`,
Mrd EURO-FRF before 1999, Mrd EUR from then on), multiplied by one billion to give the unit `eur`,
and as a share of GDP (`FRA.1.0.319.0.<code>`, unit `pct_gdp`). The national-currency series gives
the gross debt from 1977 (the Mrd EUR series of `UDGG` starts in 1995), and differs before 1999
from the Mrd EUR series, which converts at ECU rates; the primary balance and the interest start
in 1978 in both. `net_lending` (`UBLGE`),
`primary_balance` (`UBLGI`), `interest_expenditure` (`UYIGE`), `gross_debt` (`UDGG`) and
`gross_debt_linked` (`UDGGL`) have the sector `S13`; `gdp` (`UVGD`) and `real_growth` have no
sector. `real_growth` is computed: the level of GDP at 2020 reference levels (`OVGD`) over the
level of the year before, minus one, in per cent, from 1961. `is_forecast` is true from the year of
`last_update.date` of the entry of the series. A year that AMECO marks `NA` gives no row, and a
listed series with no line, or a cell that is not a number, stops the build with the source and
the place.

The Insee function, {py:func}`core.tables.macro_fr_insee.net_debt_rows`, reads the quarterly series
`010777611` of the dataflow `DETTE-TRIM-APU-2020` (base 2020), the net debt of general government,
as the entry `insee-net-debt` (the URL names the key of that one series, so only a revision of it
changes the pin). The answer holds the time of the request, so the fetch stores it in its canonical
form (`insee_sdmx`), and it is read through the form `insee_sdmx_periods` up to
`last_update.through`. {py:func}`core.tables.macro_fr_insee.insee_series` finds a series by its
`IDBANK` and stops the build when its `UNIT_MEASURE` is not `EUROS` or its `UNIT_MULT` is not the
one that the caller gives (9 for billions here), so that another Insee series can use it. `net_debt`
has the sector `S13`, unit `eur` (the amount in billions times one billion), no month and
`is_forecast` false, one row for each year from 1995: the value of the fourth quarter, the stock at
31 December (2025: 3242.8 billion euros, 3.2428e12 in the table). A year whose fourth quarter is
after `through` gives no row. The allowed values of `sector` are `SECTORS` in `core.tables.schemas`:
`S13`, `S1311`, `S1313`, `S1314`, `state`, `odac` and null.

The two workbooks of Insee by sub-sector, the entries `insee-deficit-sector` and `insee-debt-sector`
(national accounts, base 2020), are sources of kind `manual`: the
robots file of www.insee.fr refuses `.xlsx` files to robots, so a person downloads them by hand
(`docs/extract_rows.md`), `extract` commits their rows and `build` reads the committed rows
({py:func}`core.tables.macro_fr_insee_sectors.insee_sector_rows`). The parser,
{py:func}`core.tables.macro_fr_insee_sectors.sector_parser`, reads the sheets `Figure 1` (billions
of euros, stored in euros) and `Figure 2` (per cent of GDP, `pct_gdp`) and stops with the file, the
sheet and the cell when the unit line, the years of row 4, a label of rows 5 to 10 or an amount
is not the one expected. It gives `net_lending` (deficit file, negative for a net borrowing, from
1949) and `gross_debt` (debt file, the debt at 31 December, from 1978) for general government
(`S13`, the row Ensemble), central government (`S1311`), the State (`state`), the organismes
divers d'administration centrale (`odac`), local government (`S1313`) and social security funds
(`S1314`), with no month and `is_forecast` false. A cell `nd` (not available) gives no row, except
from 1978 in central government, the State and the ODAC, where it stops `extract` (see below). These
rows have their own `source_id`, so they sit beside the AMECO rows of `S13`, which can differ after
a revision.

The State and the ODAC start in 1978, in both files. In the deficit file, central government
minus the State and the ODAC is, in each year from 1959 to 1977, from 1.126 to 6.502 billion euros
(0.5 to 5.0 points of GDP; 1974: -2.272 + -2.552 = -4.824 against +1.678), so one of the two rows
is wrong and the file does not say which; from 1978 the gap is at most 0.001 billion euros and 0.1
point (0.0018 and 0.1 in the debt file). A table that readers use without its card must not hold a
value that its own source contradicts, so the two rows of 1959 to 1977 are not published; the
other sectors keep all their years, because their rows add up to general government. The parser
checks, for each year from 1978, both files and both sheets, that central government equals the
State plus the ODAC within 0.1 billion euros or 0.1 point (the rounding of the cells: a cell with
one decimal can differ from a third by 0.1). `extract` stops with a `SectorFileError` when the gap is
larger (the message names the file, the sheet, the year and the three amounts) or when a cell is
`nd` (it names the file, the sheet, the cell and the year). The first year is one constant, not
found from the identity, so that a year from 1978 that breaks it is not dropped in silence; if Insee
corrects 1959 to 1977, the State and the ODAC start in 1978 until a person changes it.

The early years that stay carry their limit in the texts only, because `macro_fr` has no column for
a limit. Insee gives the years of base 2020 before 2019 by a back cast (fiche méthodologique
n°17), and documents the revisions of base 2020 of the deficit and the debt from 1995 only (note of
March 2024). The AMECO gross debt starts in 1977 in euros. In each year from 1978 to 1994, `UDGG`
(`gross_debt`) is 6.1 to 18.5 billion euros (2 to 8 %) above the Insee debt of base 2020, and
`UDGGL` (`gross_debt_linked`) differs from it by 0.4 to 2.5 billion euros; from 1995 to 2025 both
are equal to it within 0.011 billion euros. So for each year from 1978 to 2025 `macro_fr` holds
three values in euros of the debt of general government, and a reader selects one source.
The debt of the ODAC rises from 36.6 to 68.1 billion euros between 1994 and 1995. Insee classes in
the ODAC the EPFR, created by law n° 95-1251 of 28 November 1995, and adds the debt of the EPFR and
the CDR, 186 billion francs (28.4 billion euros) at the end of 1995 in base 95, to the public debt
from 1995 ([Économie et Statistique n° 321-322, box
3](https://www.insee.fr/fr/metadonnees/source/fichier/cmptes_natio_sect_instit.pdf)): a real event,
not a change of definition. The two amounts are in two bases, so they give no share of the rise.

The monthly series fill `month` (1 to 12). {py:func}`core.tables.macro_fr_insee.state_debt_rows` reads
the series `001739081` of the dataflow `DETTE-NEGOCIABLE-ETAT` (Agence France Trésor, redistributed
by Insee), the entry `insee-state-debt`, in the same way as the net debt: the URL names the key of
that one series, the answer is stored in its canonical form and read through `insee_sdmx_periods` up
to `last_update.through`. `state_debt` has the sector `state`, unit `eur` and `is_forecast` false,
one row for each month from January 2009. The series is in millions of euros (`UNIT_MULT` 6) and
the table in euros: October 2026 is 2,921,147 in the answer and 2.921147e12 in the table. The
series `001739081` is the total of the negotiable debt; `001711531` is its part in euros and
`001719708` its part in foreign currencies, 0 in every month, so the three have `UNIT_MULT` 6 and
the total equals the part in euros today. The build reads the total, which keeps a later debt in
foreign currencies.
{py:func}`core.tables.macro_fr_eurostat.long_term_rate_rows` reads the entry
`eurostat-long-term-rate`, the SDMX-CSV answer for France of the Eurostat dataset `irt_lt_mcby_m`
(the monthly long-term government bond yield of the Maastricht criterion), through
`eurostat_sdmx_csv_periods` up to `last_update.through`. `long_term_rate` has no sector, unit `pct`
and `is_forecast` false, one row for each month from January 1980, the value as published (4.81 in
November 2026). Both series end at `through` until a person pins later months; a revised month
already read blocks the dataset `core` until a person reads the date of last update again. The
rows of the two sources are made by {py:func}`core.tables.macro_fr_rows.monthly_rows`. The card
of `core` prints the disclaimer of the Eurostat licence at the top of its section Changes made by this
project (the duties of each licence are in `core/publish/licence_duties.py`).

{py:mod}`core.tables.fiscal_commitments` is the one builder of `fiscal_commitments`, with the same
shape as `macro_fr`: one function for each source, joined by `assemble`. The first,
{py:func}`core.tables.fiscal_commitments_scp.scp_rows`, reads the committed rows of the workbook of
the European Commission (`scp-database`, `scp_database.xlsx`), a source of kind `manual`: its host
refused the monthly refresh with HTTP 429, so it is downloaded by hand ([Extract the rows of a
manual source](extract_rows.md)) and `extract` commits its rows. `build` refuses rows that come from
a file with another SHA-256 than the manifest gives, and `tests/test_manual_rows.py` compares the
committed rows with the parser output on a machine that has the workbook. The CI has no copy of it,
and checks the number of rows and of vintages and the four signs below on the committed rows. The
parser, {py:func}`core.tables.fiscal_commitments_scp.parse_workbook`, reads the sheet `SCPs
database` and keeps the France rows and three variables: `net_lending` and `gross_debt` in
`pct_gdp`, and `real_growth` in `pct`. The vintage of a row, `document_date`, is the first day of
the month of the text of the column `Publication_date`: the month from the first three letters of
the first word, the year from the four digits; a text with no month or no year stops `extract` and
is named in the error. The text `NA` is missing and gives no row. The file stores single-precision
numbers, so each value is rounded to two decimals, and a value that is not within 0.0001 of such a
number stops `extract`. The codebook gives no unit for `gross_debt`: it is a share of GDP (the
manifest entry gives the proof). `document` is one text that names the file and its producer,
because the file gives no title for each programme. Four `net_lending` cells of the file are a
surplus where the Commission's press releases on the programmes (IP/99/113 and IP/00/229) give a
deficit: 1.2 for 2002 in December 1998, and 2.1, 1.7 and 0.5 for 1999, 2000 and 2003 in March 2000.
`parse_workbook` gives them as -1.2, -2.1, -1.7 and -0.5, from a fixed list, because a programme can
plan a surplus; a listed cell that no longer holds its printed value stops `extract`. Four vintages
of the file are wrong (the audit of 28 December 2026 read each France cell against its programme):
January 2001 mixes two scenarios, December 2004 and November 2007 give the balance and the debt one
year too early, and December 2006 is a copy of January 2006. `parse_workbook` gives no row for them,
and each programme is typed from its document (below), because a cell that is moved or replaced
would credit the Commission with a value that its file does not give there. A vintage is left out
only when its rows are the rows that the file holds today (`LEFT_OUT`): a changed value, a cell
filled or emptied, or a year added, removed or given twice stops `extract` with the vintage, the
first year and indicator that differ, and both values, because the Commission may have corrected its
file. Four cells of the vintages kept differ from the document and stay as the file gives them,
which the manifest entry lists, because no plan of the comparison with the outturns reads one of
them; one is the debt of 2002 in December 1998, net of the pension reserve fund where the column is
gross debt.

The second, {py:func}`core.tables.fiscal_commitments_typed.typed_rows`, reads the fourteen
programmes (the ten of April 2015 to April 2024, which come after the last vintage of the file, and
the four older ones of January 2001, December 2004, December 2006 and November 2007, which the file
gets wrong), the plan of October 2024 and its two progress reports: each is typed by hand from its
PDF in `core/sources/typed/<source id>/fiscal_commitments.csv` ([Type the rows of a pinned
document](typed_rows.md)), with `entry_method` `hand`, and the build reads the committed rows. In
the ten programmes of 2015 to 2024, the values are those of the scenario that the government
presents as its own, in the statistical tables of the annex: `real_growth` from table 1A,
`net_lending` from table 2A (line 1, code B.9, negative for a deficit, as in the Commission file)
and `gross_debt` from table 4 (April 2020, which has no table 4: the last line of table 2A, suite).
`reference` gives the page of the PDF file, counted from 1 (not the number printed on the page), and
the table. The rows are the target years from the year of the programme: the column of the year
before is an outturn or an estimate, which `macro_fr` gives, so a programme has no row for it; the
file of the Commission differs, it also gives that year. The programme of April 2020 covers 2020
only, and its `N/A` cells for later years give no row. A fraction that the document prints as a
symbol is a decimal (`1¾` is 1.75). `document` is the title of the manifest entry, and
`document_date` the first day of the month of the programme (2022-07-01 for the programme of July
2022).

For the four older programmes, `reference` gives the page and the table of each value. January 2001
(the German version, the only one with the tables): the balance on p. 28, the debt on p. 34, the
growth on p. 15 (and on p. 13 for 2001, a sentence). December 2004 (the French annexes): tableau 2,
tableau 7 and the table of the macroeconomic hypotheses. December 2006: table 2 line 8, table 4 line
1 and table 1a line 1. November 2007: table 9b for the balance and the debt, and table 1a line 1. A
programme with two scenarios is typed for the one with the lower growth. In December 2006 and
November 2007 it is the "scénario bas". `reference` names it, because the table has no scenario
column. December 2004 has one scenario. In January 2001 it is the scenario with 2.5 % growth,
although the programme calls the one with 3 % the objective. The rows of January 2001 leave out the
receipts of the UMTS licences, which are exceptional: the main table of the programme (p. 28) gives
the balance without them. The balance of 2002 and 2003 has no row in January 2001, because p. 28
prints these two years for the other scenario only. A range of growth is typed as its midpoint (the
rule for the bills, below), and `reference` says so.

The plan of October 2024 (`medium-term-plan-france-2024`) and its progress reports of April 2025
and April 2026 (`progress-report-france-2025` and `-2026`) replace the stability programmes. They
have `commitment_type` `medium_term_plan`, and the same rules: rows from the year of the document
(2024 for the plan, 2025 and 2026 for the reports; the year before is an outturn), `net_lending`
negative for a deficit, `gross_debt` as Maastricht debt (not the row "hors soutien"), `reference`
the PDF page counted from 1 and the table. The plan has almost no text layer (it is page images), so
its values were read on page images. They add two indicators in `pct`, of the growth of net primary expenditure: the growth
in value, from one year to the next, of the nationally financed public expenditure (expenditure
net of interest, of discretionary revenue measures, of expenditure on EU programmes fully matched
by EU funds, of national co-financing of EU-funded programmes, of the cyclical part of
unemployment benefits and of one-off and temporary measures on expenditure and revenue; plan
p. 116, report of 2025 p. 97). `net_primary_expenditure_growth` is the path that the document
plans, and `net_primary_expenditure_growth_council` is the path that the Council of the EU
recommended on 21 January 2025, where the document gives it. The cumulated growth is not
typed. Where each value is read:

| Document | `net_lending`, `gross_debt` | `real_growth` | `net_primary_expenditure_growth` | `..._council` |
| --- | --- | --- | --- | --- |
| Plan of 2024 | p. 68, table 14 (2024 to 2029) | p. 120, table 42 | p. 117, table 40 | none |
| Report of 2025 | p. 41, table 18 (2025 to 2029) | p. 13, table 1 (2025); p. 14, table 2 | p. 41, table 18 | p. 41, table 18 |
| Report of 2026 | p. 44, table 16 and p. 45, table 17 (2026 only) | p. 18, table 1 (2026); p. 20, table 2 | p. 29, table 6 (2026 only) | p. 29, table 6 (2026 only) |

Values that these documents do not give, and so have no row: the Council path of the plan (it
predates the recommendation, and its table 40 gives only the reference trajectory of the
Commission of 21 June 2024), and the balance, the debt and net primary expenditure of 2027 to
2029 in the report of 2026, whose tables stop at 2026.

The third, {py:func}`core.tables.fiscal_commitments_laws.law_rows`, reads the six programming laws of
public finances (`programming-law-2009-2012`, `-2011-2014`, `-2012-2017`, `-2014-2019`, `-2018-2022`
and `-2023-2027`), typed by hand in the same way, with `commitment_type` `programming_law`. Each law
gives `net_lending` (the effective balance of general government, negative for a deficit) and
`gross_debt` (the debt of general government, as published: not the line "hors soutien financier à
la zone euro" of the laws of 2012 and 2014) in `pct_gdp`, for each year of its period, and nothing
for the year before the period, which is an estimate. `reference` is the article, with its point
(`art. 2, 1°`). `document` is the title of the manifest entry and `document_date` the date of the
law (not the date of its publication, which is the `last_update` of the manifest entry). The
text of each law is the one that the Parliament adopted at its last reading: a file that senat.fr
(the laws of 2009 and 2010) or assemblee-nationale.fr (the laws of 2012, 2014, 2018 and 2023,
whose last reading is in the Assemblée nationale) serves to a script, saved under the name that the
manifest gives. Légifrance answers 403 to a script, so the text of the Journal officiel is not
pinned; the open data of the Direction de l'information légale et administrative (DILA) serve only
to check that the tables of the trajectory are the same in the adopted text and in the law
published. The two rectificatifs (laws of 31 December 2012 and 22 January 2018) change no figure. No law of programming of public finances is newer than the law of 18 December
2023 (checked on 25 December 2026 on the open data of the Journal officiel up to 24 December 2026).

The fourth, {py:func}`core.tables.fiscal_commitments_finance_laws.finance_law_rows`, reads the
thirteen initial finance laws for 2014 to 2026 (`finance-law-2014` to `finance-law-2026`), typed by
hand in the same way, with `commitment_type` `finance_law`. Unlike a plan, a finance law is the
budget that the Parliament voted: its article liminaire gives the planned effective balance of
general government for the year of the law, in per cent of GDP, and this is the voted value that a
plan can be compared with. Each law gives one row: `net_lending` in `pct_gdp`, negative for a
deficit, `target_year` the year of the law, `document_date` the date of the law and `reference`
`art. liminaire, p. 3` (the page of the pinned file, which equals the printed page). The first
initial finance law that has an article liminaire is the law for 2014 (law 2013-1278 of 29
December 2013, article liminaire, page 3 of text adopted n° 267 of the Assemblée nationale), so
the years before 2014 have no row: no voted value in per cent of GDP exists for them. The article
liminaire prints several columns; only the line "Solde effectif" of the column of the finance
law for its own year is typed. For 2023 to 2026 the table also gives the forecast of the
programming law or bill for the same year, which is not typed: the column of the programming law
of 2023 gives -3.2 for 2026 in its article 3, and the law for 2026 prints -2.7 in its own plan
column. The structural balance and the Maastricht debt of the table are not typed. The amending
laws have an article liminaire too and are not read. The table of the law for 2026 leaves out about
2 billion euros of new spending, because of a clerical error that the Conseil constitutionnel noted
without a censure (decision 2026-901 DC, paragraphs 25 to 28); the row keeps the value that the law
prints. The text of each law is the one that the Parliament adopted at its last reading (the Sénat
for the law for 2025, the Assemblée nationale for the others; the texts for 2023, 2024, 2025 and
2026 follow the use of article 49, paragraph 3, of the Constitution), saved under the name that the
manifest gives. The Journal officiel prints the same thirteen values, and no rectificatif changes
an article liminaire (read on 26 December 2026 in the open data of the DILA). A reader that wants a
plan filters on `commitment_type` (`stability_programme`, `programming_law`, `medium_term_plan`)
and leaves out `finance_law`.

### Growth forecasts of the budget bills

`projects.public_finance.growth_forecasts` is the one builder of `budget_growth_forecasts`
(dataset `finance`, project 2): one row for each budget year from 1999 to 2025, with the growth of
real GDP that the budget bill of the year relied on, the growth that happened and their gap.

- The forecast of year t is the growth of GDP in volume for year t that the bill of year t relies
  on, as the government filed it, not the forecast of the latest stability programme: for 2014 the
  programme of April 2013 gives 1.2 and the bill 0.9. The bill gives it in its economic, social and
  financial report (RESF). The 27 documents are the 26 reports of the budget years 1999 and 2001 to
  2025 and, for 2000, the bill n° 1805 itself (its exposé général des motifs), because no report of
  2000 was found. Each is a source of kind `manual`: `resf-plf-<year>`, and `plf-2000-bill` for the
  bill of 2000. Its forecast is typed by hand in
  `core/sources/typed/<source id>/plf_growth_forecast.csv`, with its page of the PDF file (counted
  from 1, not the printed number). A budget year with no document has no manifest entry and no row;
  none is missing today.
- `document_date` is the date on which the bill was filed at the Assemblée nationale: the
  legislative file of senat.fr for 2001 to 2025 and, for 2000, the registration of the bill n° 1805
  at the Assemblée nationale (15 September 1999, which the file of senat.fr gives too).
  For 1999 the file of senat.fr gives 18 November 1998, which cannot be the filing date, because
  the report of the finance committee of the Assemblée nationale on the bill was registered on
  8 October 1998. No record of the filing date of 1999 was found, so `document_date` of 1999 is
  8 October 1998, an upper bound, and its manifest entry says so.
- The pinned files are the web editions of the reports (the Internet Archive copies of
  finances.gouv.fr for 1999, of the Forum de la performance for 2006 to 2017 and of the Trésor site
  for 2018 to 2025, and the copies of vie-publique.fr for 2001 to 2005), dated after the filing; they were not compared with the annex printed for the Assemblée
  nationale. For 2000, the file is the bill n° 1805 of assemblee-nationale.fr; the legal notice of
  that site forbids commercial reuse and asks for free distribution, the integrity of the
  document, its author, its source and a link, and it governs the copy of the file, which the
  project never puts online.
- When a document gives a range, the forecast is, in this order: (1) the figure that the report
  says the bill is built on (2009: a range of 1 % to 1.5 % and "construit sur une hypothèse de
  croissance de 1 %", so 1.0; 2008: a range of 2 % to 2 1/2 % and a bill built on the median, so
  2.25); (2) else the centre that the report names for its range (2002: "point moyen" 2.5; 2001:
  the centre of the ranges, 3.3); (3) else the midpoint of the range, and `reference` says so
  (2006 and 2007: 2 % to 2 1/2 %, so 2.25; the bill of 2000: 2.6 % to 3 %, so 2.8). A fraction
  printed as a symbol is a decimal (`2¼` is 2.25).
- The realised growth is `real_growth` of `macro_fr` (unit `pct`, no sector, `is_forecast` false),
  read through `Builder.reads` from the table of the same build, not from the AMECO file again. It
  comes from the latest AMECO release, not from the first estimate of each year, so a later release
  can revise it; the card gives the date of last update of the AMECO input.
- The gap (`growth_gap`) is the realised growth minus the forecast, in points of growth, rounded to the six
  decimals of AMECO. A year with no forecast or no realised growth has no row, and the build logs
  it: a row with an empty value would read as a gap of zero. A second `real_growth` row for a year stops
  the build.
- Each bill of 2010 to 2025 gives the planned balance of general government in per cent of GDP for
  its year, and each manifest entry names its page; the article liminaire of the bill first appears
  with the bill for 2014. The bills of 1999 to 2009 give it too, in the text or a table of the
  report; the bill of 2000 gives it in its exposé général des motifs. Each manifest entry names its
  page.
- A document that gives no forecast of its year, or a year with no realised growth, has no row. For
  1999 no stability programme came before the bill, so this year has no check against a programme.

### Plans of the State against votes and outturns

`projects.public_finance.commitment_deviations` is the one builder of `commitment_deviations`
(dataset `finance`, project 2), rule A of [test 2](test_2_voted_budget.md) and
[test 3](test_3_execution.md): one row for each test, target year and indicator that a plan gives.

- The plan of year t is the latest document of type `stability_programme`, `programming_law` or
  `medium_term_plan` that gives the indicator for t and is dated before 1 October of t-1. The two
  tests take the same plan. A pair with no such document has no row, and the build logs it. Two
  values of the latest document stop the build.
- Test 2 compares the plan with the balance of the initial finance law (`finance_law`), test 3
  with the closed years of AMECO in `macro_fr`. The gap is the vote or the outturn minus the plan,
  in points of GDP.
- `outturn_release_date` is the `last_update` of the manifest entry of the AMECO file: a later
  release can revise a past year.
- A row with no gap keeps its plan, and `no_deviation_reason` gives a code: `no_voted_value`,
  `debt_is_a_stock`, `no_outturn` or `not_in_tables`.
- `Builder.uses_sources` lists the sources of `fiscal_commitments` that give a plan or a vote
  (`COMMITMENT_SOURCES`): a new programme or finance law is added there, or the build stops when
  it gives a number. The four programmes of January 2001 and of December 2004, December 2006 and
  November 2007 are in it, as typed from their documents, and the file of the Commission
  (`scp-database`), for the balance of 2002 and for 2003 to 2005, 2007 and 2011 to 2015. The plan of
  2010 is the programming law of February 2009.
- `BALANCE_PLANS`, a part of that list, holds the plans of the balance, also those of the years that
  are not closed: `highlights` credits them. A new one is added with its rows; a test compares the
  list with the committed rows, because the build does not see a missing plan when its year gives no
  entry.
- The section of each page reads from the rows (`planned_source_id`) the years whose plan comes from
  the file of the Commission and not from the programme, and the year with a balance and a debt from
  two programmes (2002). The programmes with two scenarios are eight, listed here because no column
  gives the scenario: December 1998, January 2001, January 2002, December 2002, December 2003,
  January 2006, December 2006 and November 2007. In each of them the plan is the figure of the
  scenario with the lower growth, read in the programme or in the assessment by the Commission.

### Arithmetic of the debt

`projects.public_finance.debt_arithmetic` is the one builder of `debt_arithmetic` (dataset
`finance`, project 2), rule B of [test 3](test_3_execution.md): one row for each closed year of
general government that has all its inputs, from 1979.

- From the interest, the debt and the GDP, the table computes the apparent rate of the debt r and
  the growth g of GDP at current prices, as fractions, then the primary balance pb* that keeps the
  debt ratio at its level of the year before and the gap between the actual primary balance and pb*,
  in points of GDP. The part of the change of the debt ratio that the gap does not explain is
  `stock_flow_adjustment`. The debt ratio is the one that Insee publishes, with one decimal, so the
  adjustment of a year is right to about 0.1 point.
- The interest, the primary balance and the GDP are read from the AMECO series of `macro_fr`, the
  debt and its ratio from the Insee series (`insee-debt-sector`), through `Builder.reads`. The AMECO
  debt is not used: before 1995 it is not in the base of the Insee debt. A forecast year has no
  row, and neither has a year that lacks an input, which is never replaced.
- The gap does not depend on which interest is used: the primary balance is the net lending plus
  the interest, so another interest moves `pb` and `pb*` by the same amount.

### Revenue and budget balance

`projects.public_finance.revenue_balance` is the module of five tables of the dataset `finance`,
which the page « Recettes et solde budgétaire » shows, `projects.public_finance.budget_flows` the module of
`budget_flows`, which the same page draws, and `projects.public_finance.three_way` the module of
`state_budget_three_way`, which the page « Vue d’ensemble » shows. Each table keeps the values
as published. The tables that read `legislative_texts` select a line by
its label and its text, never by its level, because the level of a label can differ from one
text to another. An amount that a source leaves out is missing, never zero; a 0 that the source
prints stays 0, and its row has a reason instead of a gap. The tables of `core` that they
read come from the same build (`Builder.reads`), not from the files again.

- `legislative_totals_check` compares each total that `projects.public_finance.totals_check` covers
  (`Total prélèvements sur recettes`, `Total dépenses nettes du budget général`, `Total recettes
  fiscales`) with the sum of its lines, for each text and year. A text that does not give all the
  lines has no sum and no mark. The mark is set when the gap is more than 1 euro. The totals that
  do not equal their lines are those of the section on `legislative_texts` above; the page
  « Recettes et solde budgétaire » names them.
- `revenue_vote_execution` puts `LFI` against `Exécution` for the revenue lines. The gap is
  executed minus voted, and its percentage is on the absolute voted amount. The levies on revenue
  are positive in this table. `no_gap_reason` is `forecast_not_in_file` for the line `Fonds de
  concours et attribution de produits` when the file gives 0 as voted amount (it is not read as a
  forecast), and `lines_differ_from_total` for the lines of a total that `legislative_totals_check`
  marks for `LFI` or `Exécution`: at least one published value of that text is wrong and the check
  does not say which, so no line gets a gap, and the total keeps its own.
- `revenue_sections_vote_execution` puts the voted stage against the collected stage of
  `state_revenue_lines`, for each year that has both (2024 only; the sources of the other years are
  in [Revenue sources](revenue_sources.md)). It keeps the sections (level 3) and the category
  totals (level 4) only, because the collected amount of a line below a section is 0 where the file
  gives none. The levies on revenue are negative, as published. The
  file gives the refunds of line 18 in a row of its own, with a voted amount of 0, under the label of
  the second total of section 17, and the voted amount of the tax total is 7.79 billion euros
  above the finance law, so these two rows have no gap (`line_18_voted_not_in_file`) and the
  fonds de concours compare on their total only (`fonds_de_concours_total_only`).
- `budget_balance_years` and `budget_balance_months` give the line `Solde budgétaire`, negative for
  a deficit. The months are the totals from January as published, and the flow of a month is the
  total minus that of the month before.
- `state_budget_three_way` gives, for each year, three series in euros of each year: `had` is
  `Total recettes nettes du budget général` minus `Total prélèvements sur recettes` plus
  `Fonds de concours et attribution de produits`, all of `Exécution`; `decided` is `Total dépenses
  nettes du budget général` of `LFI`; `done` is the same total of `Exécution`. A year that lacks a
  part of a series has the series missing, not 0. `is_marked` is true when `totals_check` marks
  the total (a gap of more than 1 euro with the sum of its lines); the amount is then the
  published one, with `lines_sum_eur` beside it (for `had`, the amount that the lines of the
  levies give). With `done` as the sum of the seven spending lines, `had` minus `done` plus
  `Solde des comptes spéciaux` plus `Solde des Budgets annexes` equals `Solde budgétaire` within
  1 euro for each year of `Exécution`, 2013 to 2025; with the published total of 2019 to 2021 it
  is off by 6.35, 53.61 and 37.05 billion euros.
- `budget_flows` gives, for each executed year with revenue lines, the flows of the chart
  « D’où vient l’argent et où il va », all through one node, the budget général: the taxes, the
  non-tax revenue, the fonds de concours, the deficit (`Solde budgétaire` with its sign reversed)
  and each balance above zero of the special accounts and the annex budgets in; the executed
  payment credits by mission family, the two levies on revenue and each balance below zero out.
  The convention for the refunds is the one of [Test 1](test_1_vote_and_execution.md): the
  revenue is net of the refunds of State taxes and the spending leaves out programme 200; the
  refunds of local taxes (programme 201) are an outflow in every year, and for 2013 to 2022, where
  the net revenue of the source is also net of them, the line
  `Remboursements et dégrèvements d'impôts locaux` is added back to the taxes. The year is drawn
  when the inflows and the outflows differ by at most 5 million euros; else it has one row with no
  flow, the reason `not_balanced` and the gap in `gap_eur`. The other reasons are
  `text_line_missing`, `spending_missing` and `negative_flow`. A programme with no mission family
  in `nomenclature` stops the build. The net spending of `legislative_texts` is not read, because
  the file shifts it by one year in 2019 to 2021; the spending comes from `state_budget_lines`. A
  flow of 0 has no row (`Solde des Budgets annexes` of 2013 to 2016 is one). A surplus would be an
  outflow with the label `Solde budgétaire`. The check does not see a missing flow under the
  tolerance (`Public transformation and civil service` in 2018) or a mission in the wrong family.

The rule of the test that compares a vote with its execution is on the page
[Test 1](test_1_vote_and_execution.md).

### Voted and executed spending and staff

`projects.public_finance.spending_voted_executed` is the module of `spending_voted_executed` (one row
for each year, budget part, programme and title group) and of `spending_voted_executed_programme`
(all title groups together), and `projects.public_finance.staff_voted_executed` the module of
`staff_voted_executed`. The page « Dépenses » shows the three. The rules and their
reasons are on the page [Test 1](test_1_vote_and_execution.md); the tables apply them so:

- Payment credits (`CP`) only. A missing figure is missing, never zero: the row then has no gap, and
  `no_gap_reason` says why.
- A programme with a row `unsplit` in one stage is compared on its total, in one row with the title
  group `unsplit`.
- The steps between `voted` and `opened` are the stages of `state_budget_lines` with the same names;
  the files give them from 2023.
- The staff is in full-time equivalents worked (ETPT). Its gap follows the same rule
  (`projects.public_finance.gaps`), so the two subjects give the same reasons.

### Highlights

`projects.public_finance.highlights` is the one builder of `highlights` (dataset `finance`,
project 2): one row for each gap that the rules of the page [Highlights](highlights_rules.md) select.
`projects.public_finance.highlights_rules` holds the thresholds and the lists with their reasons,
and `projects.public_finance.highlights_entries` one function for each rule.

- The rules read the marts through `Builder.reads` and compute none of their gaps again. A threshold
  is compared with the value that the mart holds: the percentages of the spending have six decimals,
  and those of the revenue are not rounded. The GDP of rule 2 comes from the AMECO series of
  `macro_fr`, as in `debt_arithmetic`.
- A row has the figures of the year in `figures_year`: the last year of its series for rule 1, the
  year of the largest executed amount for rule 5 (the most recent of two equal ones), the year of
  the entry for the others. A figure that its rule does not use is missing, and so is a voted amount
  that the source does not give: a zero is a zero of the source.
- `rule` and `rank` give the order of the list. `page` is the path of the page of the site that shows
  the figures, with no extension, and `programme_kind` is a code: the site gives the words.
- `source_ids` gives the manifest ids of the files of the figures of the row, joined by `; `.
- The mart declares the sources of the balance that rule 3 reads in `commitment_deviations`, and the
  one AMECO file that it reads in `macro_fr` (`Builder.uses_sources`). It credits every source of its
  other marts: a year with no entry was checked too. For the spending this list also holds the
  sources of `nomenclature`, which that mart credits in full.

### General government

`projects.public_finance.general_government` is the one builder of `general_government` (dataset
`finance`, project 2): one row for each year from 1978, indicator, sector, unit and source, read from
`macro_fr` of the same build. The table is national accounts (ESA 2010), not the budget accounting of
the State; the page « Toutes les administrations publiques » shows it.

- Indicators: the deficit (`net_lending`, negative for a net borrowing) and the Maastricht debt
  (`gross_debt`) of general government (`S13`), of its three sub-sectors central government
  (`S1311`), local government (`S1313`) and social security funds (`S1314`), and of the State
  (`state`) and the ODAC (`odac`), in euros and in per cent of GDP; the net debt (`net_debt`) of
  general government, in euros only, because `macro_fr` holds no share of GDP for it, from 1995.
  `state` and `odac` are the two parts of `S1311`: the table never sums them with it.
- The table starts in 1978, the first year of `FIRST_YEAR_STATE_ODAC`: the debt by sub-sector and
  the split of central government into the State and the ODAC start there in Insee base 2020, so
  each indicator has the same first year. A year before has no row.
- Producer of each measure, because `macro_fr` holds two of them for the same year, indicator and
  sector `S13` and they differ after a revision:
  - the deficit of `S13` is the AMECO series (`ameco-net-lending`), because it also gives the
    forecast years (`is_forecast`) and equals the Insee deficit within 0.002 billion euros in each
    closed year;
  - the debt of `S13` is the Insee series (`insee-debt-sector`) in each year that Insee holds, in
    one base, because before 1995 the AMECO debt is 6.1 to 18.5 billion euros above it (see above);
    the AMECO debt (`ameco-gross-debt`) gives only the later years, per unit: the forecast years and
    an outcome year that the Insee workbook does not hold yet. `gross_debt_linked` is not read;
  - the sub-sectors, the State and the ODAC are Insee series (`insee-deficit-sector`,
    `insee-debt-sector`), and the net debt is `insee-net-debt`.
- The builder declares these five source ids in `Builder.uses_sources`, so the card, the block
  « Sources et méthode » and the CSV file credit them and not the other sources of `macro_fr`;
  `build` stops if a source that it leaves out would change a row. A missing value is a missing
  row, never zero.

### State stock marts

`projects.public_finance.assets_and_debt` holds the four builders of the page « Patrimoine et dettes
de l’État » (dataset `finance`, project 2). Each one reads a table of the same build (through
`Builder.reads`), keeps the `source_id` of its rows, and gives a month or a year that its series
does not give no row, because a row with a gap would read as zero.

- `state_balance_totals`: the three totals of the balance sheet of the State, by year and section
  (`assets`, `liabilities`, `net_position`), taken from the lines of `state_balance_sheet` that
  carry the labels of the producer (`TOTAL ACTIF (I)`, `TOTAL PASSIF (hors situation nette) (II)`,
  `SITUATION NETTE (III = I - II)`): other lines repeat their label in a year and section. General
  accounting of the State, in euros.
- `state_negotiable_debt`: the `state_debt` series of `macro_fr` for the sector `state`, in euros,
  one row for each month, as an exact amount in euros and cents (the build stops on an amount with
  more than 2 decimals); for the securities indexed to inflation, the value includes the rise of
  the capital accrued so far (the budget documents call this amount « valeur actualisée »). The
  sector `state` in euros also holds the yearly `gross_debt` and `net_lending` of Insee, so the
  series is chosen by its indicator. The page does not add this debt to the liabilities of the
  balance sheet: the same securities are in both, counted with other rules.
- `state_debt_interest`: the payment credits (CP) at the stage `executed` of programme 117 of the
  general budget, summed over the title groups, one row for each year. Budget accounting. The rows
  of a year must come from one source; two sources stop the build.
- `long_term_rate_monthly`: the `long_term_rate` series of `macro_fr` (the Maastricht criterion
  bond yield of Eurostat), in per cent a year, from January 2006, the first year of the page;
  `macro_fr` keeps the series from 1980.

Each builder declares the source ids that it uses in `Builder.uses_sources` (the balance sheet
`state-balance-sheet`, the debt `insee-state-debt`, the rate `eurostat-long-term-rate`, the interest
the sixteen files of executed credits, 2010 to 2025), so the card, the block « Sources et méthode »
and the CSV file credit those and not the other sources of the table that it reads.

The page shows the tables with one row for each year (the last month of the year for a monthly
series); the CSV file of a monthly mart gives every month.

## Check

- {py:func}`core.tables.writer.write_table` checks a table against the schema and the key of
  the table before it writes the file; it writes no file for a table that breaks them.
- `validate` reads the written files back and checks them against the schemas, the builders,
  the manifest, and the sources of the rows against the source ids of the file.
- `coverage --check` compares the row counts of the built State budget tables, by year, stage
  and budget part and by year and source, with the summaries committed in `docs/coverage/`, and
  exits 1 when a count differs; the monthly refresh runs it after the publish. The page
  [Coverage and quality](_generated/coverage.md) shows these counts, says why an empty cell is
  empty, and gives the traps and the change notes of each source.
- `publish` stops before any upload when the pinned checksum of a file of an input is not the one
  that was recorded with its date of last update ([Changed pins and the series
  checksum](develop.md#changed-pins-and-the-series-checksum) says which checksum counts). The
  monthly refresh does not publish the datasets that read a changed pin, and reports the change in
  its own issue, "Pinned source changed upstream". Nor does it publish the datasets that read a
  source whose host did not answer, limits the rate of requests or asks to wait: the run then fails
  after the publish, with the issue "Data refresh failed". The datasets that read a table of a
  blocked dataset are not published either; the other datasets are published, unless a step fails
  before or during the publish, for example the fetch when it passes its time limit. The page
  [Pipeline reference](develop.md), sections [Publishing](develop.md#publishing) and [Monthly
  refresh](develop.md#monthly-refresh), gives the details.
