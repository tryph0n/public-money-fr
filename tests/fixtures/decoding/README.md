# Fixtures of the decoding and number-parsing helpers

Each file, except the two named below, is a byte-for-byte extract of a real file, at most 30
lines, kept with its own encoding and line ends (`.gitattributes` turns off any line-end conversion here). "Lines" are
line numbers of the source file, counting LF bytes, the header being line 1, and a range such
as `1-8` is kept in order. The datasets are on `data.economie.gouv.fr` (attachment with the
file name as title) unless the source column says otherwise; they were read on 26 November
2026.

| Fixture | Source | Lines |
| --- | --- | --- |
| `LFI2016-BG-Action_Titre.csv` | `loi-de-finances-initiale-pour-2016-lfi-2016` | 1-8 |
| `LFI2017-BG-Action_Titre.csv` | `loi-de-finances-initiale-pour-2017-lfi-2017` | 1-8 |
| `LFI_2018_ACT_CAT_TIT_BG_CAS_CCF.csv` | `loi-de-finances-initiale-pour-2018-lfi-2018` | 1-6 |
| `LFI2020-crédits.csv` | `projet-de-loi-de-finances-initiale-pour-2020-lfi-2020` | 1-8, 2046 |
| `LFI2020-Emplois.csv` | same dataset | 1-8 |
| `LFI2020-Nomenclature.csv` | same dataset | 1-4, 2464-2468 (row 2465-2466 holds a line break in a quoted label) |
| `LFI2021_crédits-AE_CP.csv` | `projet-de-loi-de-finances-initiale-pour-2021-lfi-2021` | 1-6 |
| `LFI2022_detaillee.csv` | `projet-de-loi-de-finances-initiale-pour-2022-lfi-2022` | 1-6 |
| `PLR2015-Exec-Msn_CP-BG.csv` | data.gouv.fr dataset `57559e6c88ee382aa2640390`, resource `PLR2015-Exec-Msn_CP-BG.csv` | 1-8, 11 |
| `PLR2017-Exec-Msn_CP-BG.csv` | data.gouv.fr dataset `5b116de2c751df6f660cccab`, resource `PLR2017-Exec-Msn_CP-BG.csv` | 1-5 (the header spans lines 1-2), 1949-1950 (`#N/A`) |
| `Annexe1-Etat_CP-2023.csv` | `projet-de-loi-relatif-aux-resultats-de-la-gestion-et-portant-approbation-des-comptes-de-lannee-plrg-2023` | 1-8 |
| `Annexe1-Etat_AE_CP-2023.csv` | same dataset | 1-30 (line 28 holds four cells in scientific notation) |
| `Annexe1-Etat_Titre_Cat-2023.csv` | same dataset | 1-3, 697 (one cell in scientific notation) |
| `Annexe1-Etat_Recettes-2023.csv` | same dataset | 1, 130-131, 294-296, 321-322, 437-439 (lines 295 and 438 hold a bare CR in a label; 131 and 322 hold cells in scientific notation) |
| `Annexe1-Etat_CP-2024.csv` | `plrg-2024` | 1-8 |
| `Annexe1-Etat_AE_CP-2024.csv` | same dataset | 1-3 |
| `Annexe1-Etat_Recettes.csv` | same dataset | 1-6 |
| `Annexe1-Etat_CP-2025.csv` | `projet-de-loi-relatif-aux-resultats-de-la-gestion-et-portant-approbation-des-comptes-de-lannee-plrg-2025` | 1-8 |
| `Annexe1-Etat_Recettes 2025.csv` | same dataset | 1, 173-176 (line 175 holds the amount `-`) |
| `Séries longues SMB_DGFiP_2013-2023.csv` | `situations-mensuelles-budgetaires-series-longues` | 1-6, re-encoded as UTF-16 with a byte-order mark as the source is |

`scp_database_France.csv` is not a byte extract. The European Commission file
`scp_database.xlsx` (SHA-256 `0dcaad5fb9bfed63def53ccd8a0c1208e0253e21095c987c246d2a1683b91f54`,
<https://economy-finance.ec.europa.eu/document/download/0c4dc557-d980-449b-b3f0-76737a269615_en?filename=scp_database.xlsx>)
is a workbook, so this file writes sheet `SCPs database`, row 1 and rows 820-823 (the first
four `FR` rows) as `;`-delimited UTF-8 text. Cells that hold the text `NA` in the sheet hold
`NA` here; empty cells are empty.

There is no fixture for `PLR2020-Credits_Destination_Nature.xls`: it is a binary workbook and
cannot be cut to a few lines. The helpers read text files only.

`SYNTHETIC-Ressource-budgetaire-CP.csv` is not an extract. It stands in for a Cour des comptes
file of the 2015 budget results, which is under the ODbL and is not kept in this repository.
The file is made up: the header line holds the column names of that file (names are not a
substantial part of the database), and the two data rows hold invented labels, codes and
amounts. It keeps what the encoding test checks: Windows-1252 bytes that are not valid UTF-8
(accented column names such as `Crédits CP ouverts par LFI`), CRLF line ends, the `;`
delimiter, the header on line 1, and an amount with spaces as thousands separators
(`123 456 789`). It was written by a script that encodes the text as Windows-1252 and joins
the lines with CRLF.

## Licences of the sources

Each fixture is an extract of third-party data. The only licence file of the repository is the
Apache-2.0 licence of the code, so this section gives the licence of each source. Each licence
was read on 30 November 2026 on the page named in the table.

| Source | Licence read | Page where it was read | What it asks |
| --- | --- | --- | --- |
| The `data.economie.gouv.fr` datasets of the table above (LFI 2016, 2017, 2018, 2020, 2021, 2022; PLRG 2023, 2024, 2025; `situations-mensuelles-budgetaires-series-longues`) | Licence Ouverte v2.0 (Etalab) | field `license` of `https://data.economie.gouv.fr/api/explore/v2.1/catalog/datasets/<dataset>`, shown on `https://data.economie.gouv.fr/explore/dataset/<dataset>/information/` | Name the producer and the date of the last update; do not give a false idea of the information |
| data.gouv.fr dataset `5b116de2c751df6f660cccab` (`PLR2017-Exec-Msn_CP-BG.csv`) | Licence Ouverte 1.0 (`fr-lo`) | field `license` of `https://www.data.gouv.fr/api/1/datasets/5b116de2c751df6f660cccab/` | Name the producer and the date of the last update |
| data.gouv.fr dataset `57559e6c88ee382aa2640390` (`PLR2015-Exec-Msn_CP-BG.csv`) | None declared (`notspecified`) | `https://www.data.gouv.fr/datasets/57559e6c88ee382aa2640390/` | Reused under articles L321-1 and L322-1 of the code des relations entre le public et l'administration: name the source and the date of its last update, 6 June 2016 (manifest entry `core/sources/plr-2015-execution.yaml`); do not alter the information or distort its meaning |
| European Commission file `scp_database.xlsx` (`scp_database_France.csv`) | Creative Commons Attribution 4.0 (CC BY 4.0) for content owned by the EU, from the copyright notice that the page of the file links (`https://commission.europa.eu/legal-notice_en`) | page of the file, `https://economy-finance.ec.europa.eu/document/0c4dc557-d980-449b-b3f0-76737a269615_en` (published 5 January 2015) | Give credit to the European Commission and say what was changed. The notice names no file one by one, and the page of the file states no licence of its own |

The extracts keep the producer's name and the file names above, and the dates of the last
update of each dataset are in the manifest entries of `core/sources/`.
