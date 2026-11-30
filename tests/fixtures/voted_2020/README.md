# Fixtures of the voted 2020 parser

Each file is a cut of an attachment of the dataset
`projet-de-loi-de-finances-initiale-pour-2020-lfi-2020` on `data.economie.gouv.fr`, fetched with
`uv run python -m core fetch voted-2020` on 30 November 2026 (SHA-256 of the whole files in
`sources.lock.json`): the header, then whole lines of the file, unchanged.

| Fixture | Lines | Why |
| --- | --- | --- |
| `credits.csv` | programme 102, three lines | empty `action`, filled `sous_action`, titles 3 and 6 |
| | programme 105, one line | negative amount |
| | programmes 612 and 613, four lines | annex budgets: 612 has no title and no category, 613 has title 2 |
| | CAS programme 723, two lines | one budget part with two titles |
| | CCF programmes 821 and 823 | loan accounts |
| `nomenclature.csv` (Windows-1252) | the `Mission` and `PGM` lines of these programmes, and the category 10 line | labels by part and code; the category 10 label ends with a line break inside quotes |
