# Chart scripts

Copies of three npm releases, served by the site so that no page loads a script from another
host. Altair writes its Vega-Lite specs for Vega-Lite `6.4.1`, Vega 6 and vega-embed 7
(`SCHEMA_VERSION`, `VEGA_VERSION` and `VEGAEMBED_VERSION` of Altair 6.4.0); `tests/test_chart_scripts.py`
fails when this record, the files or Altair differ.

Each file is the minified build of the release (`build/<name>.min.js` in the npm tarball), unchanged.
The tarball of each release was checked against the `dist.integrity` of the npm registry
(2026-12-26) before the file was taken from it.

The last line of `vega-lite.min.js` and `vega-embed.min.js` names a source map (`.map`) that is not
copied here: a browser asks for it only when its developer tools are open, and a missing map then
changes nothing for the page.

| Script | Version | Tarball | SHA-256 of the file | `dist.integrity` of the tarball |
| --- | --- | --- | --- | --- |
| `vega.min.js` | `6.4.5` | `https://registry.npmjs.org/vega/-/vega-6.4.5.tgz` | `847bc1e2cd1564ed8448133e3c733699d91aad1f01aacdbff91914ee91fc46c5` | `sha512-9PI9uKAZTvbLhY+SLcEv4jRaMtca5TNmfZi+YfOhtDASHtuV7IKV/+m7tH+0b5Fm4SwaqC56CS64fsfcco8gZA==` |
| `vega-lite.min.js` | `6.4.1` | `https://registry.npmjs.org/vega-lite/-/vega-lite-6.4.1.tgz` | `6d5035fdd429b4bc6f91f3754426c3f516f3dbd8e08b105cfc2496bed4ebd254` | `sha512-KO3ybHNouRK4A0al/+2fN9UqgTEfxrd/ntGLY933Hg5UOYotDVQdshR3zn7OfXwQ7uj0W96Vfa5R+QxO8am3IQ==` |
| `vega-embed.min.js` | `7.5.0` | `https://registry.npmjs.org/vega-embed/-/vega-embed-7.5.0.tgz` | `e538a3555ac7481a8ece148524edc28928392021defe73a27933295066e1fe2b` | `sha512-yMWESpohQ/l9UIRtjZSC73pMjQfaxJSxBc77TFfvWU5ppczdqclyidWK0+hM62uaY+hx4x8TDgFJbwG+MbyGUQ==` |

All three releases are under the BSD-3-Clause licence. Vega-Lite is the exact version of Altair;
Vega and vega-embed are the latest releases of the major version that Altair names.

## The French dates

`d3-time-format-fr-FR.json` holds the names of the days and months and the date formats of
`d3-time-format`, the package that formats the dates of Vega. It is `locale/fr-FR.json` of the npm
tarball, unchanged, at the version of the package that the bundle of Vega holds, checked against
`dist.integrity` in the same way (2026-12-26). `web/charts.py` gives it to vega-embed with each
chart.

| File | Version | Tarball | SHA-256 of the file | `dist.integrity` of the tarball |
| --- | --- | --- | --- | --- |
| `d3-time-format-fr-FR.json` | `4.1.1` | `https://registry.npmjs.org/d3-time-format/-/d3-time-format-4.1.1.tgz` | `f17a2b11880dac733f07527623e17bcb3362c83064611a687c2d23376a2c67a0` | `sha512-22XaqjyCjpqgda20erhsOjGmC3vvYwTNYniKAd45W5UWLDF43moeOuV9qYpRqobIlsnK0UhnKZjUUJm3VgORUA==` |

It is under the ISC licence, whose text is the block of `d3-time-format` in `LICENSES-vega.txt`.

## Licence notices

`LICENSES-vega.txt`, `LICENSES-vega-lite.txt` and `LICENSES-vega-embed.txt` hold the licence text
of each package that the bundle of the script holds, one block after another, each under a line
`==== <package> <version> (<licence>) ====` (the line is ours; the text under it is the `LICENSE`
file of the npm tarball of that package, unchanged). The packages are the recursive `dependencies`
of the npm entry of the release, at the versions that npm resolved on 2026-12-26 (each tarball
checked against its `dist.integrity`), without:

- `@types/*` and `vega-typings`: type declarations, no code in a bundle;
- `commander`, `iconv-lite` and `safer-buffer`: used by the command-line tools of `d3-dsv` and
  `topojson-client`, which a bundle does not import (none of the three names is in `vega.min.js`).

The bundle of Vega-Lite loads Vega from outside, and so does the bundle of vega-embed (with
Vega-Lite): their packages are in the notice of Vega and Vega-Lite only. The versions of the
packages are those that npm resolves today; a bundle built earlier may hold an older patch version
of a package, whose licence text is the same.

## Update

When Dependabot updates Altair, take the new versions from the installed Altair, download the three
tarballs from the npm registry, check each against its `dist.integrity`, extract them in an empty
folder (run no code of them), copy the three `build/*.min.js` files here, rebuild the three notice
files from the new dependency lists, and change the table of the scripts. When the new
`LICENSES-vega.txt` names another version of `d3-time-format`, take `locale/fr-FR.json` from the
tarball of that version in the same way, and change its table.
