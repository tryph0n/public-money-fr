# Contributing

- Open an issue before you open a pull request.
- Install the project with the [quick start](README.md#quick-start) of the README. The checks
  that CI runs, the docstring style and the rules for pull requests are below.
- Write the pull request title in the [Conventional Commits](https://www.conventionalcommits.org/en/v1.0.0/)
  form, for example `fix(core): handle an empty file`. A squash merge uses the title as the
  commit message.
- Answer each line of the checklist in `.github/pull_request_template.md`.

The reference for a developer is the page [Pipeline reference](https://public-money-fr.readthedocs.io/en/latest/develop.html) of the docs.

## Checks

Continuous integration (`.github/workflows/ci.yml`) runs ruff (lint and format check), mypy,
pytest (the browser tests included) and the docs build (job `check`), actionlint on the workflow files (job `workflows`) and
the build of the static site with the runtime dependencies only and the weight of its pages (job `site`), on each pull request and on each push to `main`. Run the same checks;
on a clean clone, each one exits 0:

```sh
uv run playwright install --only-shell chromium
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest -n auto
uv run --locked --group docs sphinx-build -W --keep-going -b html docs docs/_build/html
uvx --from actionlint-py==1.7.12.25 actionlint
```

`-n auto` (pytest-xdist) runs the tests in one process for each core; without it, they run in one process,
and a debugger works.

The tests marked `browser` (`tests/test_browser_*.py`) start a headless Chromium through Playwright, so
`playwright install` comes once before the first `pytest` (on Linux without the system packages of the
browser, add `--with-deps`; it needs root). Leave them out with `uv run pytest -m 'not browser'`: the
workflow `data-refresh.yml` does so, and installs no browser. A test gets the marker when it asks for
the fixture `browser` in `tests/conftest.py`; a test checks that none is missed.

The job `site` installs without the dev group, so a page that imports a dev-only package fails
there. It reads the marts that the pages name from Hugging Face, as the deploy does: when Hugging
Face does not answer, the job fails, and a later run can pass. To run it without removing the dev
tools of your working copy, give the install its own environment:

```sh
export UV_PROJECT_ENVIRONMENT="$(mktemp -d)"
uv sync --locked --no-dev
uv run --no-sync python -m web.build "$(mktemp -d)"
```

`uv run pre-commit install` installs a git hook that runs `ruff check --fix` and `ruff format`
on the Python files of each commit (`.pre-commit-config.yaml`).

## Add a source

The page [Add a source](https://public-money-fr.readthedocs.io/en/latest/add_source.html) of the
docs gives the steps.

## Repository layout

| Path | Content |
| --- | --- |
| `web/` | the static site: one module per page in `web/pages/` (each gives `PAGE`: the path, the title, the marts that the page reads and the function that makes its content from them) plus `construction.py`, the state paragraph of a page that shows no data yet, `budget_tests.py` and `rules/`, the parts of rules A, B and C on the pages of tests 2 and 3 (one module per rule), the pages of each project in `web/pages/projects.py`, the pages and the header in `web/catalog.py`, the name of the site in `web/model.py`, the writer `web/writer.py`, the numbering of the charts and tables of a page in `web/exhibits.py`, the ids of the sections and the contents in `web/layout.py`, the layout of a chart in `web/charts.py` (its docstring holds the rule on charts), the look of a chart in `web/chart_look.py`, the French spaces and apostrophes of the text in `web/typography.py`, what another site shows for a link of a page in `web/share.py`, the colours and fonts in `web/theme.py` (the only file that holds a colour; the build writes `tokens.css`, `favicon.svg` and the looks of the charts, `chart-themes.js`, from it), the message of a mart that is not published yet in `web/marts.py`, and the build `uv run python -m web.build` (reads the marts, writes `data/site/`) |
| `scripts/` | scripts that rebuild committed files: `scripts/build_fonts.py` writes the fonts and their licence files in `web/static/fonts/` from pinned inputs, and `scripts/build_preview.py` writes `web/static/preview.png`, the image that other sites show for a link of the site, from the published table |
| `core/` | the shared package: command line, fetch, parse, tables, publish, and the source manifest in `core/sources/` |
| `projects/` | one package for each project |
| `docs/` | the documentation that Read the Docs builds with Sphinx |
| `tests/` | the pytest tests and their fixtures; the browser tests (marker `browser`) and the axe-core file they inject (`tests/axe/`) |
| `.github/` | the workflows, the scripts that report a failed refresh and a changed pin (`.github/scripts/`), the issue form, the pull request template and the Dependabot settings |
| `sources.lock.json` | the size and SHA-256 of each fetched file, and the series checksum of a file of kind `archive` |
| `data/` | the raw files and the built tables, made by the commands; git-ignored |

## Docstring style

Docstrings in `core` use the [Google style](https://google.github.io/styleguide/pyguide.html#38-comments-and-docstrings).
Sphinx renders the `Args`, `Returns` and `Raises` sections as a parameter list on the API
reference page (`sphinx.ext.napoleon`). Ruff checks the style (`D` rules, Google convention);
it does not require a docstring on every object. A test (`tests/test_packages.py`) requires one
in the `__init__.py` of `core` and of each of its packages: the API reference shows it as the
summary of the package.

Write types in the function signature, not in the docstring. Mypy checks the annotations, a
copy in the docstring can drift from them, and a docstring type such as `int, optional`
breaks the docs build (`nitpicky` mode).

```python
def share(part: float, total: float) -> float:
    """Return a part as a share of a total.

    Args:
        part: Amount of the part, in euros.
        total: Amount of the total, in euros.

    Returns:
        The share, between 0 and 1.

    Raises:
        ValueError: If `total` is zero.
    """
```

## Pull requests

Each pull request answers the side-effects checklist of `.github/pull_request_template.md`:
for the README, the docs, the diagrams, the CI, the data pipeline and the other shared files, it
updates each one that the change affects in the same pull request, or says why no update is needed.

The web form and an interactive `gh pr create` offer the template. A body given with `--body`,
`--body-file` or to the REST API does not get it. So a pull request created from a terminal or with the REST API
takes a copy of the template as its body and answers each line: copy the file, answer each
line, then run `gh pr create --title "..." --body-file <file>`.

## Licence of a contribution

- Code and documentation are accepted under Apache-2.0, except the font files of `web/static/fonts/`, which are under the SIL OFL 1.1, and the chart scripts of `web/static/vendor/`, which are copies of npm releases under their own licences (BSD-3-Clause for the three scripts, ISC for the French date locale next to them).
- Rows of data are accepted under Licence Ouverte 2.0. Each row has a public source and a date.

## Other reports

- An error in the data: open an issue with the "Data error" form.
- A vulnerability: follow [SECURITY.md](SECURITY.md). Do not open a public issue.
