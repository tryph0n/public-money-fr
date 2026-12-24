import json
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import quote

import pytest

from core.fetch.adapters import DATA_GOUV
from core.fetch.fetcher import Fetcher
from core.fetch.http import HttpClient
from core.fetch.lockfile import Lockfile, sha256_of
from core.sources.manifest import ManifestError, Source, file_periods, load_source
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
            r"smb_month_columns, got 'unknown_form'",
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
