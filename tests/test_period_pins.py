import dataclasses
import json
import logging
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import quote

import pytest

from core.fetch.adapters import DATA_GOUV
from core.fetch.fetcher import Fetcher
from core.fetch.http import HttpClient
from core.fetch.lockfile import Lockfile, sha256_of
from core.fetch.pins import main as pin_check
from core.fetch.pins import pin_findings, pin_report
from core.publish.freshness import StaleDateError, check_last_update
from core.sources.manifest import ManifestError, Source, file_periods, listed_file_keys, load_source
from tests.blocked_support import mart_builder
from tests.fake_server import FakeServer, body, running_server
from tests.test_periods import BASE, FORM, MONTHS, ROWS, build, row
from tests.test_sources_manifest import VALID, write

PORTAL = "data.economie.gouv.fr"
KEY = "Serie longue SMB_DGFiP_2024-xx.csv"
THROUGH = "2026-10"
ATTACHMENTS = {
    "kind": "attachments",
    "portal": PORTAL,
    "dataset_id": "smb",
    "files": [KEY],
    "periods": {KEY: "smb_month_columns"},
}
LONGER = build([*MONTHS, "30/11/2026"], [[*r, "99"] for r in ROWS])
AMOUNT_CHANGED = build(MONTHS, [row("a", ["1,5", "2,5", "3,6"]), ROWS[1]])


def last_update(data: bytes = BASE, **changes: object) -> dict[str, object]:
    return {
        **VALID["last_update"],  # type: ignore[dict-item]
        "files": {KEY: sha256_of(data)},
        "series_sha256": {KEY: FORM.checksum(data, THROUGH)},
        "through": {KEY: THROUGH},
        **changes,
    }


def load(tmp_path: Path, access: dict[str, object] = ATTACHMENTS, **update: object) -> Source:
    return load_source(write(tmp_path, access=access, last_update=last_update(**update)))


@pytest.fixture
def server() -> Iterator[FakeServer]:
    with running_server() as fake:
        yield fake


def serve(server: FakeServer, files: dict[str, bytes]) -> None:
    listing = [
        {"href": f"{server.url}/att/{quote(title)}", "metas": {"title": title}} for title in files
    ]
    server.serve(
        "/api/explore/v2.1/catalog/datasets/smb/attachments",
        body(json.dumps({"attachments": listing}).encode(), "application/json"),
    )
    for title, data in files.items():
        server.serve(f"/att/{quote(title)}", body(data))


def fetcher(server: FakeServer, root: Path) -> Fetcher:
    return Fetcher(
        raw_dir=root / "raw",
        manual_dir=root / "manual",
        lock_path=root / "sources.lock.json",
        client=HttpClient(max_attempts=1, backoff=0, sleep=lambda _: None),
        base_urls={PORTAL: server.url, DATA_GOUV: server.url},
    )


def lock_of(server: FakeServer, root: Path, source: Source, data: bytes) -> Lockfile:
    serve(server, {KEY: data})
    run = fetcher(server, root)
    run.fetch(source)
    return run.lock


def test_the_manifest_gives_the_form_and_through_of_a_file(tmp_path: Path) -> None:
    source = load(tmp_path)
    periods = file_periods(source, KEY)
    assert periods is not None
    assert (periods.form_name, periods.through) == ("smb_month_columns", THROUGH)
    assert file_periods(source, "other.csv") is None
    first_pin = file_periods(dataclasses.replace(source, last_update=None), KEY)
    assert first_pin is not None and first_pin.through is None
    assert source.last_update is not None
    assert source.last_update.series_sha256 == {KEY: FORM.checksum(BASE, THROUGH)}
    url_file = {
        "kind": "url_file",
        "download_url": "https://x/a.csv",
        "file_name": "a.csv",
        "page_url": "https://x/",
        "periods": {"a.csv": "smb_month_columns"},
    }
    assert file_periods(load_source(write(tmp_path, access=url_file)), "a.csv") is not None


