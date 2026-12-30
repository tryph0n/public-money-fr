# State budget model

This page gives the rules that turn the State budget files of 2010 to 2025 into two shared
tables: `state_budget_lines` (one amount for each year, budget part, programme, title group,
stage and credit type) and `nomenclature` (the labels of each year and programme). The parsers
of the five generations of files must apply these rules, so that one amount gets the same stage,
budget part and title group in every year. {py:mod}`core.tables.state_budget` builds `state_budget_lines` from the parsers of the budget
files; the executed stage of 2021 and 2022 comes from the RAP synthesis workbooks, through rows and label frames committed from the files that a person downloads by hand. The schemas of the two tables are in
`core/tables/schemas.py`; the writer refuses a row that breaks them.

The figures on this page were measured on the full files on 27 November 2026, unless the text
gives another date.

| Generation | Years | Files |
| --- | --- | --- |
| G1 | execution 2010 to 2012, voted 2010 to 2014, bill 2013 and 2014 of the annex budgets | records of data.economie.gouv.fr, by programme, action and title (by category in voted 2013); for the annex budgets of 2010 and 2011, one CSV attachment by programme and action, with no title |
| G2 | execution 2013 to 2016, voted 2015 to 2017, bill 2015 and 2018, bill 2015 to 2018 of the annex budgets | pivot-table exports with a preamble (`Gestion;<year>`, `Type budget;<label>`) before the header |
| G3 | execution 2017 to 2020, voted 2018 to 2020, bill 2019 and 2020, bill 2019 of the annex budgets | long files, records and workbooks by programme, action, sub-action and category (the bill files of 2019 are flat CSV files by mission and nature, header on the first line, with the title code, the mission code and the programme label: `core.tables.bill_2019`; the bill files of 2020 are long files of codes, header on the first line, with `typeBudget`, `titre` and `categorie`: `core.tables.bill_2020`) |
| G4 | voted 2021 to 2023, bill 2024 and 2025 | bill, amendments and vote, with title 2 and other-title columns (the bill records of 2024 and 2025 give one record by programme, action, sub-action, category and title, with `type_mission`, `code_titre`, `ae_plf` and `cp_plf`: `core.tables.bill_2024_2025`) |
| G5 | 2023 to 2025 | annex files of the settlement bill (`Annexe1-*`, `Annexe2-*`) and the annex budget files (`BACEA-*`, `BAPOIA-*`) |
| RAP synthesis | execution 2021 and 2022 (credits and staff), executed staff 2023 to 2025 | workbooks of budget.gouv.fr (`RAP_synthese_2021.xls`, `RAP2022_synthese_chiffres.xls` and the workbooks of 2023 to 2025), downloaded by hand |

## Layout of the G2 files

The 38 G2 files that the parsers read (the 24 budget files checked on 26 November 2026, all
8,109 data rows, the 4 staff files of 2016 and 2017, and the 5 bill files of 2015 and 2018,
4,110 data rows, checked on 22 December 2026, the 4 annex budget files of the bills of 2015
to 2018, 20 data rows, and the nomenclature file of the bill of 2015) are of seven kinds.
{py:mod}`core.parse.pivot` reads 37 of them; the nomenclature file has no preamble, and
{py:mod}`core.tables.bill_annex` reads it with its header on line 1. `read_pivot` finds the header by its first cell
`Mission`, compares preamble labels and column names without case and without the spaces
around them (` CPLF` is `CPLF`), and ignores the empty columns at the end of a line and the
lines with no cell at the end of the file (the bill files of 2018 end with the line `;;;;;;;;`).

| Kind | Before the header | Header |
| --- | --- | --- |
| Execution by mission and title, 2013 to 2016 | `GESTION;<year>`, `Type budget;<part>` (`All` in 2013 and 2014), an empty line, then `AE;;;;;TITRE;...` or `CP;;;;;TITRE;...` | line 5: `Mission;Programme;Libellé programme;Action;Libellé action;T1;...;T7;Total général` |
| Voted by action and title, 2016 and 2017 | `Gestion;<year>`, `Type Budget;<part>`, `;;;;;Données;...` | line 4: `Mission;Programme;Action;Libellé action;Titre;AELF 2015;AEPLF;AEAMT;AELF;CPLF 2015;CPPLF;CPAMT;CPLF` (`AELF 2016` and `CPLF 2016` in 2017) |
| Voted annex budgets by programme, 2016 and 2017 | `Gestion;<year>`, `Type Budget;Budgets annexes`, `;;;Données;...` | line 4: `Mission;Ministère;Programme;AE Titre 2;AE Autres titres;Total AE;CP Titre 2;CP Autres titres;Total CP` |
| Bill of the annex budgets by programme, 2015 to 2018 | `Gestion;<year>`, `Type Budget;Budgets annexes`, `;;;Données;...` (`GESTION;<year>`, `TYPE BUDGET;...` in 2017 and 2018) | line 4: `Mission;Ministère;Programme;AE Titre 2;AE Autres titres;Total AE;CP Titre 2;CP Autres titres;Total CP` (the case of the column names changes from a file to another) |
| Nomenclature by destination of the bill, 2015 | none | line 1: `Phase;Type de Mission;Mission;Code Programme;Programme;Code Action;Action`; the last lines hold separators only |
| Bill by action and category, 2015 and 2018 | `Gestion;<year>`, `Type Budget;<part>` (`GESTION` and `TYPE BUDGET` in 2018; `Comptes spéciaux et Comptes de concours financiers` in the one file of the special accounts and the loan accounts of 2015), `;;;;; Données;...` | line 4: `Mission;Programme;Action;Catégorie; Libellé catégorie;AELF 2014; AEPLF;CPLF 2014;CPPLF` (`AELF 2017` and `CPLF 2017` in 2018) |
| Voted staff by programme, action and job category, 2016 and 2017 | `Gestion;<year>` (`GESTION` in 2017), `Type Budget;<part>` (`TYPE BUDGET` in 2017), `;;;;;Données;...` | line 4: `Mission;Programme;Action;Code catégorie d'emploi;Catégorie Emploi;ETPLF 2015;ETPPLF;ETPAMT; ETPLF` (`Code Catégorie d'Emploi;Catégorie d'Emploi;ETPLF 2016` in 2017) |

- Year: the preamble year must be the expected year, because dataset ids and titles give wrong
  years. `expected_year` gives it: the year of the manifest entry, or the year that the parser
  passes when the entry covers several years (the voted 2016 entry covers 2015 and 2016).
  `LFI2017-T2_HT2-CCF-Programme.csv`, served in the voted 2017 dataset, starts with
  `Gestion;2016` and fails.
- Credit type: only the execution files have it (the line above the header starts with `AE` or
  `CP`); the voted files give it in the column names.
- A data row whose programme code is not three digits fails, because a total row must never
  become a programme. The 24 files hold none; other G2 files do (`Total 12` in
  `LFI2017-ETP-BA-Ministere.csv`). The staff files of 2016 and 2017 have a total row for each
  mission, with an empty programme and a mission cell that starts with `Total`: their parser,
  {py:mod}`core.tables.voted_staff_2016_2017`, calls `read_pivot` with `drop_totals=True`, which
  drops these rows. Any other row with no three-digit code still fails; a row with no cell at all
  is dropped.
- A column name that comes twice in the header fails with the file and the names, because
  `pandas` would rename the second one and no later check would see it.
- An empty cell gives no row and a published `0` gives a row of 0. An amount in scientific
  notation fails with the file, the line and the column: the 37 files that `read_pivot` reads
  hold none, so a new one means that the file changed and its amount has lost digits.
