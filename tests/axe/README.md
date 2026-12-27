# axe-core

`axe.min.js` is the minified build of the npm package `axe-core`, which the browser tests inject
into a page to find accessibility violations (`tests/browser_support.py`). Playwright does not
include it. The file is unchanged; the licence files are those of the npm tarball.

The tarball was checked against the `dist.integrity` of the npm registry (2026-12-26) before the
files were taken from it. `tests/test_axe_file.py` fails when this record or the files differ.

| File | Version | Licence | Tarball | SHA-256 of the file | `dist.integrity` of the tarball |
| --- | --- | --- | --- | --- | --- |
| `axe.min.js` | `4.14.1` | MPL-2.0 | `https://registry.npmjs.org/axe-core/-/axe-core-4.14.1.tgz` | `29348999450cdf2849a8e70b7912fc2da85a849da39c0d0d5394f51d4a9ed95c` | `sha512-FHfa+lmNjQZfJz1q8wKqIDwC6DExcHt/pkjNQb09a3NPjCKg2rhu5qb2S4r76ASyFNNtuFooJpZe37OgudVGtQ==` |

`LICENSE` is the Mozilla Public License 2.0 of the package, and `LICENSE-3RD-PARTY.txt` the notices
of the code that the build holds. The file is read by the tests only; the site does not serve it.

## Update

Download the tarball of the new version from the npm registry into an empty folder, check it
against `dist.integrity`, extract it without running any code of it, copy `axe.min.js`, `LICENSE`
and `LICENSE-3RD-PARTY.txt` here, and change the table. A new rule of axe-core can find a violation
that the pages already have: fix the page, not the test.
