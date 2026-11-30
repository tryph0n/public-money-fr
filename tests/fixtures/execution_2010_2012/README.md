# Fixtures of the execution 2010 to 2012 parser

Each file is a cut of the `records.json` of a source of the execution 2010 to 2012, fetched with
`uv run python -m core fetch <source id>` on 30 November 2026 (SHA-256 of the whole file in the
manifest entry). The records keep their fields as published, in the form of the fetcher (sorted
fields, compact JSON), one record for each line.

| Fixture | Source | Records kept |
| --- | --- | --- |
| `bg_cp_2010.json` | `execution-2010-bg-cp` | programme 209 action 01 (title 2, title 3, zero cells, empty cells); programme 214 action 07 (title 2 negative) |
| `ccf_ae_2010.json` | `execution-2010-ccf-ae` | programme 842 action 01 (title 7 as the text `241 934 420`; a ministry, no mission) |
| `cas_ae_2011.json` | `execution-2011-cas-ae` | the first record (programme 782, title 6 is `0`; a ministry, no mission) |
| `bg_ae_2011_long.json` | `execution-2011-bg-ae` | programme 105, actions 01 and 02 (long shape; title 5 negative in action 01) |
| `cp_2012.json` | `execution-2012-cp` | programmes 842 (CCF), 731 (CAS), 105 actions 01 and 02, 134 action 04 (title 7 negative) |
