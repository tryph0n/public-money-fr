# Add a source

1. Write one YAML file in `core/sources/`, with `last_update: null` until its files are fetched.
   The API page of {py:mod}`core.sources.manifest` gives the rules of its fields. A file at a
   fixed URL that is neither a portal attachment nor a zip member (an API answer) has the access
   kind `url_file`; if its answer holds the time of the request, name a canonical form in
   `access.canonical`, so that two fetches of unchanged data give one checksum.
   Write `generation` as `G1` to `G5` for a State budget file of one of the five generations
   ([State budget model](state_budget_model.md)), and `not applicable` for any other source, such
   as a RAP synthesis workbook, an AMECO series or the State balance sheet; the load takes any text.
   A licence name that no other entry has needs a record of the duties that it puts on the
   dataset card (none, a change note, a disclaimer) in `core/publish/licence_duties.py`
   (`DUTIES`), else a publish of a table that reads the source stops. The ODbL licence gets no
   record, because no table loads an ODbL file: its share-alike term would conflict with the
   Licence Ouverte 2.0 of the published datasets, so the project reads its ODbL file
   (`rbde-2015-check`) only as a check.
2. Before the first fetch, read the `robots.txt` of the host of each needed file. When it refuses
   the path of a file (the Insee `robots.txt` has `Disallow: *.xlsx`, so the two Insee workbooks
   are manual sources), do not fetch that file: give the source the kind `manual`. A person
   downloads the file by hand into `data/manual/`, and its SHA-256 goes in `sources.lock.json`
   ([Fetch the sources](develop.md#fetch-the-sources) describes a manual source;
   [Committed rows of manual sources](develop.md#committed-rows-of-manual-sources) describes its
   rows). Otherwise the monthly refresh fetches the file each month against the rules of the host.
3. Then run `uv run python -m core fetch <source id>`.
4. Read the date of last update that the producer states, and fill `last_update`: `date`, `url`,
   `where`, `read_on`, and in `files` the SHA-256 of each fetched file, under the same key as in
   `sources.lock.json`. For a source of kind `archive`, also copy `series_sha256` of each file from
   the lockfile into `last_update.series_sha256`, under the same key; if the fetch warned that a
   listed series is missing, it wrote no value: check `access.series` and the file first.
   A file that holds one value for each period and gets a new period at each update (the State
   budget files of the monthly situation) is read by periods: name its form in `access.periods`,
   under its file key (for a source of kind `attachments` or `url_file`), and give no
   `last_update.through` yet. The fetch needs `through` to write the checksum, and `last_update`
   needs the SHA-256 of a fetched file, so: fetch, fill `last_update` with `through` (the last
   period that you read, for each such file), fetch again (the cache gives the file), then copy
   `series_sha256` of the lockfile into `last_update.series_sha256`. When the fetch warns that it
   writes no period checksum, check `access.periods`, `last_update.through` and the file. The
   URL of an Insee or Eurostat file with a form asks for all periods or for a fixed
   `startPeriod`, never `lastNObservations`, whose window moves at each update. The
   builder of such a file reads no period after `through`
   ([Changed pins and the series checksum](develop.md#changed-pins-and-the-series-checksum)).
5. Give the producer and the licence of the source a French name in `web/source_names.py`
   (`PRODUCERS`, `LICENCES`: the official name of the body, with the site that gives the file when
   it is not the body's own, and the page of the licence), and add the id of the source to
   `ENGLISH_TITLES` when its title is English. The block « Sources et méthode » of the site writes
   these names, and `tests/test_site_sources.py` fails on a producer or a licence with no entry.
6. Commit the YAML file with the new entries of `sources.lock.json`: the monthly refresh fails on
   a fetched file that has no entry in the committed lockfile, and a publish of a table that reads
   the source stops when the pinned checksums of the source do not match `last_update`
   ([Changed pins and the series checksum](develop.md#changed-pins-and-the-series-checksum)).

The data catalogue is generated from the source manifest at each build
(`core/publish/catalogue.py`, called from `docs/conf.py`): one page per `core/sources/*.yaml`
file, in `docs/_generated/` (git-ignored). An entry that breaks a manifest rule, such as a
missing licence, fails the build. The page "Licences and attributions" lists the new source under its
licence name with no edit. A new licence name needs a row in `REUSER_ASKS`
(`core/publish/licence_duties.py`), and one in `DUTIES` when a table reads the source: without them
the docs build fails.
