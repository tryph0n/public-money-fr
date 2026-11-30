# Fixtures of the voted 2021 and 2022 parser

Each file is a cut of the credits attachment of a dataset on `data.economie.gouv.fr`, fetched with
`uv run python -m core fetch voted-2021 voted-2022` on 30 November 2026 (SHA-256 of the whole
files in `sources.lock.json`): the header, then whole lines of the file, unchanged
(Windows-1252, CRLF).

| Fixture | Source file | Lines | Why |
| --- | --- | --- | --- |
| `credits-2021.csv` | `LFI2021_crédits-AE_CP.csv` of `projet-de-loi-de-finances-initiale-pour-2021-lfi-2021` | programme 101, three lines | other titles only, T2 cells of 0 |
| | | programme 102, one line | negative amendment in `HT2` |
| | | programme 124, two lines | title 2 rows |
| | | programme 217, one line | negative amendment in `T2` |
| | | CAS programme 723, two lines; CCF programme 823, one line | other budget parts |
| | | BA programme 612, two lines | empty `Code Titre` and `Catégorie`, one negative amendment |
| | | the last 6 lines | empty lines (separators only) at the end of the file |
| `credits-2022.csv` | `LFI2022_detaillee.csv` of `projet-de-loi-de-finances-initiale-pour-2022-lfi-2022` | programme 101, two lines | other titles only |
| | | programme 124, two lines of category 31 | the second line holds the two cells where the vote is one euro above bill plus amendments |
| | | programme 124 category 21 and programme 156 category 21, one line each | title 2 rows |
| | | CAS programme 723, CCF programme 823, BA programme 612, one line each | other budget parts |