@pytest.mark.parametrize(
    ("access", "update", "message"),
    [
        (
            {**ATTACHMENTS, "periods": {KEY: "unknown_form"}},
            {},
            r"^demo\.yaml: access\.periods\.Serie longue SMB_DGFiP_2024-xx\.csv: must be one of "
            r".*got 'unknown_form'",
        ),
        (
            {**ATTACHMENTS, "periods": {"other.csv": "smb_month_columns"}},
            {},
            r"^demo\.yaml: access\.periods\.other\.csv: must be a file of the source",
        ),
        (
            {"kind": "records", "portal": PORTAL, "dataset_id": "d", "periods": {}},
            {"series_sha256": {}, "through": {}},
            r"^demo\.yaml: access\.periods",
        ),
        (
            {**ATTACHMENTS, "files": [KEY, "texts.csv"]},
            {"through": {"texts.csv": THROUGH}},
            r"^demo\.yaml: last_update\.through\.texts\.csv: allowed only for a file that names a "
            "form",
        ),
        (
            ATTACHMENTS,
            {"through": {KEY: "2026-Q3"}},
            rf"^demo\.yaml: last_update\.through\.{KEY}: .*2026-Q3",
        ),
        (
            ATTACHMENTS,
            {"through": {KEY: 2026}},
            rf"^demo\.yaml: last_update\.through\.{KEY}: must be a non-empty text",
        ),
        (
            {**ATTACHMENTS, "files": [KEY, "texts.csv"]},
            {
                "series_sha256": {"texts.csv": "ab" * 32},
                "files": {KEY: "ab" * 32, "texts.csv": "ab" * 32},
            },
            r"^demo\.yaml: last_update\.series_sha256: allowed only for a source of kind archive "
            "or for a file that names a form",
        ),
    ],
    ids=[
        "unknown form",
        "key not a file",
        "kind without periods",
        "through without form",
        "through refused by the form",
        "through is not a text",
        "series checksum of a file with no form",
    ],
)
def test_the_manifest_refuses_a_bad_form_or_through(
    tmp_path: Path, access: dict[str, object], update: dict[str, object], message: str
) -> None:
    with pytest.raises(ManifestError, match=message):
        load_source(write(tmp_path, access=access, last_update=last_update(**update)))


def test_a_later_month_gives_the_same_series_sha256_downloaded_or_cached(
    server: FakeServer, tmp_path: Path
) -> None:
    source = load(tmp_path)
    base = lock_of(server, tmp_path / "base", source, BASE)
    longer = lock_of(server, tmp_path / "longer", source, LONGER)
    entry = base.entries["demo"][KEY]
    assert entry.series_sha256 == FORM.checksum(BASE, THROUGH)
    assert longer.entries["demo"][KEY].sha256 != entry.sha256
    assert longer.entries["demo"][KEY].series_sha256 == entry.series_sha256

    cached = fetcher(server, tmp_path / "base")
    cached.fetch(source)
    assert cached.lock.entries["demo"][KEY].series_sha256 == entry.series_sha256
    earlier = load(tmp_path, through={KEY: "2024-04"})
    cached.fetch(earlier)
    assert cached.lock.entries["demo"][KEY].series_sha256 == FORM.checksum(BASE, "2024-04")


@pytest.mark.parametrize(
    ("update", "data", "reason"),
    [
        ({"through": {}}, BASE, "last_update.through gives no period"),
        ({"through": {KEY: "2030-01"}}, BASE, "no column is of the month 2030-01"),
        ({}, b"not utf-16", "not UTF-16"),
    ],
    ids=["no through", "no such period", "not decodable"],
)
def test_no_period_checksum_and_a_warning_when_the_form_cannot_read(
    server: FakeServer,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    update: dict[str, object],
    data: bytes,
    reason: str,
) -> None:
    source = load(tmp_path, **update)
    other = dataclasses.replace(
        source, id="other", access={**ATTACHMENTS, "periods": {}}, last_update=None
    )
    serve(server, {KEY: data})
    run = fetcher(server, tmp_path)
    caplog.set_level(logging.WARNING)

    results = run.fetch_all([source, other])

    assert [item.source_id for item in results] == ["demo", "other"]
    assert run.lock.entries["demo"][KEY].series_sha256 is None
    (line,) = [r.getMessage() for r in caplog.records if "no period checksum" in r.getMessage()]
    assert "demo" in line and KEY in line and reason in line


