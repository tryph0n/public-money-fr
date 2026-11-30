# Fixture of the voted 2011 annex budget parser

`attachment.csv` is the whole attachment `Loi de finances initiale 2011,budgets annexes .csv` of the
source `voted-2011-ba` (32 lines, Windows-1252), fetched with `uv run python -m core fetch
voted-2011-ba` on 30 November 2026; its SHA-256 is the one of the manifest entry. The file is
small, so it is kept whole: the totals tests run on the full file.
