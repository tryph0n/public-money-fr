# Fixtures of the voted 2018 parser

Each file is a byte-for-byte extract of an attachment of the dataset
`loi-de-finances-initiale-pour-2018-lfi-2018` on `data.economie.gouv.fr` (Windows-1252, CRLF),
fetched with `uv run python -m core fetch voted-2018` on 30 November 2026 (SHA-256 of the whole
files in `sources.lock.json`): the header, then the lines named below, counting from the header
as line 1.

| Fixture | Lines | Why |
| --- | --- | --- |
| `LFI_2018_ACT_CAT_TIT_BG_CAS_CCF.csv` | 2-5 | programme 105, titles 2 and 3 |
| | 759 | programme 343, empty CP cell |
| | 2073-2074 | CAS programme 731, one amount and a `0` |
| | 2173 | CCF programme 869, empty CP cell |
| `LFI_2018_T2_HT2-ETPT-BG_CAS_CCF_BA_PROG_MIN.csv` | 2 | programme 105 (budget général, check) |
| | 125 | programme 177, empty title 2 cell |
| | 126-130 | the 5 annex budgets; 612, 614 and 623 have no title 2 |
| | 131 | CAS programme 721 |