- The shared steps of the parsers are `pivot_title_group` (`2` gives `T2`; `1` and `3` to `7`
  give `other`; any other code fails), `rows_off_total`, which lists the lines of an execution
  file whose `Total général` is not the sum of its titles, `title_cells_to_long`, which reshapes
  the title columns `T1` to `T7` of an execution file to one `title` column and one `amount`
  column, `rows_off_vote`, which lists the lines of a voted file whose bill plus amendments is
  not the vote, `previous_year_columns` and `year_before_column`, which find the columns
  `AELF 2015`, `CPLF 2015` (or `ETPLF 2015`) and check that they name the year before (the voted
  2015 parser and the staff parser call them), and `pivot_rows`, which gives the rows of
  `state_budget_lines` and the label frame.
  The label frame has the programme label where the file gives one (`Libellé programme` of the
  execution files; the voted and bill files give none), the mission label from `Mission`, and no
  mission code.
- An error of a row names the file and its line in the file, counted from 1, and the column
  for an amount: a programme code that is not three digits, an amount that is not a number. A
  header with no column `Programme` fails with the file.

## 0. Grain and columns

- One row of `state_budget_lines` for each year, budget part, programme, title group, stage and
  credit type. This is the key of the table. The programme is the finest grain: a parser sums
  the actions, sub-actions and categories of a programme.
- Commitment credits (AE) and payment credits (CP) are two rows. A column that gives one amount
  for both gives one AE row and one CP row with the same amount: `EXEC T2 (AE=CP)` of the
  execution 2017 staff file, `T2 AE=CP LFI 2018` of the voted 2018 staff file and
  `exec_t2_ae_cp_2018_rap_2018` of execution 2018.
- The four budget parts are kept apart. A total names the parts that it covers, because the
  files of some years do not hold all four parts.
- An empty source cell gives no row: it is never a zero, because an empty cell is not a
  published zero. A `0` cell is a published amount and gives a row. Negative amounts are kept.

