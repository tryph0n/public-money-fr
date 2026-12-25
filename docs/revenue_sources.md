# Revenue sources

The table `state_revenue_lines` holds the revenue of the State by line, year and stage. This
page says, for each year from 2010 to 2025 and each stage, which file gives the rows or why the
table has none. The reasons are not in the data, so the page is written by hand. The rules of the
load are in the [State budget model](state_budget_model.md) and in the
[methods](methods.md); the sources are in the [data catalogue](catalogue.md); the row counts are on
the page [Coverage and quality](_generated/coverage.md).

The stages are `voted` (the finance law), `amending_laws` (the amending finance laws),
`collected` (the amount collected, with the concept of the voted line: net of the refunds and
tax reliefs of the State) and `collected_gross` (a collected amount with another concept).
`collected` is loaded only where the notice of the file says that the column is net; this is a
project choice, because the gap between voted and collected must compare amounts of the same
concept. A bill is never loaded as `voted`, because a bill is not the voted law.

For the stage `voted`, the table `legislative_texts` gives the amounts of the initial finance law
(`LFI`) of each year from 2013 to 2025 for nine lines of the category `Recettes`, among them `Total
recettes fiscales` and its five tax lines from `Impôt sur le revenu` to `Autres recettes fiscales`.
They come from the source `situations-mensuelles-budgetaires-series-longues`, so they are the
voted revenue of 2013 to 2022 and of 2025, which `state_revenue_lines` does not hold. They are
totals of the year by line label of the files of legislative texts, not rows of the état A:
`legislative_texts` has no `line_code` and no `budget_part`. Since 2023 the net totals of the
general budget are net of the State tax refunds only, where before 2023 they were also net of the
local tax refunds, so a comparison of 2022 with 2023 crosses a break; the page of the source in
the [data catalogue](_generated/catalogue/situations-mensuelles-budgetaires-series-longues.md)
gives it.

