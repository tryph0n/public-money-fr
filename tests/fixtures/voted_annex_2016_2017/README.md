# Fixtures of the voted 2016 and 2017 annex budget parser

Each file is an attachment of the source named below, fetched with
`uv run python -m core fetch <source id>` on 30 November 2026 and kept whole, unchanged
(Windows-1252, CRLF). The annex budget file of 2016 is
`tests/fixtures/g2_pivot/LFI2016-T2_HT2-BA-Programme.csv`.

| Fixture | Source id | Lines | Why |
| --- | --- | --- | --- |
| `LFI2017-T2_HT2-BA-Programme.csv` | `voted-2017` | 9 | whole file of 2017: upper-case preamble, `autres titres` in lower case, one more `;` at the end of each line |
