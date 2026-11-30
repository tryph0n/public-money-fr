# Fixtures of the execution 2013 and 2014 files

Each file is a cut of an attachment of the source named below, fetched with
`uv run python -m core fetch <source id>` on 30 November 2026: the preamble and the header,
then whole lines of the file, unchanged (Windows-1252, CRLF). Both files say `Type budget;All`.
The attachment of `execution-2013` has no extension and two spaces between some words in its
name; the fixture has a plain name.

| Fixture | Source id | Lines | Why |
| --- | --- | --- | --- |
| `PLR2014-Exec-Msn_CP.csv` | `execution-2014` | 8 | programme 811 (part CCF), programme 791 (part CAS) and programme 401 (part BG, a code of 4xx that only the 2014 files hold) |
| `Execution-2013-Msn_AE.csv` | `execution-2013` | 8 | programme 811, programme 105 action 06 with `-381 755` in `T6`, programme 791 |
