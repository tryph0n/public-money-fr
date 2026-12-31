<!--
The web form and an interactive `gh pr create` offer this template. A body given with --body,
--body-file or to the REST API does not get it. From a terminal or the REST API, copy this file to a body file,
answer each line, then run: gh pr create --title "..." --body-file <file>
-->

<!-- Write "Part of #<issue number>" instead when this pull request does not finish the issue. -->
Closes #

## Why

## What changed

## Acceptance

<!-- Each box of the issue, ticked, with how it was checked. -->

## Claims and proofs

<!-- One line for each behaviour claim: the test or run that fails if the claim is false. -->

## Defaults taken

## Side effects

<!-- Answer each line. Tick it when it is answered. -->

- [ ] README (`README.md`, for a visitor: what the project does now, where the data is, how to run it): does a sentence become false with this change? Updated in this pull request (say what), or no sentence becomes false (say which ones you checked):
- [ ] Docs (`docs/`, the Read the Docs site, the reference: methods, sources, commands, tables): does a sentence become false with this change? Updated in this pull request (say what), or no sentence becomes false (say which ones you checked):
- [ ] Diagrams (`docs/diagrams.md` shows them all, with the files that each one describes): does a box or an arrow become false with this change? Updated in this pull request (say which), or no diagram becomes false (say which ones you checked):
- [ ] CI (`.github/workflows/`): updated in this pull request (say what), or no update needed (say why):
- [ ] Data pipeline (refresh workflow, source manifest, data catalogue): updated in this pull request (say what), or no update needed (say why):
- [ ] Other shared files (for example `pyproject.toml`, `uv.lock`, `.readthedocs.yaml`, this template): updated in this pull request (say what), or no update needed (say why):
- [ ] Parser of a manual source (kind `manual`): this pull request does not change it, or it gives here the output of `uv run pytest tests/test_manual_rows.py` run on a machine that has the raw file in `data/manual/` (CI never has the raw file), and the committed rows of the source are extracted again:
