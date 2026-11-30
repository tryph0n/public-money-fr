# Fixtures of the voted 2015 to 2017 parser

Each file is a cut of an attachment of the source named below, fetched with
`uv run python -m core fetch <source id>` on 30 November 2026: the preamble and the header,
then whole lines of the file, unchanged (Windows-1252, CRLF). The budget général fixtures with
programme 105 are `tests/fixtures/g2_pivot/LFI2016-BG-Action_Titre.csv` and
`tests/fixtures/g2_pivot/LFI2017-BG-Action_Titre.csv`.

| Fixture | Source id | Lines | Why |
| --- | --- | --- | --- |
| `LFI2016-CAS-Action_Titre.csv` | `voted-2016` | 9 | part CAS, a negative `AEAMT` and `CPAMT` (`-5 250 000`, programme 751, title 5), an amendment of 30 000 000 |
| `LFI2017-CAS-Action_Titre.csv` | `voted-2017` | 9 | part CAS of 2017, upper-case preamble, action codes of two digits |
| `LFI2016-BG-Action_Titre.csv` | `voted-2016` | 7 | preamble, header and 3 lines that are not next to each other in the file (lines 464, 552 and 553): programme 345 and programmes 336 and 338, with `0` in `AELF 2015` and `CPLF 2015`; programmes 336 and 338 are in the 2015 law with 0, programme 345 is not |
| `LFI2016-CCF-Action_Titre.csv` | `voted-2016` | 8 | preamble, header and the lines 5 and 8 to 10 of the file: programme 811 with `0`, programmes 821, 823 and 824 with amounts |

The 2016 files hold the 2015 vote in the columns `AELF 2015` and `CPLF 2015`.
