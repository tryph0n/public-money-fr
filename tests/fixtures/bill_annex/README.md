# Fixtures of the annex budget bill parsers

Cuts of the files of the attachments of `plf-2015-bill` to `plf-2019-bill`, fetched with
`uv run python -m core fetch` on 22 December 2026 (SHA-256 of each whole file in the manifest
entry), kept byte for byte.

| Fixture | Records kept |
| --- | --- |
| `PLF 2015 - Dotations des budgets annexes (BA) par mission et titre 2  autres titres.csv` | the whole file (five programmes, with the preamble) |
| `PLF 2015 - Nomenclature par destination.csv` | the header, one row of the general budget, two actions of programme 612, one action of each programme 613, 623 and 624, and a line of separators; programme 614 is absent |
| `PLF2016-BA-Msn-T2_HT2.csv`, `PLF2017-BA-Msn-T2_HT2.csv`, `PLF2018-BA-Msn-T2_HT2.csv` | the whole files (five programmes each, with the preamble) |
| `PLF 2019 budget de l’État suivant titre 2 et hors titre 2 (T2  HT2).csv` | the header, one row of the general budget, one row of the special accounts and the five rows of the annex budgets |

The records datasets of 2013 and 2014 are tested with `../voted_2010_2014/ba_2012.json`, a cut of
the same shape.
