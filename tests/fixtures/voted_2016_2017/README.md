# Fixtures of the voted 2016 and 2017 parser

Each file is a cut of an attachment of the source named below, fetched with
`uv run python -m core fetch <source id>` on 30 November 2026: the preamble and the header,
then whole lines of the file, unchanged (Windows-1252, CRLF). The budget général fixtures of
both years are `tests/fixtures/g2_pivot/LFI2016-BG-Action_Titre.csv` and
`tests/fixtures/g2_pivot/LFI2017-BG-Action_Titre.csv`.

| Fixture | Source id | Lines | Why |
| --- | --- | --- | --- |
| `LFI2016-CAS-Action_Titre.csv` | `voted-2016` | 9 | part CAS, a negative `AEAMT` and `CPAMT` (`-5 250 000`, programme 751, title 5), an amendment of 30 000 000 |
| `LFI2017-CAS-Action_Titre.csv` | `voted-2017` | 9 | part CAS of 2017, upper-case preamble, action codes of two digits |