Missions and programmes, the two levels of the vote, are defined by article 7 of the organic law
n° 2001-692 of 1 August 2001 on finance laws (loi organique relative aux lois de finances, LOLF;
[version quoted](tests_common_rules.md#version-of-the-lolf)):

- A mission is a set of programmes that serve one public policy: *"Une mission comprend un ensemble
  de programmes concourant à une politique publique définie."* It can group programmes of several
  ministries. Parliament votes the credits of the budget général by mission (article 43). Example:
  the mission « Sécurités ».
- A programme is a part of a mission. It groups the credits of one ministry for one action or a
  consistent set of actions, with its own objectives and expected results: *"Un programme regroupe
  les crédits destinés à mettre en oeuvre une action ou un ensemble cohérent d'actions relevant d'un
  même ministère"*. The credits are opened by programme, and the money of one programme cannot pay
  for another without a formal act. Example: programme 176, « Police nationale », of the mission
  « Sécurités ».
- Two missions hold « dotations » and no programme: the credits of the public powers (Parliament,
  the presidency) and the credits for unforeseen spending and general pay measures. The tables give
  each dotation as a programme with its own code, for example 511, « Assemblée nationale ».

The finance laws of a year set its missions and programmes, so a mission or a programme can change
its name, its content or its code from one year to the next
([Programme and mission changes](nomenclature_changes.md)).

Code columns:

| Column | Table | Definition |
| --- | --- | --- |
| `year` | both | year of the amounts (the year of the finance law), read in the file or in its manifest entry, never in a dataset id |
| `budget_part` | both | `BG`: budget général (general budget); `BA`: budgets annexes (annex budgets, programmes 6xx); `CAS`: comptes d'affectation spéciale (special allocation accounts, programmes 7xx); `CCF`: comptes de concours financiers (financial loan accounts, programmes 8xx) |
| `programme_code` | both | three digits as published, stored as text; the voted 2023 records give it as a number (`166.0`), which the parser writes as `166` |
| `title_group` | `state_budget_lines` | `T2`: title 2, staff costs; `other`: titles 1 and 3 to 7; `unsplit`: the file gives no title for the amount |
| `stage` | `state_budget_lines` | step of the budget that the amount describes (table below) |
| `credit_type` | `state_budget_lines` | `AE`: autorisations d'engagement, the ceiling of the legal commitments of the year; `CP`: crédits de paiement, the ceiling of the payments of the year |
| `basis` | `state_budget_lines` | `budget`: budget files, including the RAP synthesis workbooks of 2021 and 2022; `pdf_extraction`: amounts extracted from PDF files (2006 to 2009, not loaded yet) |
| `source_id` | `state_budget_lines` | manifest id of the source of the row (see the data catalogue) |
| `mission_code` | `nomenclature` | two letters as published (`JA`); from the files of the year, or from the nomenclature datasets for 2011, 2012, 2024 and 2025; null where neither gives it, or where the dataset gives a code but the table has no mission label or a different one |
| `mission_family` | `nomenclature` | stable group of missions, so that a renamed mission keeps its group (rule 6) |
| `source_id` | `nomenclature` | manifest id of the file that gives the programme and its budget part that year (rule 1) |
| `programme_label_source_id` | `nomenclature` | manifest id of the source of `programme_label`; never null |
| `mission_label_source_id` | `nomenclature` | manifest id of the source of `mission_label`, from which `mission_family` is set; null where the mission label is null |
| `mission_code_source_id` | `nomenclature` | manifest id of the source of `mission_code`; null where the code is null |

Stages:

| Stage | Definition | Years |
| --- | --- | --- |
| `bill` | credits of the finance bill (projet de loi de finances, PLF), as the government tabled it | where the file of the finance law gives it: voted 2011 to 2014, 2016, 2017, 2021 to 2023; from the files of the bill: 2015 (budget général, annex budgets, CAS and CCF), 2016 and 2017 (annex budgets), 2018 and 2019 (budget général, annex budgets, CAS and CCF), 2020 (budget général, annex budgets, CAS and CCF); from the records of the bill: 2013 and 2014 (annex budgets), 2024 and 2025 (budget général, annex budgets, CAS and CCF) |
| `amendments` | change of the bill made by the amendments that Parliament adopted; it can be negative | as `bill`, except 2013 to 2020, 2024 and 2025 for the parts that come from the files of a bill, which give no amendments |
| `voted` | credits of the initial finance law (loi de finances initiale, LFI) | 2010 to 2025 |
| `amending_laws` | change made during the year by another finance law (an amending finance law, or a finance law of end of management) or by a decree that cancels credits; the column `LFR` of the files holds all three | 2023 to 2025 |
| `carried_over` | credits carried over from the year before (reports from year N-1) | 2023 to 2025 |
| `regulatory_moves` | changes made during the year by decree or order: transfers, moves between programmes, decrees of advance | 2023 to 2025 |
| `funds_attached` | credits opened from fonds de concours and attributions de produits (FDC and ADP), money given to the State for a set use, or paid for a service of the State | 2023 to 2025 |
| `asymmetric_fungibility` | credits moved from title 2 to other titles inside a programme (fongibilité asymétrique); for the BAPOIA annex budget, its moves between titles (`Fongibilite_intertitres`) | 2023 to 2025 |
| `opened` | all the credits open for the year: `voted` plus the five stages above | 2023 to 2025 |
| `executed` | credits used in the year: AE consumed, CP spent; the net amount where a file gives a gross and a net amount | 2010 to 2025 |

Some years lack a budget part or a stage, for example 2015, 2018, 2019 and 2020
have `bill` but no `amendments`. The page [Coverage and quality](_generated/coverage.md) gives
the row count of each year, stage and budget part, and says why a cell is empty.

## 1. Label frame

`state_budget_lines` has no label column, and `nomenclature.mission_family` is not nullable, so
a parser cannot write `nomenclature` rows. Each parser returns a label frame next to its budget
rows. The label frame is not a published table. It has no `mission_family`, because the
nomenclature build ([#27](https://github.com/tryph0n/public-money-fr/issues/27)) sets it from two reviewed files (rule 6). Its schema is `LABEL_FRAME` in
`core/tables/schemas.py`, with the key `LABEL_FRAME_KEY`; a parser checks its frame with
`validate_table(frame, "label_frame", schema=LABEL_FRAME, key=LABEL_FRAME_KEY)`.

| Column | Type | Rule |
| --- | --- | --- |
| `year` | int16 | year of the amounts, as for the budget rows |
| `budget_part` | string | as in `state_budget_lines` |
| `programme_code` | string | three digits, as in `state_budget_lines` |
| `programme_label` | string, nullable | as published, with the spaces around it removed (in the G5 files, without the code at its end, `... - 176`); null where the file gives no programme label (the voted files of 2010 to 2017, except the voted annex budget file of 2011, which gives the labels of 2010 and 2011) |
| `mission_code` | string, nullable | two letters as published; null where the file gives no code. Never read from a label |
| `mission_label` | string, nullable | as published; null where the file gives no mission |
| `source_id` | string | manifest id of the file |

- One row for each year, programme and source file. The nomenclature build merges the frames
  of a year, because `nomenclature` has one row for each year and programme: a value given by
  one file of the year fills the row that the other files of that year share.
- Where the files of one source give two labels for one programme, the parser keeps the longer
  label if the shorter one is its start (a label cut by the file), and fails otherwise.
- A label frame can hold a programme that has no budget row (a nomenclature file lists every
  programme). The nomenclature build keeps only the years and programmes of the budget rows,
  and lists the frame rows that it drops.
- A bill gives `nomenclature` only the programmes that no other file of its year gives, because
  a bill can differ from the finance law: before the merge, `drop_bill_labels` drops the label
  rows of a bill source (`core.tables.bill_sources`) for a year and programme that the frame of
  another source gives, so a bill changes no label, code or budget part that another file gives.
  The bills of 2018 and 2020 add no programme, and the annex budget files of the bills of 2016 to 2019 give no label. The bill of 2015 adds the five annex budget programmes 612, 613, 614, 623 and 624, which no other file of 2015 gives: its file of the nomenclature by destination gives their programme label and their mission label, and no mission code. The bill of 2019 adds programmes 791 and 792
  (mission `YL`, special account for clean vehicle grants), which the vote of 2019 does not give;
  the page [Programme and mission changes](nomenclature_changes.md) lists them under "Programmes that
  only a bill gives". The bill of 2024 adds programme 382, and the bill of 2025 adds programme 369
  and the programmes 372 to 377 and 383 of the mission `AQ` (Audiovisuel public), which no other
  file of their year gives; the page lists them too. Programme 863 of the bill of 2018 has empty bill
  cells and no budget row, so the build lists it among the frame rows that it drops.

The function `build_nomenclature` of `core/tables/nomenclature.py` merges the frames of each
year with these rules:

- The budget part of a programme is the same in all the frames and budget rows of a year, else
  the build fails. Two mission codes for one programme in one year make it fail too.
- Labels are compared with case, spaces and apostrophes (`'` and `’`) made uniform. Where two
  files of a year still give two labels, the label of the execution file of the year wins,
  because it is the last file published for the year; the build lists each such label. If no
  file of the two is an execution file, the build fails.
- One exception: where each label of a year and programme is the start of the longest one, in
  the compared form with all white space removed (no-break spaces included), the longest label
  wins, in the text of its file, execution file or not, because a file can cut a long label
  (the execution file of 2023 cuts the label of programme 379 at 254 characters). The build
  lists each label kept this way. Labels whose compared forms are equal with no white space
  (`«Ségur»` and `« Ségur »`) follow the rule above.
- A null programme label of 2010 or 2015 takes the label of the same code in the next year (2011
  or 2016), because the voted amounts of these two years come from the 2011 and 2016 files and
  use the programmes of the next year; the build lists each label filled this way, with the year
  that gave it. Any other null programme label, and a null label of 2010 or 2015 that no file of
  the next year gives, comes from the finance law of the year (rule 6), and the
  build lists it. With no typed label there, the build fails, even where a later year labels the code,
  because the label of a later year can differ from the label voted that year (programme 624 is
  named differently in 2012 and in 2017).
- A null mission label of 2024 or 2025 takes the mission label of the bill of the year (the
  PLF 2024 and PLF 2025 records) where it gives the programme; the build lists it.
- A null mission code of 2011, 2012, 2024 or 2025 takes the code of the dataset of the same year
  (`nomenclature-2011`, `nomenclature-2012`, `plf-2024-bill`, `plf-2025-bill`) where the dataset
  gives the programme and its mission label equals the mission label of the table, compared as
  the labels are; else the code stays null and the build lists the programme, with the reason
  (not in the dataset, no mission label in the table, or mission labels that differ) and both
  labels, because the bill can differ from the law and a code of another mission is wrong. A
  code is never read from a label or taken from another year; the amounts of these two bills
  give the stage `bill` of `state_budget_lines`, not a code or a label.
  A programme that a dataset gives with two codes, or with two mission labels, makes the build
  fail. The codes of the other years come from the frames (rule 1), so the code stays null in
  2010 and 2013 to 2016, and for the programmes that no file of 2017 or 2023 gives with a code.
- Each value names its source, because the values of one row can come from several files. The label,
  the mission label and the mission code each have a column for the source of the value kept or
  filled by the rules above; where two files of the year give the same value, it is an execution
  file first, then the first id. `source_id` names the file of the programme and its budget part: of
  the files with a budget row of the programme in the year, an execution file first, a bill last,
  then the first id. A null value names no source. The family of a row with no mission label comes from
  a settlement law (rule 6) that is not in the manifest, so it names no source either: the change
  note of the table names these laws. The build fails on a value with no source and on a source that
  the table does not list. `core.tables.schemas.source_columns` gives the columns that each source
  column covers.
- The build returns the table with these lists (class `Nomenclature`), because the page of the
  changes between years ([Programme and mission changes](nomenclature_changes.md)) is written from
  them. `Nomenclature.to_folder` writes the table and the lists as Parquet files, and the command
  `uv run python -m core nomenclature-page --lists-dir DIR` writes the page from that folder. The
  command `build` writes the folder for the table `nomenclature`: `data/build/nomenclature` with the
  default `--build-dir`, else `<build dir>/nomenclature`, which `--lists-dir` then names.
  `nomenclature-page` reads the folder it is given and does not check that the lists are those of
  the latest build; it prints the folder it read.

## 2. Budget part

The parser reads the part from the part column or the preamble line of the file, where there is
one. A label that the table below does not list makes the parser fail.

| Files | Column or preamble line | Values |
| --- | --- | --- |
| G2 | preamble line `Type budget;<label>` or `Type Budget;<label>` | `Budget général` gives `BG`, `Comptes d'affectation spéciale` `CAS`, `Comptes de concours financiers` `CCF`, `Budgets annexes` `BA`; `All` (execution 2013 and 2014) and `Comptes spéciaux et Comptes de concours financiers` (bill 2015) give no part, so the code rule applies |
| G3 | `Type de Budget (Hors Budgets annexes)` (field `type_de_budget_hors_budgets_annexes` in the records), `Type de Budget` in the staff files and in the bill files of 2019 (field `type_de_budget` in the staff records of voted 2019) | the labels `Budget général`, `Comptes d'affectation spéciale`, `Comptes de concours financiers`, `Budgets annexes`; the execution 2018 dataset by action gives the codes `BG`, `CAS` and `CCF` in this column |
| G3 | `typeBudget` (execution 2019 and 2020, voted 2020, bill 2020) | `BG`, `CAS`, `CCF`, `BA` |
| G4 | `Type Mission` (2021, 2022), `type_mission` (2023) | `BG`, `CAS`, `CCF`, `BA` |
| G4 | `type_mission` (bill 2024 and 2025) | `BG`, `CAS`, `CCF`, `BA` |
| G5 | `Categorie` of `Annexe2-Etat_AE` and `Annexe2-Etat_CP`, 2024 and 2025 | `Comptes d’affectation spéciale` (with a typographic apostrophe) gives `CAS`, `Comptes de concours financiers` `CCF` |
| RAP synthesis | `Budget`, the second column of the sheet `Crédits` | `BG`, `BA`, `CAS`, `CCF` |

Where the file gives no part, the part comes from the first digit of the programme code: `6`
gives `BA`, `7` gives `CAS`, `8` gives `CCF`, any other digit gives `BG`. This rule agrees with
the part column in every file that has both: voted 2021 and 2022 (`Type Mission`), voted 2023,
`Annexe2-Etat_CP-2024.csv` (its 17 CAS rows are 7xx, its 23 CCF rows are 8xx), execution 2019
and 2020 (`typeBudget`), the bill files of 2020 (`typeBudget`, 2,227 rows, no code differs),
execution 2012 (its CAS and CCF missions) and the 12 files by mission of
execution 2015 and 2016, whose preamble gives the part (2,648 rows, no code differs), and the
bill files of the budget général of 2015 and of the three parts of 2018 (3,999 rows; the parser
fails on a code of another part). The
programmes 401 to 412 and 414 of execution 2014 are in budget général missions, so they are `BG`.

A parser whose file holds only some parts fails on a code of another part, because the code
rule must not invent a part that the file does not hold. For example, the `Annexe1` files of
2023 to 2025 hold the budget général only, and the annex budget files of 2023 to 2025 hold the
annex budgets only.

**Pitfall:** execution 2012 (the AE and CP datasets by mission and programme) holds the budget
général and the CAS and CCF programmes in one file, with no part column: budget général CP
390,094,314,407 euros, CAS and CCF CP 167,635,003,931 euros. A parser that takes the whole file
as budget général counts the special accounts twice. The code rule gives the part.

## 3. Title group

| Case | Files | Title group |
| --- | --- | --- |
| a title code | most files, the bill files of 2019 (`Code Titre`) and of 2020 (`titre`), the bill records of 2024 and 2025 (`code_titre`) | `2` gives `T2`; `1` and `3` to `7` give `other` |
| title code `#N/A` (a spreadsheet error value) and a category code | execution 2017, files by mission of the budget général: 7 rows (programmes 501 to 541, category `10`) | the first digit of the category: these rows are title 1, so `other`; they sum to 990,920,236 euros, the `T1` total of the files by ministry |
| a category code and no title column | voted 2013, G1 datasets by category; the G2 bill files of 2015 and 2018 (`Catégorie`) | the first digit of the category; category `0` (mission Pouvoirs publics, programmes 501 to 542: 11 rows in voted 2013, 8 rows in each bill of the budget général) is title 1, so `other` |
| a long file of titles | execution 2011, AE dataset of the budget général (`t_categorie`, `valeur`) | `t_categorie` holds the titles `T1` to `T7`, not categories (title 2: 306 rows) |
| one column per title | G1 execution (`t1` to `t7`), G2 execution (`T1` to `T7`) | the column gives the title |
| title 2 and other-title columns | G4 voted 2021 to 2023, the G3 staff files, the voted and bill annex budget files of G1 and G2, the annex budget rows of the title 2 file of the 2019 bill (G3), the RAP synthesis workbooks | the column gives the group, not `Code Titre` |
| no title and no category | voted 2020 and execution 2019 and 2020: 12 annex budget rows each year (12 of the 19 annex budget rows of each execution year); bill 2020: the 14 rows of `PLF_2020_CreditsBa.csv`, which are all its rows; voted 2010 and 2011 annex budgets: every row of the attachment of the 2011 annex budget dataset (it has no title column, so these annex budgets have no title 2 split) | `unsplit` |
| `Titre N` rows | annex budget files of 2023 to 2025 (`Libelle`) | `Titre 2` gives `T2`; `Titre 3` to `Titre 7` give `other` (`core.tables.execution_ba`) |
| `Titre` column | G5 `Annexe1` and `Annexe2` | `Titre 2 - Dépenses de personnel` gives `T2`; `Autres titres - Autres dépenses` gives `other` |

Why the first digit of the category is the title: wherever a file gives both codes, the title
equals the first digit of the category. Also, the voted G1 files by title have 11 rows of
title 1, in the same programmes. Why the column wins over `Code Titre` in G4:
`Code Titre` and `Catégorie` are empty on 12 annex budget rows of each of 2021 and 2022
(programmes 612, 613, 614, 623 and 624), whose amounts are in the other-title columns, and
`code_titre` is `4.0` on all 2,322 records of voted 2023.

Years on which the rule was checked:

| File | Rows compared | Rows that differ |
| --- | --- | --- |
| execution 2017, each file by mission of the budget général (title against category) | 2,847 | 0 |
| execution 2017, special account files, each credit type (title against category) | 135 | 0 |
| voted 2018 (title against category) | 2,172 | 0 |
| execution 2018 (title against category) | 3,060 | 0 |
| voted 2019 (title against category) | 2,260 | 0 |
| execution 2019 and 2020 (title against category) | every row with a title | 0 |
| voted 2020 (title against category) | 2,228 | 0 |
| G4 2021 and 2022 (a title 2 row with an other-title amount, or another title with a title 2 amount) | every row | 0 |

Annex budgets keep the title groups that their files give, because amounts are loaded as
published:

| Year and stage | Source of the title groups |
| --- | --- |
| voted 2012 to 2014 | G1 annex budget datasets, title 2 and other-title fields |
| bill 2013 and 2014 | the G1 annex budget datasets of the bills, title 2 and other-title fields |
| bill 2015 | the file `PLF 2015 - Dotations des budgets annexes (BA) par mission et titre 2  autres titres.csv`: `AE Titre 2`, `AE Autres titres`, `CP Titre 2`, `CP Autres titres` |
| bill 2016 to 2018 | the files `PLF2016-BA-Msn-T2_HT2.csv`, `PLF2017-BA-Msn-T2_HT2.csv` and `PLF2018-BA-Msn-T2_HT2.csv`: `AE Titre 2`, `AE Autres titres`, `CP Titre 2`, `CP Autres titres`; the title 2 cells of 2016 and 2017 are almost all 0, and those of programmes 612, 614 and 623 of 2018 are empty |
| bill 2019 | the rows `Budgets annexes` of the file `PLF 2019 budget de l’État suivant titre 2 et hors titre 2 (T2  HT2).csv`: `T2 AE=CP  PLF 2019` (AE and CP), ` AE HORS T2 PLF 2019`, ` CP HORS T2 PLF2019` |
| voted 2016 and 2017 | `LFI2016-T2_HT2-BA-Programme.csv`, `LFI2017-T2_HT2-BA-Programme.csv`: `AE Titre 2`, `AE Autres titres`, `CP Titre 2`, `CP Autres titres` |
| executed 2017, voted 2018, executed 2018 | the staff files (title 2 and other titles) |
| executed 2019, voted 2020, executed 2020 | 12 rows each year with no title and no category give `unsplit` |
| bill 2020 | the 14 rows of `PLF_2020_CreditsBa.csv` have no title and no category, so they give `unsplit`; the vote of 2020 splits some annex budget programmes into title 2 and other titles, so the two stages compare on the total only for the annex budgets |
| bill 2024 and 2025 | `code_titre` of the bill records (`2` gives `T2`, other titles give `other`) |
| voted 2010 and 2011 | every row of the attachment of the 2011 annex budget dataset gives `unsplit`: the file has no title column, so the annex budgets of 2010 and 2011 have no title 2 split |
| voted 2021 to 2023 | the G4 title 2 and other-title columns |
| executed 2021 and 2022 | the title 2 and other-title columns of the RAP synthesis workbooks |
| 2023 to 2025 | the `Titre N` rows of the annex budget files |

**Warning:** in the files `LFI2016-T2_HT2-BA-Programme.csv` and `LFI2017-T2_HT2-BA-Programme.csv`
of the Direction du budget (data.economie.gouv.fr datasets
`loi-de-finances-initiale-pour-2016-lfi-2016` and `loi-de-finances-initiale-pour-2017-lfi-2017`),
voted title 2 of the annex budgets is 0, except 631,890 euros in CP for programme 624 in 2016.
Yet état C of the finance laws gives staff costs for programme 613 (1,142,277,693 euros in 2016,
1,183,200,877 in 2017) and programme 624 (75,188,918 and 73,900,000),
`LFI2017-ETP-BA-Programme.csv` lists staff for programme 613, and the execution 2017 staff file
gives 1,232,869,404 euros of title 2. The amounts are loaded as published, so voted title 2 of the annex budgets in 2016 and 2017 must
not be compared with executed title 2.

## 4. Stages

| Files | Columns | Stage |
| --- | --- | --- |
| G1 voted 2011 to 2014 | `aeplf`, `cpplf` | `bill` |
| G1 voted 2011 to 2014 | `aeamt`, `cpamt` | `amendments` |
| G1 voted 2011 to 2014 | `aelf`, `cplf` | `voted` |
| G1 voted 2011 | `aelf_2010`, `cplf_n1` | `voted` of 2010 |
| G1 voted 2012 to 2014 | `aelf_<year-1>`, `cplf_<year-1>` | none |
| G1 voted annex budgets 2012 to 2014 | title 2 and other-title fields | `voted` |
| G1 voted annex budgets 2010 and 2011 (attachment) | `AEPLF`, `CPPLF`; `AEAMT`, `CPAMT`; `AELF`, `CPLF`; `AELF 2010`, `CPLF 2010` | `bill`, `amendments` and `voted` of 2011; `voted` of 2010; the lines `Total <programme>`, `Total <annex budget>` and `Total` are a check of the rows above them |
| G1 execution 2010 to 2012 | `t1` to `t7`; `valeur` (AE 2011) | `executed`; `total_general` is a check of each row |
| G2 execution 2013 to 2016 | `T1` to `T7` | `executed`; `Total général` is a check of each row (`core.tables.execution_2013_2016`) |
| G2 voted 2016 and 2017 by action and title | `AEPLF`, `CPPLF` | `bill` |
| G2 voted 2016 and 2017 by action and title | `AEAMT`, `CPAMT` | `amendments` |
| G2 voted 2016 and 2017 by action and title | `AELF`, `CPLF` | `voted` (`core.tables.voted_2015_2017` reads the three stages; each row is checked: bill plus amendments equals the vote) |
| G2 voted 2016 (budget général and CCF) | `AELF 2015`, `CPLF 2015` | `voted` of 2015 (`core.tables.voted_2015_2017`, `parse_voted_year_before`; the CAS 2016 file gives no row of 2015, because programme 762 is missing from it) |
| G2 voted 2017 | `AELF 2016`, `CPLF 2016` | none |
| G2 bill 2015 and 2018 by action and category | `AEPLF`, `CPPLF` | `bill` (`core.tables.bill_2015_2018`; an empty cell gives no row) |
| G1 bill 2013 and 2014 annex budgets | `ae_titre_2`, `ae_autres_titres`, `cp_titre_2`, `cp_autres_titres` | `bill` (`core.tables.bill_annex`; `total_ae` and `total_cp` are a check of each record) |
| G2 bill 2015 to 2018 annex budgets | `AE Titre 2`, `AE Autres titres`, `CP Titre 2`, `CP Autres titres` | `bill` (`core.tables.bill_annex`; `Total AE` and `Total CP` are a check of each row; a missing column, a programme code that is not 3 digits or a non-numeric amount stops the build with the file name, and the row for the last two) |
| G3 bill 2019 annex budgets | `T2 AE=CP  PLF 2019`, ` AE HORS T2 PLF 2019`, ` CP HORS T2 PLF2019` (the rows `Budgets annexes` of the title 2 file; `AE (T2 + HORS T2)  PLF2019` and `CP (T2 + HORS T2)  PLF2019` are a check of each row) | `bill` (`core.tables.bill_annex`; a missing column, a programme code that is not 3 digits or a non-numeric amount stops the build with the file name and the line) |
| G2 bill 2015 nomenclature by destination | `Programme`, `Mission` of the rows `Budgets annexes` | no amount: the programme label and the mission label (`core.tables.bill_annex`) |
| G3 bill 2019 by action and category | `AE PLF 2019`, `CP PLF 2019` | `bill` (`core.tables.bill_2019`; an empty cell gives no row; a missing column, a programme code that is not 3 digits or a non-numeric amount stops the build with the file name, and the line for the last two) |
| G3 bill 2020 by action and category | `aePlfNp1`, `cpPlfNp1` | `bill` (`core.tables.bill_2020`; an empty cell gives no row; a missing column, a programme code that is not 3 digits or a non-numeric amount stops the build with the file name, and the line for the last two) |
| G2 bill 2015 and 2018 by action and category | `AELF 2014`, `CPLF 2014` (2015), `AELF 2017`, `CPLF 2017` (2018) | none: the vote of the year before |
| G2 voted annex budgets 2016 and 2017 | `AE Titre 2`, `AE Autres titres`, `CP Titre 2`, `CP Autres titres` | `voted` (`core.tables.voted_annex_2016_2017`; `Total AE` and `Total CP` are a check of each row) |
| G3 execution 2017 | `EXEC AE 2017` and `EXEC CP 2017`, each followed by a line break and `RAP 2017` (files by mission); `EXEC T2 (AE=CP)`, `EXEC AE Hors T2`, `EXEC CP Hors T2` (staff file) | `executed` |
| G1 voted 2011, 2012 and 2014 staff | `etpplf`, `etpamt`, `etplf` (2011 and 2012; `etplf_2010` and `etplf_2011` restate the previous year) and `etpt_plf`, `etpt_amt`, `etpt_lf` (2014; `etpt_lf_2013` restates the previous year), records of one programme, action and job category | `bill`, `amendments`, `voted` (`core.tables.voted_staff_records`; for `state_employment`; the vote equals the bill plus the amendments in every record, else the parser stops) |
| G1 voted 2013 staff | `etpplf`, `etpamt`, `etplf` (`etplf_2012` restates the previous year), records of one programme, action and job category, with two errors of the portal | `bill`, `amendments`, `voted` (`core.tables.voted_staff_records` and `core.tables.voted_staff_corrections`; general budget: `voted` is `etpplf` plus `etpamt`, because `etplf` is ten times the voted total; annex budgets: a value with a fractional part is multiplied by 1,000; the sums must equal the totals of the producer's files by ministry) |
| G2 voted 2016 and 2017 staff (files `LFI<year>-ETP-BG-Programme.csv` and `LFI<year>-ETP-BA-Programme.csv`) | `ETPPLF`, `ETPAMT`, `ETPLF`, one row for each programme, action and job category (`ETPLF 2015` in 2016 restates the previous year and gives voted 2015 of `state_employment`, because no staff file by programme of the finance law for 2015 is known; `ETPLF 2016` in 2017 is not loaded; the `Total` rows are not loaded) | `bill`, `amendments`, `voted` (`core.tables.voted_staff_2016_2017`; for `state_employment`; a row with the three cells empty gives no row of the year of the file, and a row where bill plus amendments is not the vote, or with one or two of them empty, stops the parser) |
| G3 execution 2017 to 2020 staff | `EXEC ETPT 2017 RAP 2017` (file of 2017), `exec_etpt_2018_rap_2018` (records of 2018), `ETPT EXEC` (workbooks `PLR2019-emplois.xls` and `PLR2020-emplois.xls`) | `executed` (`core.tables.executed_staff`; for `state_employment`) |
| RAP synthesis 2021 to 2025 staff | `Réalisation (5)` of the sheet `Emplois`, rows of kind `Programme` (`Réalisation (2)` restates the previous year) | `executed` (`core.tables.rap_synthese`; for `state_employment`) |
| G3 execution 2018 | `exec_ae_2018_rap_2018`, `exec_cp_2018_rap_2018`; `exec_t2_ae_cp_2018_rap_2018`, `exec_ae_hors_t2_2018_rap_2018`, `exec_cp_hors_t2_2018_rap_2018` (annex budgets) | `executed` |
| G3 voted 2018 | `AE LFI 2018`, `CP LFI 2018`; `T2 AE=CP LFI 2018`, `AE HORS T2 LFI 2018`, `CP HORS T2 LFI 2018` (staff file) | `voted` |
| G3 voted 2019 | `ae_lfi_2019`, `cp_lfi_2019`; `t2_ae_cp_lfi_2019`, `ae_hors_t2_lfi_2019`, `cp_hors_t2_lfi_2019` (annex budgets, from the staff records) | `voted` |
| G3 voted 2018 staff | `ETPT LFI 2018` (staff file, which also holds the credits) | `voted` (`core.tables.voted_staff_one_column`; for `state_employment`; the credit columns are not loaded, an empty cell gives no row) |
| G3 voted 2019 staff | `etpt_lfi_2019` (label `ETPT LFI 2019`; records of one programme, `annee_lfi`, `type_de_budget` and `code_programme` give the year, the part and the programme) | `voted` (`core.tables.voted_staff_one_column`; for `state_employment`; the credit fields are not loaded, an empty value gives no row) |
| G3 voted 2020 to 2022 staff | `ETPT LFI 2020`, `ETPT LFI 2021`, `ETPT LFI 2022` (files `LFI<year>-Emplois.csv`) | `voted` (`core.tables.voted_staff_one_column`; for `state_employment`; an empty cell gives no row) |
| G3 bill 2019 to 2022 staff | `ETPT PLF 2019` (file `PLF 2019 budget de l’État - décompte des emplois équivalent temps plein (ETP) par ministère.csv`, by programme), `etp` (`PLF_2020_Emplois.csv`, in ETPT), `ETPT PLF` (`PLF_2021_emplois.csv`), `etpt` (`PLF_2022_emplois.csv`) | `bill` (`core.tables.bill_staff`; for `state_employment`; an empty cell gives no row) |
| G3 voted 2020 | `AE LFI 2020`, `CP LFI 2020` | `voted` |
| G3 execution 2019 and 2020 | `AE EXEC`, `CP EXEC` (sheet `Credits`) | `executed` |
| G4 2021 and 2022 | `AE T2 PLF`, `CP T2 PLF`, `AE HT2 PLF`, `CP HT2 PLF` | `bill` (`core.tables.voted_2021_2022`) |
| G4 2021 and 2022 | `AE T2 AMD`, `CP T2 AMD`, `AE HT2 AMD`, `CP HT2 AMD` (case ignored) | `amendments` (`core.tables.voted_2021_2022`) |
| G4 2021 and 2022 | `AE T2 LFI`, `CP T2 LFI`, `AE HT2 LFI`, `CP HT2 LFI` | `voted` (`core.tables.voted_2021_2022`) |
| G4 2021 and 2022 | `AE ( T2 + HT2) LFI`, `CP ( T2 + HT2) LFI` | none: a check of each row (`core.tables.voted_2021_2022`, `check_rows`) |
| G4 2023 | `ae_t2_plf_2023`, `cp_t2_plf_2023`, `ae_hors_t2_plf_2023`, `cp_hors_t2_plf_2023` | `bill` (`core.tables.voted_2023`) |
| G4 2023 | `ae_t2_amendements_2023`, `cp_t2_amendements_2023`, `ae_hors_t2_amendements_2023`, `cp_hors_t2_amendements_2023` | `amendments` (`core.tables.voted_2023`) |
| G4 2023 | bill plus amendments of each record | `voted` (computed, see below; `core.tables.voted_2023`) |
| G4 2023 staff | `etpt_plf_2023`, `etpt_amendements_2023`, `etpt_lfi_2023` (records, labels `ETPT PLF 2023`, `ETPT Amendements  2023`, `ETPT LFI  2023`) | `bill`, `amendments`, `voted` (`core.tables.voted_staff_2023`; the vote equals the bill plus the amendments in every record with a value, a record with one or two values empty or with another sum stops the parser) |
| G4 bill 2024 and 2025 (records) | `ae_plf`, `cp_plf` | `bill` (`core.tables.bill_2024_2025`; an empty amount gives no row; a missing field, a programme that is not a whole number of three digits or an amount that is not a number stops the build with the file name, and the record for the last two) |
| G4 bill 2024 and 2025 (records) | `ae_prev_fdc_adp`, `cp_prev_fdc_adp` | none: forecasts of the fonds de concours and attributions de produits, not credits of the bill |
| RAP synthesis 2021 and 2022 | the title 2 and other-title columns of the executed block of the year (the AE and CP totals are a check) | `executed`; the voted and previous-year blocks are not read |
| G5 `Annexe1` and `Annexe2`, AE and CP | `LFI` | `voted` from 2024; in 2023 a check of voted 2023 (`core.tables.execution_g5`) |
| G5 `Annexe1` and `Annexe2`, AE and CP | `LFR` | `amending_laws` (`core.tables.execution_g5`) |
| G5 `Annexe1` and `Annexe2`, AE and CP | `Report_N-1` | `carried_over` (`core.tables.execution_g5`) |
| G5 `Annexe1` and `Annexe2`, AE and CP | `Mvts_reglementaires` | `regulatory_moves` (`core.tables.execution_g5`) |
| G5 `Annexe1` and `Annexe2`, AE and CP | `FDC_et_ADP` | `funds_attached` (`core.tables.execution_g5`) |
| G5 `Annexe1` and `Annexe2`, AE and CP | `Fongibilite_asymetrique` | `asymmetric_fungibility` (`core.tables.execution_g5`) |
| G5 `Annexe1` and `Annexe2`, AE and CP | `Total_AE_Ouvertes`, `Total_CP_Ouverts` | `opened` (`core.tables.execution_g5`) |
| G5 `Annexe1` and `Annexe2`, AE and CP | `AE_Consommees`, `Depenses_constatees` | `executed` (`core.tables.execution_g5`) |
| annex budget files 2023 to 2025 | `AE_Initiales`, `CP_Initiaux` (BACEA), `CP_Initiales` (BAPOIA) | `voted` from 2024; in 2023 a check of voted 2023 (`core.tables.execution_ba`) |
| annex budget files 2023 to 2025 | opening and cancellation linked to legislative measures (BACEA, two columns); `Modifications_..._liees_aux_mesures_legislatives` (BAPOIA) | `amending_laws`, the sum of the columns (`core.tables.execution_ba`) |
| annex budget files 2023 to 2025 | opening and cancellation linked to regulatory measures (BACEA, two columns); `Modifications_..._liees_aux_mesures_reglementaires` (BAPOIA) | `regulatory_moves`, the sum of the columns (`core.tables.execution_ba`) |
| annex budget files 2023 to 2025 | `Fongibilite_asymetrique` (BACEA), `Fongibilite_intertitres` (BAPOIA) | `asymmetric_fungibility` (`core.tables.execution_ba`) |
| annex budget files 2023 to 2025 | `Total_des_autorisations_d'engagement(_)`, `Total_des_credits_de_paiement(s)` | `opened` (`core.tables.execution_ba`) |
| annex budget files 2023 to 2025 | `Autorisations_consommees_nettes` (BACEA AE), `Autorisations_consommees` (BAPOIA AE, its only consumed column), `Depenses_nettes(_)` | `executed` (`core.tables.execution_ba`) |

The annex budget files give a row only for a `Programme` cell that starts with a three-digit
code and a `Libelle` that starts with `Titre` and a digit; the other lines (`(V) Solde
budgétaire`, `(II) Fonds de concours` and the like) are memo lines and give no row. The parser
fails on a column that the table does not name.

The G5 files: `Annexe1-Etat_AE-2023.csv` has 13 columns, with no `Report_N+1`; the other AE and
CP files have one, and the `Annexe2` files of 2024 and 2025 start with a `Categorie` column. The
annex budget files (`BACEA-Dev_AEN`, `BACEA-Dev_CPN`, `BAPOIA-Synt_AE`, `BAPOIA-Synt_CP`) have
no `Report_N-1` and no `FDC_et_ADP` column, so the annex budgets have no `carried_over` and no
`funds_attached` rows.

Columns with no stage, and why:

- `Modif_Ouvertures` and `Modif_Annulations` (G5 files, and annex budget files of 2024 and
  2025), and the `Modifications_..._a_demander_...` columns of the 2023 annex budget files: they
  are changes asked for after the year (*"Modifications d'autorisations d'engagement a demander
  dans le projet de loi relative aux resultats de la gestion et portant approbation des comptes
  de l'annee"*, header of `2023_BACEA-Dev_AEN-2023.csv`), not credits of the year.
- `Report_N+1`, `Autorisations_reportees_a_N+1` and `Credits_reportes_a_N+1`: credits carried to
  the next year.
- `Recyclage_d'AE` (BACEA AE only): it is part of the opened AE of BACEA, so in BACEA AE the
  stages from `voted` to `asymmetric_fungibility` do not add up to `opened`. The difference is
  6,620,539.80 euros in 2023, 4,989,977.50 in 2024 and 6,499,897.67 in 2025.
- `Autorisations_consommees_brutes`, `Depenses_constatees` of the annex budget files,
  `Retablissement_de_credits` and `Retablissements_de_credits`: the gross amounts and the
  credits restored. `executed` is the net amount, because the budget presentation file gives
  the net amount: in `2023_BACEA-Pres_Bud-2023.csv`, title 2 of programme 613 is
  1,258,756,193.01 euros, its net title 2 spending.
- Row totals (`total_general`, `Total général`, `Total AE`, `Total CP`, the `T2 + HT2` columns):
  checks of each row.

`opened` equals the sum of the six columns from `LFI` to `Fongibilite_asymetrique`, without the
columns that have no stage: the largest difference is 0.50 euro per row (the 2023 `Annexe1` AE
and CP files, whose amounts are rounded to one decimal), and 0 in all other annex files of 2023
to 2025. The check cannot be made on programme 200 of `Annexe1` and programme 833 of `Annexe2`
in 2023, because their `LFI` cell is in scientific notation. In the 12 annex budget files, `opened` equals the sum of the columns between the
initial credits and the total, with `Recyclage_d'AE` in BACEA AE (difference 0); so in
BACEA AE the stages do not add up to `opened`, and the rows of the other stages of a BACEA AE
title are short of `opened` by its `Recyclage_d'AE`.

(voted-2010-2015-and-2023)=
### Voted 2010, 2015 and 2023

`voted` of a year comes from the file of that year. The previous-year columns of a later file
are not loaded. In the voted files of 2012 to 2014 they are a check of the vote of the year
before: in the 2012 and 2014 files they equal it exactly; in the 2013 file AE equals it and CP
is 20,000,000 euros lower. There are three exceptions.

- **Voted 2010** comes from the 2010 columns (`aelf_2010` and `cplf_n1`) of the voted 2011
  datasets, because no voted 2010 dataset exists; for the annex budgets, from the columns
  `AELF 2010` and `CPLF 2010` of the attachment of the 2011 annex budget dataset. It has no
  `bill` and no `amendments`. In the
  budget général dataset these columns use the 2011 programmes: programmes 332, 333 and 334, new
  in 2011, give 0, and the credits of a programme that ended in 2010 are on the programmes of 2011
  that took them over. So a voted amount of 2010 can cover another scope than the executed amount
  with the same code. Example: programme 124 has 1,569,942,626 euros in CP, against 1,140,118,360 in
  état B of the finance law for 2010
  ([text adopted n° 383](https://www.assemblee-nationale.fr/13/pdf/ta/ta0383.pdf), p. 229 of the PDF
  file), because it holds the credits of programme 210 too.
  Totals of the budget général: AE 378,607,060,452 euros (title 2: 116,894,561,224; other
  titles: 261,712,499,228); CP 375,318,937,490 euros (title 2: 116,894,561,224; other titles:
  258,424,376,266). They are the totals of the law (AE 380,947,060,452; CP 379,420,937,490)
  without its mission « Plan de relance de l’économie » (AE 2,340,000,000; CP 4,102,000,000), which
  has no record in the 2011 dataset.
  26 programmes executed in 2010 have no voted 2010 row:
  - 319 to 331: a law of March 2010 opened their credits, after the finance law
    ([text adopted n° 422](https://www.assemblee-nationale.fr/13/pdf/ta/ta0422.pdf), état B,
    p. 34 to 36 of the PDF file);
  - 315, 316 and 317: they are the mission « Plan de relance de l’économie »;
  - 171, 210, 213, 311, 312 and 318: their voted credits are on programmes of 2011;
  - 108, 188, 189 and 306: their executed amount is 0.

  In the CAS dataset, programme 723 holds the voted amounts of 722 and 723 (870,000,000 euros in
  CP). Because of these scopes, [test 1](test_1_vote_and_execution.md#the-budget-general-of-2010)
  computes no gap for the budget général of 2010.
- **Voted 2015** comes from the 2015 columns of the 2016 files (budget général and CCF;
  `core.tables.voted_2015_2017`), because it has no other source. Its `bill` comes from the
  files of the bill for 2015 (`core.tables.bill_2015_2018` and `core.tables.bill_annex`), and it
  has no `amendments`. The CAS columns of the 2016 file lack programme 762, so voted 2015 of
  the CAS is not loaded. Voted 2015 of the annex budgets is not loaded: the columns `AELF 2015`
  and `CPLF 2015` of `PLF2016-BA-Msn-Dest.csv` hold the actions of 2016 only (programme 612 has
  117,048,215 euros in AE there, against 564,856,959 in état C), and the annex budget file of
  the finance law for 2016 has no 2015 column.
- **Voted 2023** is bill plus amendments of the 2023 dataset, record by record, for each title
  group and credit type. This amount is computed by the project. The reason is an error of the
  source: in the dataset `credits-ae-et-cp-votes-nomenclature-par-destination-et-nature-lfi-2023`
  of the Direction du budget (data.economie.gouv.fr), the six voted columns (`*_lfi_2023`) hold
  `4.0` on every record. The `LFI` columns of the 2023 annex files are a check, not a source of
  `voted`: they equal the computed amount for every programme, except programmes 200 and 833,
  whose `LFI` cell is in scientific notation (`1,27055E+11`, `1,24824E+11`) and so not
  comparable. The initial credits of the 2023 annex budget files equal the computed amount of
  the annex budgets exactly.

The staff table `state_employment` makes the same choice for 2015 only: `voted` of 2015 comes
from the column `ETPLF 2015` of the 2016 staff files (`core.tables.voted_staff_2016_2017`),
because it has no other source. It has no `bill` and no `amendments`, and the column uses the
programme codes of 2016. Every other year of the staff table is read from its own file, because
a previous-year column can differ from it (general budget: 2016 has 1,908,233 ETPT in its own
file and 1,908,105 in the column of the file of 2017). `voted` of 2010 is not loaded: the only
known column, `etplf_2010` of the dataset of 2011, leaves out staff that the law counts (1,995,676
ETPT against 2,007,291 in article 39 of the finance law for 2010).

## 5. `totals_only` and the budget part `unsplit`

Both are removed from `state_budget_lines`, and `unsplit` is removed from the budget parts of
`nomenclature`, `state_revenue_lines` and `state_employment`. The reason: no year needs them,
because 2021 and 2022 are read from budget files that give a part on each row (the RAP
synthesis workbooks), and a value that no table needs is not kept. The schema now refuses them.

The title group `unsplit` stays, because voted 2020, bill 2020, execution 2019 and 2020, and the voted annex
budgets of 2010 and 2011 need it (rule 3).

No source of `state_revenue_lines` or `state_employment` gives an amount with no budget part:
the revenue files are read as `BG`, and each staff file gives `BG` or `BA` in a column, a
preamble, the dataset title or, for the voted staff of 2011, the dataset description.

## 6. Mission families

`mission_family` is an editorial grouping that the public pages show, so it is reviewed before
it is published:

1. Two files in `core/tables/` give the family, because `data/` is not committed:
   `mission_families.csv` (`mission_label`, `mission_family`) has one row for each mission
   label of 2010 to 2025, compared as in rule 1; `programme_families.csv` (`year`,
   `programme_code`, `mission_family`, `source`) has one row for each year and programme with
   a null mission label, with the document that names its mission (for 2010, the settlement
   law of the year or of the last year that lists the programme).
2. A family groups the missions that follow one another (the same programmes or the same
   mission code in two years in a row), so that a renamed, split or merged mission keeps its
   family. A mission that no document links to an earlier one has its own family.
3. The build fails on a mission label with no row, on a year and programme with a null mission
   label and no row, and on a row that matches nothing, because a stale row hides an error.
4. A second reviewer, who did not write the files, checks them against every mission label.
5. The owner of the project approves the files in the pull request of [#27](https://github.com/tryph0n/public-money-fr/issues/27).

The finance laws of 2012 to 2017 give the programme label of a year and programme that no file of
the year labels (rule 1); for 2015, no file of 2016 labels it either. The voted files of 2010 to
2017 give no programme label, except the voted annex budget file of 2011 (for 2010 and 2011), so
only pairs of 2012 to 2017 need a law. The label is the one of the finance law of that year (état B
for the budget général, état C for the annex budgets, état D for the special accounts), because a
label of another year can differ.

Each law is a manual source, `finance-law-<year>`: its manifest entry pins the text adopted with its
hash. The labels are typed by hand in `core/sources/typed/finance-law-<year>/programme_labels.csv`,
with the état and the page of each one, and `python -m core extract nomenclature` writes the
committed rows that the build reads (page
[Type the rows of a pinned document](typed_rows.md)). A typed file has no year: the year is the one
of its law, so a label cannot name the law of another year.

The labels are the content of each finance law as published in the Journal officiel, which the DILA
distributes under the Licence Ouverte 2.0, so `nomenclature` stays under that licence. The legal
notice of assemblee-nationale.fr, which forbids commercial reuse, governs only the copy of the files
of that site: the project pins the hash of these files and puts none of them online. Each entry gives
the Légifrance link of its law (the ELI link, which holds the date and the NOR).

The états print the mission, then the label and the amounts of each programme, but no code, so each
label is linked to its code by the voted AE and CP of the line, or else by the action label of the
voted file, or else as the one line of the mission that no other code matches (programme 613, whose
voted amounts are above état C); the evidence of each label is in the pull request of
[#256](https://github.com/tryph0n/public-money-fr/issues/256). The build fails on a typed label with
no budget row and on one for a year and programme that a file of the year labels (or, for 2010 and
2015, a file of the next year), because a stale label hides an error; a label stays valid where only
a later year labels the pair. A second reviewer and the owner check the typed labels as in points 4
and 5.

## 7. One programme from 2010 to 2024

Programme 176, Police nationale (mission `Sécurité` in the 2011 file), in the budget général:

| Year | Files and generation | Budget part | Title groups | Stages |
| --- | --- | --- | --- | --- |
| 2010 | executed: `execution-2010-du-budget-general-en-ae` and `-en-cp` (G1, `t1` to `t7`); voted: `loi-de-finances-intiale-2011-budget-general` (G1, `aelf_2010`, `cplf_n1`, by `titre`) | `BG`, from the code rule (no part column) | `T2` from title 2; `other` from titles 3, 5 and 6 | `voted`, `executed` |
| 2016 | `LFI2016-BG-Action_Titre.csv` (G2 voted, `Titre`); `PLR2016-Exec-Msn_AE-BG.csv`, `PLR2016-Exec-Msn_CP-BG.csv` (G2 execution, `T1` to `T7`) | `BG`, from the preamble `Type Budget;Budget général` | `T2`, `other` | `bill`, `amendments`, `voted`, `executed` |
| 2019 | records of `loi-de-finances-initiale-pour-2019-lfi-2019-1` (G3 voted, `code_titre`); `PLR2019-Credits_Destination_Nature.xls`, sheet `Credits` (G3 execution, `titre`); `PLF 2019 budget général par mission sur l’axe nature.csv` (bill, `Code Titre`) | `BG`, from `type_de_budget_hors_budgets_annexes` (voted), `typeBudget` (executed) and `Type de Budget` (bill) | `T2`, `other` | `bill`, `voted`, `executed` |
| 2024 | `Annexe1-Etat_AE-2024.csv`, `Annexe1-Etat_CP-2024.csv` (G5); records of `plf-2024-depenses-2024-selon-nomenclatures-destination-et-nature` (G4 bill, `code_titre`) | `BG`, from the code rule (`Annexe1` holds the budget général only) and `type_mission` (bill) | `T2` from `Titre 2 - Dépenses de personnel`, `other` from `Autres titres - Autres dépenses`; in the bill, from `code_titre` | `bill` and the eight stages from `voted` to `executed` |

In 2010, for example, CP: voted title 2 7,717,769,783 euros and other titles 1,032,730,341
euros; executed title 2 7,820,376,749 euros and other titles 1,037,691,373 euros (read on the
portal on 27 November 2026). The 2010 execution datasets give a ministry, not a mission, so the
mission label of 2010 comes from the 2011 file. The 2024 `Annexe1` files give the mission label only, so
`mission_code` is null in their label frame; the bill records give the mission code (section 1); their programme label is the `Programme` cell
without the code at its end (`... - 176`).

## Net or gross executed amounts

The check of the 2023 to 2025 totals against the laws
([#137](https://github.com/tryph0n/public-money-fr/issues/137)) shows which amount `executed`
holds: the one of the laws, and the laws give the net amounts. In the BACEA files and in BAPOIA CP, `executed` takes the net column, and gross plus restored
credits equals it in CP for 2023, 2024 and 2025. BAPOIA AE has one consumed column,
`Autorisations_consommees`, and no column of restored credits. The 12 BA totals equal the laws to
the cent. The `Annexe1` and `Annexe2` files have one executed column, and the 14 comparable
executed totals of the budget général and the special accounts equal the laws (within the
tolerance), so each column is
the one that the laws give. No text of the files or the laws says that it is net.
