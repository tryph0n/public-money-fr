# Fixtures of the execution 2017 parser

Each file is a byte-for-byte extract of a file of the data.gouv.fr dataset `5b116de2c751df6f660cccab`
(Windows-1252, read on 30 November 2026): the header, then the lines named below. Line numbers
count LF bytes in the source file, the header spanning lines 1-2 (1-10 in the staff file).

| Fixture | Lines after the header |
| --- | --- |
| `PLR2017-Exec-Msn_CP-BG.csv` | 3, 135 (a negative amount), 1949, 1950, 1951, 1954, 1955 (rows `#N/A`) |
| `PLR2017-Exec-Msn_CP-CAS.csv` | 3, 55 (a negative amount), 56 |
| `PLR2017-Exec-Msn_CP-CCF.csv` | 3, 4 |
| `PLR2017-Exec-Min_T2_HT2_ETPT-BG_BA.csv` | 49 (a `Budget général` row), 132 to 136 (the 5 `Budgets annexes` rows) |
