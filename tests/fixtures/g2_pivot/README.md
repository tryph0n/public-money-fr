# Fixtures of the G2 pivot reader

Each file is a cut of an attachment of the source named below, fetched with
`uv run python -m core fetch <source id>` on 30 November 2026: the preamble and the header,
then whole lines of the file, unchanged (Windows-1252, CRLF).

| Fixture | Source id | Lines | Why |
| --- | --- | --- | --- |
| `PLR2015-Exec-Msn_AE-CCF.csv` | `plr-2015-execution` | 8 | execution, `AE` line, header on line 5, part CCF, empty trailing columns |
| `PLR2014-Exec-Msn_CP.csv` | `execution-2014` | 9 | execution, `CP` line, `Type budget;All`, empty title cells |
| `LFI2017-BG-Action_Titre.csv` | `voted-2017` | 9 | voted, header on line 4, upper-case preamble, two actions of programme 105 |
| `LFI2016-BG-Action_Titre.csv` | `voted-2016` | 8 | voted 2016 file of an entry that covers 2015 and 2016 |
| `LFI2016-T2_HT2-BA-Programme.csv` | `voted-2016` | 9 | whole file, annex budgets, no credit type |
| `LFI2017-T2_HT2-CCF-Programme.csv` | `voted-2017` | 7 | starts with `Gestion;2016`; cut from the fetch of `voted-2017` of 30 November 2026, when the entry still listed the file; the entry no longer lists it, because no parser reads it |
