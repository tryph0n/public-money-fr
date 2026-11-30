# Fixtures of the voted 2010 to 2014 parser

Each file is a cut of the `records.json` of a source of the voted 2010 to 2014, fetched with
`uv run python -m core fetch <source id>` on 30 November 2026 (SHA-256 of the whole file in the
manifest entry). The records keep their fields as published, in the form of the fetcher (sorted
fields, compact JSON), one record for each line.

| Fixture | Source | Records kept |
| --- | --- | --- |
| `bg_2011.json` | `voted-2011-bg` | programme 304 (title 6 and title 3, a negative amendment), programme 105 action 06 (titles 2, 3, 5 and 6; negative amendments, zero cells); with `aelf_2010` and `cplf_n1` |
| `cas_2011.json` | `voted-2011-cas` | programme 751 (title as a number; amendments equal to minus the bill) |
| `bg_2013.json` | `voted-2013-bg` | programme 207 action 01 (categories 21, 22, 23, 31, 62), programme 501 (category `0`) |
| `ccf_2013.json` | `voted-2013-ccf` | programme 811 (programme and category as numbers) |
| `bg_2014.json` | `voted-2014-bg` | programme 313; column `aelf_2013` |
| `ba_2012.json` | `voted-2012-ba` | programmes 613 (title 2 and other titles) and 624 (title 2 is 0) |