"None" means that no file is registered or that the registered file holds no such column. The
searches of the datasets of data.economie.gouv.fr and data.gouv.fr for 2010 to 2022 are
described in [issue 123](https://github.com/tryph0n/public-money-fr/issues/123#issuecomment-7273720741);
they do not prove that no source exists.

| Year | Stage | File (manifest id) | Rows, or the reason why there are none |
| --- | --- | --- | --- |
| 2010 | `voted` | none | No file registered; the searches of [issue #123](https://github.com/tryph0n/public-money-fr/issues/123) (Revenue datasets) found no revenue file of this year. |
| 2010 | `amending_laws` | none | No file registered; no source of the amending laws of this year was found. |
| 2010 | `collected` | none | No file registered; the searches of [issue #123](https://github.com/tryph0n/public-money-fr/issues/123) (Revenue datasets) found no revenue file of this year. |
| 2010 | `collected_gross` | none | No file registered; the searches of [issue #123](https://github.com/tryph0n/public-money-fr/issues/123) (Revenue datasets) found no revenue file of this year. |
| 2011 | `voted` | not registered | The only file found, `lfi-2011-etat-a`, is the summary of the état A: 6 total rows, no tax line, so it gives no revenue line. |
| 2011 | `amending_laws` | none | No file registered; no source of the amending laws of this year was found. |
| 2011 | `collected` | none | No file registered; the searches of [issue #123](https://github.com/tryph0n/public-money-fr/issues/123) (Revenue datasets) found no revenue file of this year. |
| 2011 | `collected_gross` | none | No file registered; the searches of [issue #123](https://github.com/tryph0n/public-money-fr/issues/123) (Revenue datasets) found no revenue file of this year. |
| 2012 | `voted` | none | No file registered. The datasets `plf-2012-recettes-fiscales-nettes`, `plf-2013-recettes-fiscales-nettes` and `plf-2014-recettes-fiscales-nettes` are bills, not voted laws, and hold no records. |
| 2012 | `amending_laws` | none | No file registered; no source of the amending laws of this year was found. |
| 2012 | `collected` | none | No file registered; the searches of [issue #123](https://github.com/tryph0n/public-money-fr/issues/123) (Revenue datasets) found no revenue file of this year. |
| 2012 | `collected_gross` | none | No file registered; the searches of [issue #123](https://github.com/tryph0n/public-money-fr/issues/123) (Revenue datasets) found no revenue file of this year. |
| 2013 | `voted` | none | No file registered. The datasets `plf-2012-recettes-fiscales-nettes`, `plf-2013-recettes-fiscales-nettes` and `plf-2014-recettes-fiscales-nettes` are bills, not voted laws, and hold no records. |
| 2013 | `amending_laws` | none | No file registered; no source of the amending laws of this year was found. |
| 2013 | `collected` | none | No file registered; the searches of [issue #123](https://github.com/tryph0n/public-money-fr/issues/123) (Revenue datasets) found no revenue file of this year. |
| 2013 | `collected_gross` | none | No file registered; the searches of [issue #123](https://github.com/tryph0n/public-money-fr/issues/123) (Revenue datasets) found no revenue file of this year. |
| 2014 | `voted` | none | No file registered. The datasets `plf-2012-recettes-fiscales-nettes`, `plf-2013-recettes-fiscales-nettes` and `plf-2014-recettes-fiscales-nettes` are bills, not voted laws, and hold no records. |
| 2014 | `amending_laws` | none | No file registered; no source of the amending laws of this year was found. |
| 2014 | `collected` | none | No file registered; the searches of [issue #123](https://github.com/tryph0n/public-money-fr/issues/123) (Revenue datasets) found no revenue file of this year. |
| 2014 | `collected_gross` | none | No file registered; the searches of [issue #123](https://github.com/tryph0n/public-money-fr/issues/123) (Revenue datasets) found no revenue file of this year. |
| 2015 | `voted` | none | No file registered. The revenue files of the catalogue for these years are PLF files, so bills, and the table loads no bill. |
| 2015 | `amending_laws` | none | No file registered; no source of the amending laws of this year was found. |
| 2015 | `collected` | none | No file registered; the searches of [issue #123](https://github.com/tryph0n/public-money-fr/issues/123) (Revenue datasets) found no revenue file of this year. |
| 2015 | `collected_gross` | none | No file registered; the searches of [issue #123](https://github.com/tryph0n/public-money-fr/issues/123) (Revenue datasets) found no revenue file of this year. |
| 2016 | `voted` | none | No file registered. The revenue files of the catalogue for these years are PLF files, so bills, and the table loads no bill. |
| 2016 | `amending_laws` | none | No file registered; no source of the amending laws of this year was found. |
| 2016 | `collected` | none | No file registered; the searches of [issue #123](https://github.com/tryph0n/public-money-fr/issues/123) (Revenue datasets) found no revenue file of this year. |
| 2016 | `collected_gross` | none | No file registered; the searches of [issue #123](https://github.com/tryph0n/public-money-fr/issues/123) (Revenue datasets) found no revenue file of this year. |
| 2017 | `voted` | none | No file registered. The revenue files of the catalogue for these years are PLF files, so bills, and the table loads no bill. |
| 2017 | `amending_laws` | none | No file registered; no source of the amending laws of this year was found. |
| 2017 | `collected` | none | No file registered; the searches of [issue #123](https://github.com/tryph0n/public-money-fr/issues/123) (Revenue datasets) found no revenue file of this year. |
| 2017 | `collected_gross` | none | No file registered; the searches of [issue #123](https://github.com/tryph0n/public-money-fr/issues/123) (Revenue datasets) found no revenue file of this year. |
| 2018 | `voted` | none | No file registered. The revenue files of the catalogue for these years are PLF files, so bills, and the table loads no bill. |
| 2018 | `amending_laws` | none | No file registered; no source of the amending laws of this year was found. |
| 2018 | `collected` | none | No file registered; the searches of [issue #123](https://github.com/tryph0n/public-money-fr/issues/123) (Revenue datasets) found no revenue file of this year. |
| 2018 | `collected_gross` | none | No file registered; the searches of [issue #123](https://github.com/tryph0n/public-money-fr/issues/123) (Revenue datasets) found no revenue file of this year. |
| 2019 | `voted` | none | No file registered. The revenue files of the catalogue for these years are PLF files, so bills, and the table loads no bill. |
| 2019 | `amending_laws` | none | No file registered; no source of the amending laws of this year was found. |
| 2019 | `collected` | none | No file registered; the searches of [issue #123](https://github.com/tryph0n/public-money-fr/issues/123) (Revenue datasets) found no revenue file of this year. |
| 2019 | `collected_gross` | none | No file registered; the searches of [issue #123](https://github.com/tryph0n/public-money-fr/issues/123) (Revenue datasets) found no revenue file of this year. |
| 2020 | `voted` | none | No file registered. The revenue files of the catalogue for these years are PLF files, so bills, and the table loads no bill. |
| 2020 | `amending_laws` | none | No file registered; no source of the amending laws of this year was found. |
| 2020 | `collected` | none | No file registered; the searches of [issue #123](https://github.com/tryph0n/public-money-fr/issues/123) (Revenue datasets) found no revenue file of this year. |
| 2020 | `collected_gross` | none | No file registered; the searches of [issue #123](https://github.com/tryph0n/public-money-fr/issues/123) (Revenue datasets) found no revenue file of this year. |
| 2021 | `voted` | none | No file registered. The revenue files of the catalogue for these years are PLF files, so bills, and the table loads no bill. |
| 2021 | `amending_laws` | none | No file registered; no source of the amending laws of this year was found. |
| 2021 | `collected` | none | No file registered; the searches of [issue #123](https://github.com/tryph0n/public-money-fr/issues/123) (Revenue datasets) found no revenue file of this year. |
| 2021 | `collected_gross` | none | No file registered; the searches of [issue #123](https://github.com/tryph0n/public-money-fr/issues/123) (Revenue datasets) found no revenue file of this year. |
| 2022 | `voted` | none | No file registered. The revenue files of the catalogue for these years are PLF files, so bills, and the table loads no bill. |
| 2022 | `amending_laws` | none | No file registered; no source of the amending laws of this year was found. |
| 2022 | `collected` | none | No file registered; the searches of [issue #123](https://github.com/tryph0n/public-money-fr/issues/123) (Revenue datasets) found no revenue file of this year. |
| 2022 | `collected_gross` | none | No file registered; the searches of [issue #123](https://github.com/tryph0n/public-money-fr/issues/123) (Revenue datasets) found no revenue file of this year. |
| 2023 | `voted` | `execution-2023` | Column `LFI` of `Annexe1-Etat_Recettes-2023.csv`. |
| 2023 | `amending_laws` | `execution-2023` | Column `LFR` of `Annexe1-Etat_Recettes-2023.csv`. |
| 2023 | `collected` | none | No row: the file has one collected column, `Total_recouvrement`, and its notice does not say that it is net of the refunds and tax reliefs of the State. |
| 2023 | `collected_gross` | `execution-2023` | Column `Total_recouvrement` of `Annexe1-Etat_Recettes-2023.csv`. |
| 2024 | `voted` | `plrg-2024-execution` | Column `LFI` of `Annexe1-Etat_Recettes.csv`. |
| 2024 | `amending_laws` | `plrg-2024-execution` | Column `LFR/LFG` of `Annexe1-Etat_Recettes.csv`. |
| 2024 | `collected` | `plrg-2024-execution` | Column `Total des recettes**` (net: the notice says gross revenue minus the refunds and tax reliefs of the State) of `Annexe1-Etat_Recettes.csv`. |
| 2024 | `collected_gross` | `plrg-2024-execution` | Column `Total des recouvrements` of `Annexe1-Etat_Recettes.csv`. |
| 2025 | `voted` | none | No row: `Annexe1-Etat_Recettes 2025.csv` has no `LFI` column. The `LFI` totals of 2025 are in `legislative_texts` (see above). |
| 2025 | `amending_laws` | none | No row: `Annexe1-Etat_Recettes 2025.csv` has no `LFR` column. |
| 2025 | `collected` | none | No row: the file has one collected column, `Total_des_recouvrements`, and its notice does not say that it is net. |
| 2025 | `collected_gross` | `execution-2025` | Column `Total_des_recouvrements` of `Annexe1-Etat_Recettes 2025.csv`; the DGFiP gives no amount in the cell at line 175 (it shows `-`), so it gives no row. |

## Revenue that the table does not load

The table holds the revenue of the general budget (`budget_part` `BG`) only. The revenue of the
annex budgets and of the special accounts is not loaded, because the project has not studied its
shapes: the annex budget files have no budget-part column, and the file of the special accounts
gives the kind of account in its column `Categorie`. The files are:

- the annex budget files `BACEA-Recettes-2024.csv` and `BAPOIA-Recettes-2024.csv`, and
  `Annexe2-Etat_Recouvt-2024.csv` (special accounts), attachments of the dataset `plrg-2024`
  that `plrg-2024-execution` does not pin;
- the voted datasets `ba-recette-lfi-2023` and `cas-ccf-recettes-lf-2023`.

The datasets of bills (`plf-2012-recettes-fiscales-nettes`, `plf-2013-recettes-fiscales-nettes`,
`plf-2014-recettes-fiscales-nettes`, `plf-2024-recettes-*` and `plf25-recettes-*`) are not
loaded, because a bill is not the voted law.

## Check of the tax totals

For each year and stage that the table loads, the total of the tax revenue (`Recettes
fiscales`) is compared with the figure of the law: the rows of level 4 for 2024, every row of the
category for 2023 and 2025. The tolerance is 0.50 euro for each non-empty amount cell summed. A
total that holds a cell in scientific notation is not comparable. The figures, with their law,
article and URL, are in `tests/fixtures/revenue_totals/law_figures.csv`, and
`tests/test_revenue_totals.py` runs the check on the files after each change of a parser, but
only where the raw files are fetched and pinned (it skips on a file that changed upstream); the
CI does not fetch them and skips it. Where
a settlement bill was not adopted, the figure is the one of its article 1, and the files are
the annexes of that bill.

Two totals differ from the law, and the cause is the same line in both files. The voted tax
revenue of 2023 and of 2024 is above the finance law by the amount of its line 18, *Autres
remboursements et dégrèvements d'impôts d'État* (7,599,510,036 euros in 2023, 7,791,909,018
euros in 2024): the DGFiP file `Annexe1-Etat_Recettes-2023.csv` has no row for that line, and
the DGFiP file `Annexe1-Etat_Recettes.csv` shows 0 for it in `LFI`. In that 2024 file the row
of the line (file line 302) is labelled as a second `(total)` of section 17, so its
`line_code` is 17: a sum of section 17 at level 3 by `line_code` must leave it out. The total
of 2023 collected gross is not comparable, because the DGFiP rounded the cell `1,728E+11` of
`Annexe1-Etat_Recettes-2023.csv` to four significant digits, which leaves a margin of 50,000,000
euros on its value.
