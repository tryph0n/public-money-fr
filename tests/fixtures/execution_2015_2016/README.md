# Fixtures of the execution 2015 and 2016 parser

Each file is a cut of an attachment of the source named below, fetched with
`uv run python -m core fetch <source id>` on 30 November 2026: the preamble and the header,
then whole lines of the file, unchanged (Windows-1252, CRLF). The CCF fixture of 2015 is
`tests/fixtures/g2_pivot/PLR2015-Exec-Msn_AE-CCF.csv`.

| Fixture | Source id | Lines | Why |
| --- | --- | --- | --- |
| `PLR2016-Exec-Msn_CP-BG.csv` | `execution-2016` | 9 | programme 105, four actions, empty title cells |
| `PLR2015-Exec-Msn_AE-BG.csv` | `plr-2015-execution` | 6 | programme 307, action 04, with `-963` in `T4` |
