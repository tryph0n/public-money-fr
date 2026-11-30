# Fixtures of the records reader

`lfi-2019-voted.json` is a cut of `records.json` of the source `lfi-2019-voted` (dataset
`loi-de-finances-initiale-pour-2019-lfi-2019-1` on `data.economie.gouv.fr`, 2,260 records),
fetched with `uv run python -m core fetch lfi-2019-voted` on 30 November 2026 (SHA-256 of the
whole file in `sources.lock.json`). It keeps 6 records, with their fields as published, in
the form of the fetcher (sorted fields, compact JSON), one record for each line:

| Record in the full file | Why it is kept |
| --- | --- |
| programme 842, title 7, `Comptes de concours financiers` | a CCF record |
| programme 731, title 7, `Comptes d'affectation spéciale`, amounts `0` | a CAS record, and `0` is an amount |
| programme 423, title 3, `ae_lfi_2019` null | a null amount gives no row |
| programme 104, title 3, two records (actions) | two actions of one programme are summed |
| programme 218, title 2, `Budget général` | title 2 |

`voted-2019-staff.json` is a cut of `records.json` of the source `voted-2019-staff` (dataset
`loi-de-finances-initiale-pour-2019-lfi-2019`, 178 records), fetched with
`uv run python -m core fetch voted-2019-staff` on 30 November 2026. It keeps 6 records in the
same form: the 5 records of `Budgets annexes` (programmes 612, 613, 614, 623 and 624; 612, 614
and 623 have a null `t2_ae_cp_lfi_2019`, so a null title 2 gives no row) and the record of
programme 551, `Budget général`, which gives no credit row from this source.