def test_pin_check_and_freshness_pass_with_a_later_month(
    server: FakeServer, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    source = load(tmp_path)
    committed = lock_of(server, tmp_path / "a", source, BASE)
    current = lock_of(server, tmp_path / "b", source, LONGER)
    caplog.set_level(logging.INFO)

    (finding,) = pin_findings(committed, current, {"demo": source})
    assert finding.later_through == THROUGH
    report = pin_report([finding], {"demo": source}, [mart_builder("t", "finance", "demo")])
    assert report["blocked"] == [] and report["changed"] == []
    (later,) = report["later_periods"]  # type: ignore[misc]
    assert (later["source"], later["file"], later["through"]) == ("demo", KEY, THROUGH)
    assert later["page"] == source.last_update.url  # type: ignore[union-attr]

    (line,) = [r.getMessage() for r in caplog.records if r.name.endswith("pins")]
    assert "periods up to 2026-10 (form smb_month_columns)" in line
    assert "selected series" not in line
    check_last_update(["demo"], {"demo": source}, current)


def test_the_pin_check_command_logs_info_only_and_reports_a_later_month(
    server: FakeServer,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    capsys: pytest.CaptureFixture[str],
) -> None:
    source = load(tmp_path)
    committed = lock_of(server, tmp_path / "a", source, BASE)
    current = lock_of(server, tmp_path / "b", source, LONGER)
    (tmp_path / "old.json").write_text(committed.dumps(), encoding="utf-8")
    (tmp_path / "new.json").write_text(current.dumps(), encoding="utf-8")
    caplog.set_level(logging.INFO)

    code = pin_check(
        [
            str(tmp_path / "old.json"),
            str(tmp_path / "new.json"),
            "--manifest-dir",
            str(tmp_path),
            "--report",
            str(tmp_path / "report.json"),
        ],
        [mart_builder("t", "finance", "demo")],
    )

    assert code == 0
    assert [r.levelname for r in caplog.records if r.name.endswith("pins")] == ["INFO"]
    assert "no changed pin" in capsys.readouterr().out
    report = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    assert (report["blocked"], report["changed"]) == ([], [])
    assert [item["file"] for item in report["later_periods"]] == [KEY]


def test_a_changed_amount_up_to_through_is_a_changed_pin_and_stops_the_publish(
    server: FakeServer, tmp_path: Path
) -> None:
    source = load(tmp_path)
    committed = lock_of(server, tmp_path / "a", source, BASE)
    current = lock_of(server, tmp_path / "b", source, AMOUNT_CHANGED)

    (finding,) = pin_findings(committed, current, {"demo": source})
    assert (finding.source_id, finding.key) == ("demo", KEY)
    assert finding.later_through is None
    with pytest.raises(StaleDateError) as raised:
        check_last_update(["demo"], {"demo": source}, current)
    message = str(raised.value)
    assert "the file and its periods up to 2026-10 (form smb_month_columns)" in message
    assert "date, where, read_on, files, series_sha256, through" in message
    assert "access.series" not in message


@pytest.mark.parametrize(
    ("sha256", "series", "text"),
    [
        (None, None, "no series checksum: " + KEY),
        (
            "cd" * 32,
            None,
            "nobody can tell if its periods up to 2026-10 (form smb_month_columns) changed",
        ),
        (
            None,
            "ef" * 32,
            "does not match last_update.series_sha256 (check access.periods, "
            "last_update.through and last_update.series_sha256)",
        ),
    ],
    ids=["no value, file unchanged", "no value, file changed", "value differs"],
)
def test_freshness_names_the_form_when_the_lockfile_has_no_checksum_or_does_not_match(
    server: FakeServer, tmp_path: Path, sha256: str | None, series: str | None, text: str
) -> None:
    source = load(tmp_path)
    entry = lock_of(server, tmp_path / "a", source, BASE).entries["demo"][KEY]
    changes = {"series_sha256": series, **({} if sha256 is None else {"sha256": sha256})}
    stale = Lockfile({"demo": {KEY: dataclasses.replace(entry, **changes)}})

    with pytest.raises(StaleDateError) as raised:
        check_last_update(["demo"], {"demo": source}, stale)

    assert text in str(raised.value)
    assert "access.series" not in str(raised.value)
    if series is None:
        assert "access.periods, last_update.through and the file" in str(raised.value)


def test_listed_file_keys_gives_the_keys_of_a_kind_and_refuses_a_kind_with_none() -> None:
    assert listed_file_keys({"kind": "archive", "member": "A.TXT"}) == ("A.TXT",)
    assert listed_file_keys({"kind": "data_gouv", "files": ["a", "b"]}) == ("a", "b")
    with pytest.raises(ManifestError, match="records"):
        listed_file_keys({"kind": "records"})
