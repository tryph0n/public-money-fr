# Fixtures of the execution 2018 parser

Each file is a cut of the `records.json` of a source of the execution 2018, fetched with
`uv run python -m core fetch <source id>` on 30 November 2026 (SHA-256 of the whole file in
`sources.lock.json`). The records keep their fields as published, in the form of the fetcher
(sorted fields, compact JSON), one record for each line.

| Fixture | Source | Records kept |
| --- | --- | --- |
| `msn.json` | `execution-2018-msn` | a CCF record (programme 842); a BG record with negative AE (programme 423, title 7); a CAS record (programme 731); two records of programme 105 (titles 2 and 3) |
| `staff.json` | `execution-2018-staff` | the `Budget général` record of programme 105 and the 5 `Budgets annexes` records (612, 613, 614, 623, 624) |
| `min.json` | `execution-2018-min` | the empty record (`(vide)`), the total record (`Total général`) and two records of programmes 842 (CCF) and 104 (BG) |
