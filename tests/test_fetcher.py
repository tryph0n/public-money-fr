import dataclasses
import io
import json
import os
import zipfile
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import quote

import pytest

from core.cli import REFUSAL_EXIT_CODE, fetch_summary, main
from core.fetch.adapters import DATA_GOUV, file_keys, manual_name
from core.fetch.fetcher import Fetcher, Origin
from core.fetch.http import FetchError, HttpClient, OfflineError, RefusalError
from core.fetch.lockfile import sha256_of
from core.sources.manifest import MANIFEST_DIR, ManifestError, Source, load_manifest
from tests.fake_server import Behaviour, FakeServer, body, limited, running_server
from tests.insee_support import answer

PORTAL = "data.economie.gouv.fr"
MANUAL_ID = "stability-programme-france-2016"


@pytest.fixture
def server() -> Iterator[FakeServer]:
    with running_server() as fake:
        yield fake


def make_zip(member: str, data: bytes) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(member, data)
    return buffer.getvalue()


def serve_manifest(
    server: FakeServer, sources: dict[str, Source], manual_dir: Path
) -> dict[str, Source]:
    """Serve the five manifest entries on the fake server and point them at it."""
    ods = "/api/explore/v2.1/catalog/datasets"
    patched: dict[str, Source] = {}
    for source_id, source in sources.items():
        access = dict(source.access)
        kind = access["kind"]
        if kind == "records":
            server.serve(
                f"{ods}/{access['dataset_id']}/exports/json",
                body(b'[{"a": 1}]', "application/json"),
            )
        elif kind == "attachments":
            listing = [
                {"href": f"{server.url}/att/{quote(title)}", "metas": {"title": title}}
                for title in access["files"]
            ]
            server.serve(
                f"{ods}/{access['dataset_id']}/attachments",
                body(json.dumps({"attachments": listing}).encode(), "application/json"),
            )
            for title in access["files"]:
                server.serve(f"/att/{quote(title)}", body(f"content of {title}".encode()))
        elif kind == "data_gouv":
            resources = [
                {"title": title, "url": f"{server.url}/res/{access['dataset_id']}/{i}/file{i}.csv"}
                for i, title in enumerate(access["files"])
            ]
            server.serve(
                f"/api/1/datasets/{access['dataset_id']}/",
                body(json.dumps({"resources": resources}).encode(), "application/json"),
            )
            for i, title in enumerate(access["files"]):
                server.serve(
                    f"/res/{access['dataset_id']}/{i}/file{i}.csv",
                    body(f"content of {title}".encode()),
                )
        elif kind == "archive":
            server.serve(
                f"/{source_id}.zip",
                body(make_zip(access["member"], b"FRA;1;2\n"), "application/zip"),
            )
            access["download_url"] = f"{server.url}/{source_id}.zip"
        elif kind == "url_file":
            content = b"content of the file"
            if access.get("canonical") == "insee_sdmx":
                content = answer({"2026-Q3": "1.0"})
            server.serve(f"/{source_id}.file", body(content))
            access["download_url"] = f"{server.url}/{source_id}.file"
        else:
            name = manual_name(source)
            (manual_dir / "docs").mkdir(parents=True, exist_ok=True)
            (manual_dir / "docs" / name).write_bytes(b"%PDF hand placed")
            access["sha256"] = sha256_of(b"%PDF hand placed")
        patched[source_id] = dataclasses.replace(source, access=access)
    return patched


def fetcher(server: FakeServer, tmp_path: Path, **options: object) -> Fetcher:
    return Fetcher(
        raw_dir=tmp_path / "raw",
        manual_dir=tmp_path / "manual",
        lock_path=tmp_path / "sources.lock.json",
        client=HttpClient(max_attempts=3, backoff=0, sleep=lambda _: None),
        base_urls={PORTAL: server.url, DATA_GOUV: server.url},
        **options,  # type: ignore[arg-type]
    )


def test_manifest_entries_of_each_kind_twice_download_once(
    server: FakeServer, tmp_path: Path
) -> None:
    sources = serve_manifest(server, load_manifest(MANIFEST_DIR), tmp_path / "manual")
    assert {s.access["kind"] for s in sources.values()} == {
        "records",
        "attachments",
        "data_gouv",
        "archive",
        "manual",
        "url_file",
    }
    first = fetcher(server, tmp_path).fetch_all(sources.values())
    hits_after_first = dict(server.hits)
    assert all(
        item.origin is Origin.DOWNLOADED
        for item in first
        if sources[item.source_id].access["kind"] != "manual"
    )
    assert {
        item.origin for item in first if sources[item.source_id].access["kind"] == "manual"
    } == {Origin.COPIED}
    assert hits_after_first
    assert all(count == 1 for count in hits_after_first.values())

    second = fetcher(server, tmp_path).fetch_all(sources.values())
    assert dict(server.hits) == hits_after_first
    assert {item.origin for item in second} == {Origin.CACHED}
    assert [(i.key, i.sha256) for i in second] == [(i.key, i.sha256) for i in first]


def test_lockfile_is_stable_between_two_runs(server: FakeServer, tmp_path: Path) -> None:
    sources = serve_manifest(server, load_manifest(MANIFEST_DIR), tmp_path / "manual")
    lock = tmp_path / "sources.lock.json"
    fetcher(server, tmp_path, today=lambda: "2026-01-01").fetch_all(sources.values())
    first = lock.read_bytes()
    fetcher(server, tmp_path, today=lambda: "2027-02-02").fetch_all(sources.values())
    assert lock.read_bytes() == first
    fetcher(server, tmp_path, today=lambda: "2027-03-03", force=True).fetch_all(sources.values())
    assert lock.read_bytes() == first


def test_lockfile_records_size_and_sha256(server: FakeServer, tmp_path: Path) -> None:
    sources = serve_manifest(server, load_manifest(MANIFEST_DIR), tmp_path / "manual")
    fetcher(server, tmp_path).fetch(sources["lfi-2019-voted"])
    entry = json.loads((tmp_path / "sources.lock.json").read_text())["sources"]["lfi-2019-voted"][
        "records"
    ]
    data = b'[{"a":1}]'
    assert entry["size"] == len(data)
    assert entry["sha256"] == sha256_of(data)
    assert (tmp_path / "raw" / "lfi-2019-voted" / entry["path"]).read_bytes() == data


def test_offline_uses_the_cache_only(server: FakeServer, tmp_path: Path) -> None:
    sources = serve_manifest(server, load_manifest(MANIFEST_DIR), tmp_path / "manual")
    fetcher(server, tmp_path).fetch_all(sources.values())
    hits = dict(server.hits)
    again = fetcher(server, tmp_path, offline=True).fetch_all(sources.values())
    assert dict(server.hits) == hits
    assert len(again) == sum(len(file_keys(s)) for s in sources.values())


def test_offline_with_an_empty_cache_fails_without_a_request(
    server: FakeServer, tmp_path: Path
) -> None:
    sources = serve_manifest(server, load_manifest(MANIFEST_DIR), tmp_path / "manual")
    with pytest.raises(OfflineError, match="lfi-2019-voted"):
        fetcher(server, tmp_path, offline=True).fetch(sources["lfi-2019-voted"])
    assert not server.hits


def test_a_changed_cache_file_is_fetched_again(server: FakeServer, tmp_path: Path) -> None:
    sources = serve_manifest(server, load_manifest(MANIFEST_DIR), tmp_path / "manual")
    source = sources["lfi-2019-voted"]
    result = fetcher(server, tmp_path).fetch(source)[0]
    result.path.write_bytes(b"corrupted")
    again = fetcher(server, tmp_path).fetch(source)[0]
    assert again.origin is Origin.DOWNLOADED
    assert again.path.read_bytes() == b'[{"a":1}]'


def stored_records(server: FakeServer, tmp_path: Path, export: bytes) -> bytes:
    sources = serve_manifest(server, load_manifest(MANIFEST_DIR), tmp_path / "manual")
    source = sources["lfi-2019-voted"]
    path = f"/api/explore/v2.1/catalog/datasets/{source.access['dataset_id']}/exports/json"
    server.serve(path, body(export, "application/json"))
    return fetcher(server, tmp_path).fetch(source)[0].path.read_bytes()


def test_records_in_another_order_give_the_same_bytes(server: FakeServer, tmp_path: Path) -> None:
    first = b'[{"b": "\\u00e9", "a": 1}, {"a": 2, "b": "x"}]'
    second = b'[{"b": "x", "a": 2}, {"a": 1, "b": "\\u00e9"}]'
    one = stored_records(server, tmp_path / "one", first)
    two = stored_records(server, tmp_path / "two", second)
    assert one == two
    assert sha256_of(one) == sha256_of(two)


def test_a_changed_added_or_removed_record_changes_the_sha256(
    server: FakeServer, tmp_path: Path
) -> None:
    before = stored_records(server, tmp_path / "one", b'[{"a": 1}, {"a": 2}]')
    changed = stored_records(server, tmp_path / "two", b'[{"a": 1}, {"a": 3}]')
    added = stored_records(server, tmp_path / "three", b'[{"a": 1}, {"a": 2}, {"a": 2}]')
    removed = stored_records(server, tmp_path / "four", b'[{"a": 1}]')
    assert len({sha256_of(x) for x in (before, changed, added, removed)}) == 4


def test_records_export_must_be_a_list(server: FakeServer, tmp_path: Path) -> None:
    with pytest.raises(FetchError, match="list of records"):
        stored_records(server, tmp_path, b'{"a": 1}')


def test_attachment_by_title_must_exist(server: FakeServer, tmp_path: Path) -> None:
    sources = serve_manifest(server, load_manifest(MANIFEST_DIR), tmp_path / "manual")
    source = sources["plrg-2024-execution"]
    access = {**source.access, "files": ["No such title.csv"]}
    with pytest.raises(FetchError, match="No such title.csv"):
        fetcher(server, tmp_path).fetch(dataclasses.replace(source, access=access))


def test_refusal_names_the_host_and_stops(server: FakeServer, tmp_path: Path) -> None:
    sources = serve_manifest(server, load_manifest(MANIFEST_DIR), tmp_path / "manual")
    source = sources["ameco-net-lending"]
    server.serve("/ameco-net-lending.zip", body(b"denied", "text/plain", 403))
    with pytest.raises(RefusalError, match="127.0.0.1"):
        fetcher(server, tmp_path).fetch(source)
    assert server.hits["/ameco-net-lending.zip"] == 1
    assert not (tmp_path / "sources.lock.json").exists()


def test_archive_member_missing(server: FakeServer, tmp_path: Path) -> None:
    sources = serve_manifest(server, load_manifest(MANIFEST_DIR), tmp_path / "manual")
    source = sources["ameco-net-lending"]
    server.serve("/ameco-net-lending.zip", body(make_zip("OTHER.TXT", b"x"), "application/zip"))
    with pytest.raises(FetchError, match="AMECO16.TXT"):
        fetcher(server, tmp_path).fetch(source)


def test_manual_file_is_copied_and_checked(server: FakeServer, tmp_path: Path) -> None:
    sources = serve_manifest(server, load_manifest(MANIFEST_DIR), tmp_path / "manual")
    source = sources["stability-programme-france-2016"]
    result = fetcher(server, tmp_path).fetch(source)[0]
    assert result.path == tmp_path / "raw" / source.id / manual_name(source)
    assert result.path.read_bytes() == b"%PDF hand placed"
    assert not server.hits


PINNED = b"%PDF hand placed"


def pinned_manual_source(manual_dir: Path) -> tuple[Source, Path, Path]:
    """Return the manual source pinned to PINNED, its manual path and its raw copy path."""
    source = load_manifest(MANIFEST_DIR)[MANUAL_ID]
    source = dataclasses.replace(source, access={**source.access, "sha256": sha256_of(PINNED)})
    name = manual_name(source)
    return source, manual_dir / name, manual_dir.parent / "raw" / source.id / name


@pytest.mark.parametrize("bad", [b"", b"other bytes"], ids=["empty", "other-sha256"])
def test_refused_manual_file_leaves_no_copy_and_a_fixed_file_is_taken_next_run(
    server: FakeServer, tmp_path: Path, bad: bytes
) -> None:
    source, manual, copy = pinned_manual_source(tmp_path / "manual")
    manual.parent.mkdir()
    manual.write_bytes(bad)
    with pytest.raises(FetchError, match="zero-byte|manifest pins") as error:
        fetcher(server, tmp_path).fetch(source)
    assert str(manual) in str(error.value)
    assert list(copy.parent.glob("*")) == []
    manual.write_bytes(PINNED)
    fetcher(server, tmp_path).fetch(source)
    assert copy.read_bytes() == PINNED


def test_pinned_manual_file_replaces_a_copy_that_fails_the_check(
    server: FakeServer, tmp_path: Path
) -> None:
    source, manual, copy = pinned_manual_source(tmp_path / "manual")
    manual.parent.mkdir()
    manual.write_bytes(PINNED)
    copy.parent.mkdir(parents=True)
    copy.write_bytes(b"file of an earlier sha256")
    fetcher(server, tmp_path).fetch(source)
    assert copy.read_bytes() == PINNED


def test_copy_that_passes_the_check_is_used_without_searching_the_manual_folder(
    server: FakeServer, tmp_path: Path
) -> None:
    source, manual, copy = pinned_manual_source(tmp_path / "manual")
    manual.parent.mkdir()
    manual.symlink_to(tmp_path / "missing.pdf")
    copy.parent.mkdir(parents=True)
    copy.write_bytes(PINNED)
    result = fetcher(server, tmp_path).fetch(source)[0]
    assert result.path == copy
    assert copy.read_bytes() == PINNED


def test_copy_that_fails_the_check_with_no_manual_file_is_named_with_the_step(
    server: FakeServer, tmp_path: Path
) -> None:
    source, _, copy = pinned_manual_source(tmp_path / "manual")
    copy.parent.mkdir(parents=True)
    copy.write_bytes(b"file of an earlier sha256")
    with pytest.raises(FetchError, match="manifest pins") as error:
        fetcher(server, tmp_path).fetch(source)
    assert str(copy) in str(error.value)
    assert f"put the file that the manifest pins in {tmp_path / 'manual'}" in str(error.value)
    assert copy.read_bytes() == b"file of an earlier sha256"


def test_manual_file_that_fails_the_check_is_named_and_the_failing_copy_stays(
    server: FakeServer, tmp_path: Path
) -> None:
    source, manual, copy = pinned_manual_source(tmp_path / "manual")
    manual.parent.mkdir()
    manual.write_bytes(b"other bytes")
    copy.parent.mkdir(parents=True)
    copy.write_bytes(b"file of an earlier sha256")
    with pytest.raises(FetchError, match="manifest pins") as error:
        fetcher(server, tmp_path).fetch(source)
    assert str(manual) in str(error.value)
    assert copy.read_bytes() == b"file of an earlier sha256"


def test_manual_file_missing_says_where_to_put_it(server: FakeServer, tmp_path: Path) -> None:
    source = load_manifest(MANIFEST_DIR)["stability-programme-france-2016"]
    with pytest.raises(FetchError, match="placed by hand is missing") as error:
        fetcher(server, tmp_path).fetch(source)
    message = str(error.value)
    for expected in (
        manual_name(source),
        str(tmp_path / "manual"),
        str(tmp_path / "raw" / source.id),
        source.access["page_url"],
    ):
        assert expected in message


def test_manual_link_at_the_expected_name_is_followed_and_a_broken_one_is_named(
    server: FakeServer, tmp_path: Path
) -> None:
    source = load_manifest(MANIFEST_DIR)["stability-programme-france-2016"]
    name = manual_name(source)
    target = tmp_path / "download.pdf"
    target.write_bytes(b"%PDF hand placed")
    access = {**source.access, "sha256": sha256_of(b"%PDF hand placed")}
    source = dataclasses.replace(source, access=access)
    (tmp_path / "manual").mkdir()
    (tmp_path / "manual" / name).symlink_to(target)
    assert fetcher(server, tmp_path).fetch(source)[0].path.read_bytes() == b"%PDF hand placed"
    target.unlink()
    (tmp_path / "raw" / source.id / name).unlink()
    with pytest.raises(FetchError, match="cannot be read") as error:
        fetcher(server, tmp_path).fetch(source)
    assert str(tmp_path / "manual" / name) in str(error.value)
    assert f"under the name {name}" in str(error.value)


def test_skip_manual_names_the_source_and_keeps_the_lockfile(
    server: FakeServer, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    source = load_manifest(MANIFEST_DIR)[MANUAL_ID]
    skipping = fetcher(server, tmp_path, skip_manual=True)
    assert skipping.fetch(source) == []
    assert MANUAL_ID in caplog.text
    assert MANUAL_ID not in skipping.lock.entries
    assert not (tmp_path / "raw" / MANUAL_ID).exists()


def test_fetch_command_exits_1_with_one_error_for_a_broken_manual_link(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    source = load_manifest(MANIFEST_DIR)["stability-programme-france-2016"]
    link = tmp_path / "manual" / manual_name(source)
    link.parent.mkdir()
    link.symlink_to(tmp_path / "gone.pdf")
    argv = ["fetch", source.id, "--raw-dir", str(tmp_path / "raw")]
    argv += ["--manual-dir", str(link.parent), "--lock", str(tmp_path / "lock.json")]
    assert main(argv) == 1
    assert [r.getMessage() for r in caplog.records if r.levelname == "ERROR"] == [
        f"{source.id}: {link} cannot be read (No such file or directory); "
        f"put the file there under the name {link.name}, or fix the link"
    ]


def unreadable_copy(copy: Path) -> None:
    copy.chmod(0)
    if os.access(copy, os.R_OK):
        pytest.skip("the user can read a file with no permission")


def test_a_downloaded_file_that_cannot_be_read_is_fetched_again_with_a_warning(
    server: FakeServer, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    sources = serve_manifest(server, load_manifest(MANIFEST_DIR), tmp_path / "manual")
    source = sources["lfi-2019-voted"]
    copy = fetcher(server, tmp_path).fetch(source)[0].path
    unreadable_copy(copy)
    assert fetcher(server, tmp_path).fetch(source)[0].origin is Origin.DOWNLOADED
    assert copy.read_bytes() == b'[{"a":1}]'
    assert f"{source.id}: {copy.name} cannot be read (Permission denied)" in caplog.text


@pytest.mark.parametrize("locked", [False, True], ids=["new-source", "copy-in-the-lockfile"])
def test_manual_file_replaces_a_copy_that_cannot_be_read(
    server: FakeServer, tmp_path: Path, locked: bool
) -> None:
    source, manual, copy = pinned_manual_source(tmp_path / "manual")
    manual.parent.mkdir()
    manual.write_bytes(PINNED)
    if locked:
        fetcher(server, tmp_path).fetch(source)
    else:
        copy.parent.mkdir(parents=True)
        copy.write_bytes(PINNED)
    unreadable_copy(copy)
    fetcher(server, tmp_path).fetch(source)
    copy.chmod(0o644)
    assert copy.read_bytes() == PINNED


def test_fetch_command_exits_1_with_one_error_line_for_a_copy_that_cannot_be_read(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    source, _, copy = pinned_manual_source(tmp_path / "manual")
    copy.parent.mkdir(parents=True)
    copy.write_bytes(PINNED)
    unreadable_copy(copy)
    argv = ["fetch", source.id, "--raw-dir", str(tmp_path / "raw")]
    argv += ["--manual-dir", str(tmp_path / "manual"), "--lock", str(tmp_path / "lock.json")]
    try:
        assert main(argv) == 1
    finally:
        copy.chmod(0o644)
    [line] = [r.getMessage() for r in caplog.records if r.levelname == "ERROR"]
    assert line.startswith(f"{source.id}: {copy} cannot be read (Permission denied); put the file")


def hosts_manifest(tmp_path: Path, source_ids: list[str]) -> None:
    """Write a manifest of records sources `source_ids`, each on its own portal `<id>.test`."""
    template = (MANIFEST_DIR / "execution-2010-bg-cp.yaml").read_text()
    folder = tmp_path / "manifest"
    folder.mkdir()
    for source_id in source_ids:
        text = template.replace("id: execution-2010-bg-cp", f"id: {source_id}")
        text = text.replace("portal: data.economie.gouv.fr", f"portal: {source_id}.test")
        text = text.replace("execution-2010-du-budget-general-en-cp", f"dataset-{source_id}")
        (folder / f"{source_id}.yaml").write_text(text)


def run_fetch(
    monkeypatch: pytest.MonkeyPatch, server: FakeServer, tmp_path: Path, *options: str
) -> int:
    """Run `fetch` on `hosts_manifest`; `a-down` is on host 127.0.0.1, the others on localhost."""
    local = server.url.replace("127.0.0.1", "localhost")
    base_urls = {
        "a-down.test": server.url,
        "b-up.test": local,
        "c-refused.test": local,
        "d-after.test": local,
    }
    client = HttpClient(max_attempts=2, backoff=0, sleep=lambda _: None)
    monkeypatch.setattr(
        "core.cli.Fetcher", lambda **kw: Fetcher(**kw, client=client, base_urls=base_urls)
    )
    argv = ["fetch", "--manifest-dir", str(tmp_path / "manifest")]
    argv += ["--raw-dir", str(tmp_path / "raw"), "--lock", str(tmp_path / "lock.json")]
    return main([*argv, *options])


def serve_records(
    server: FakeServer, source_id: str, behaviour: Behaviour | list[Behaviour]
) -> None:
    server.serve(f"/api/explore/v2.1/catalog/datasets/dataset-{source_id}/exports/json", behaviour)


def test_fetch_goes_on_past_a_host_that_does_not_answer_and_exits_3(
    server: FakeServer,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    hosts_manifest(tmp_path, ["a-down", "b-up"])
    listing = tmp_path / "out" / "unavailable.json"
    serve_records(server, "a-down", body(b"[]", "application/json"))
    serve_records(server, "b-up", body(b'[{"a": 1}]', "application/json"))
    assert run_fetch(monkeypatch, server, tmp_path, "--unavailable", str(listing)) == 0
    assert json.loads(listing.read_text()) == {"unavailable": []}
    committed = (tmp_path / "lock.json").read_bytes()
    cached = (tmp_path / "raw" / "a-down" / "records.json").read_bytes()
    assert cached == b"[]"

    url = f"{server.url}/api/explore/v2.1/catalog/datasets/dataset-a-down/exports/json"
    serve_records(server, "a-down", body(b"oops", "text/plain", 503))
    serve_records(server, "b-up", body(b'[{"a": 2}]', "application/json"))
    assert run_fetch(monkeypatch, server, tmp_path, "--force", "--unavailable", str(listing)) == 3
    assert json.loads(listing.read_text()) == {
        "unavailable": [{"host": "127.0.0.1", "source": "a-down", "url": url, "limit": None}]
    }
    assert (tmp_path / "raw" / "a-down" / "records.json").read_bytes() == cached
    lock = json.loads((tmp_path / "lock.json").read_text())["sources"]
    assert lock["a-down"] == json.loads(committed)["sources"]["a-down"]
    assert lock["b-up"]["records"]["sha256"] == sha256_of(b'[{"a":2}]')
    errors = [r.getMessage() for r in caplog.records if r.levelname == "ERROR"]
    assert errors == [
        f"127.0.0.1: gave up after 2 tries (HTTP 503, no Retry-After header): {url} "
        "(source a-down is unavailable)"
    ]


def test_fetch_goes_on_past_a_host_that_limits_the_rate_exits_3_and_lists_its_answer(
    server: FakeServer, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    hosts_manifest(tmp_path, ["a-down", "b-up"])
    listing = tmp_path / "unavailable.json"
    serve_records(server, "a-down", limited("3600"))
    serve_records(server, "b-up", body(b"[]", "application/json"))

    assert run_fetch(monkeypatch, server, tmp_path, "--unavailable", str(listing)) == 3

    [row] = json.loads(listing.read_text())["unavailable"]
    assert row["source"] == "a-down"
    assert row["limit"] == {"status": 429, "retry_after": "3600"}
    assert (tmp_path / "raw" / "b-up" / "records.json").read_bytes() == b"[]"


def test_fetch_with_the_host_up_again_stores_the_source_and_exits_0(
    server: FakeServer, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    hosts_manifest(tmp_path, ["a-down", "b-up"])
    listing = tmp_path / "unavailable.json"
    serve_records(server, "a-down", body(b"oops", "text/plain", 503))
    serve_records(server, "b-up", body(b"[]", "application/json"))
    assert run_fetch(monkeypatch, server, tmp_path, "--unavailable", str(listing)) == 3
    assert not (tmp_path / "raw" / "a-down").exists()
    serve_records(server, "a-down", body(b'[{"a": 1}]', "application/json"))
    assert run_fetch(monkeypatch, server, tmp_path, "--unavailable", str(listing)) == 0
    assert (tmp_path / "raw" / "a-down" / "records.json").read_bytes() == b'[{"a":1}]'
    assert json.loads(listing.read_text()) == {"unavailable": []}


def test_a_refusal_after_an_unavailable_source_exits_with_the_refusal_code_and_writes_no_list(
    server: FakeServer, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    hosts_manifest(tmp_path, ["a-down", "b-up", "c-refused", "d-after"])
    listing = tmp_path / "unavailable.json"
    listing.write_text('{"unavailable": []}')
    serve_records(server, "a-down", body(b"oops", "text/plain", 503))
    serve_records(server, "b-up", body(b"[]", "application/json"))
    serve_records(server, "c-refused", body(b"denied", "text/plain", 403))
    serve_records(server, "d-after", body(b"[]", "application/json"))
    assert (
        run_fetch(monkeypatch, server, tmp_path, "--unavailable", str(listing)) == REFUSAL_EXIT_CODE
    )
    assert (tmp_path / "raw" / "b-up" / "records.json").is_file()
    assert not listing.exists()
    assert not (tmp_path / "raw" / "d-after").exists()
    assert server.hits["/api/explore/v2.1/catalog/datasets/dataset-d-after/exports/json"] == 0


ARCHIVE_TEXT = b"Country;2024\nFRA.1;1\nDEU.1;2\nFRA.2;3\n"


def archive_source(server: FakeServer, series: list[str]) -> Source:
    server.serve("/ameco.zip", body(make_zip("A.TXT", ARCHIVE_TEXT), "application/zip"))
    source = load_manifest(MANIFEST_DIR)["ameco-net-lending"]
    access = {**source.access, "member": "A.TXT", "series": series}
    access["download_url"] = f"{server.url}/ameco.zip"
    return dataclasses.replace(source, access=access)


def locked_series(tmp_path: Path) -> str | None:
    lock = json.loads((tmp_path / "sources.lock.json").read_text(encoding="utf-8"))
    return lock["sources"]["ameco-net-lending"]["A.TXT"].get("series_sha256")


def test_an_archive_file_gets_its_series_checksum_also_from_the_cache_and_after_a_new_series_list(
    server: FakeServer, tmp_path: Path
) -> None:
    source = archive_source(server, ["FRA.1"])
    fetcher(server, tmp_path).fetch(source)
    assert locked_series(tmp_path) == sha256_of(b"Country;2024\nFRA.1;1\n")

    lock = tmp_path / "sources.lock.json"
    text = lock.read_text(encoding="utf-8")
    lock.write_text(
        "\n".join(line for line in text.splitlines() if "series_sha256" not in line) + "\n",
        encoding="utf-8",
    )
    assert locked_series(tmp_path) is None
    fetcher(server, tmp_path).fetch(source)
    assert locked_series(tmp_path) == sha256_of(b"Country;2024\nFRA.1;1\n")

    more = dataclasses.replace(source, access={**source.access, "series": ["FRA.1", "FRA.2"]})
    fetched = fetcher(server, tmp_path).fetch(more)
    assert fetched[0].origin is Origin.CACHED
    assert locked_series(tmp_path) == sha256_of(b"Country;2024\nFRA.1;1\nFRA.2;3\n")


def test_an_archive_file_that_lacks_a_listed_series_gets_no_checksum_and_a_warning(
    server: FakeServer, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    fetcher(server, tmp_path).fetch(archive_source(server, ["FRA.1", "FRA.9"]))

    assert locked_series(tmp_path) is None
    assert "ameco-net-lending" in caplog.text
    assert "FRA.9" in caplog.text


def test_a_file_of_another_kind_gets_no_series_checksum(server: FakeServer, tmp_path: Path) -> None:
    sources = serve_manifest(server, load_manifest(MANIFEST_DIR), tmp_path / "manual")
    fetcher(server, tmp_path).fetch(sources["lfi-2019-voted"])
    entry = json.loads((tmp_path / "sources.lock.json").read_text())["sources"]["lfi-2019-voted"]
    assert "series_sha256" not in entry["records"]


INSEE_PATH = "/series/sdmx/data/DEMO?lastNObservations=1"


def insee_answer(identifier: str, value: str = "100") -> bytes:
    return (
        '<?xml version="1.0"?><message:S xmlns:message="urn:m"><message:Header>'
        f"<message:ID>DEMO_{identifier}</message:ID><message:Prepared>t{identifier}"
        f'</message:Prepared></message:Header><Obs OBS_VALUE="{value}"/></message:S>'
    ).encode()


def url_file_source(server: FakeServer, **access: object) -> Source:
    base = load_manifest(MANIFEST_DIR)["ameco-net-lending"]
    return dataclasses.replace(
        base,
        id="demo-url-file",
        access={
            "kind": "url_file",
            "download_url": f"{server.url}{INSEE_PATH}",
            "file_name": "demo.xml",
            "page_url": "https://www.insee.fr/fr/statistiques/serie/001",
            **access,
        },
    )


def test_fetch_stores_a_url_file_under_its_key_and_pins_it(
    server: FakeServer, tmp_path: Path
) -> None:
    server.serve(INSEE_PATH, body(insee_answer("1"), "application/xml"))
    source = url_file_source(server)
    assert file_keys(source) == ("demo.xml",)
    [item] = fetcher(server, tmp_path).fetch(source)
    assert item.path == tmp_path / "raw" / "demo-url-file" / "demo.xml"
    assert item.path.read_bytes() == insee_answer("1")
    assert item.sha256 == sha256_of(insee_answer("1"))
    lock = json.loads((tmp_path / "sources.lock.json").read_text())
    assert lock["sources"]["demo-url-file"]["demo.xml"]["sha256"] == item.sha256


def test_canonical_form_pins_the_same_checksum_for_two_answers_that_differ_in_the_time(
    server: FakeServer, tmp_path: Path
) -> None:
    source = url_file_source(server, canonical="insee_sdmx")
    server.serve(INSEE_PATH, body(insee_answer("1"), "application/xml"))
    [first] = fetcher(server, tmp_path).fetch(source)
    server.serve(INSEE_PATH, body(insee_answer("2"), "application/xml"))
    [second] = fetcher(server, tmp_path, force=True).fetch(source)
    assert second.origin is Origin.DOWNLOADED
    assert second.sha256 == first.sha256


def test_url_file_that_is_not_xml_stops_fetch_with_the_host_and_the_url(
    server: FakeServer, tmp_path: Path
) -> None:
    server.serve(INSEE_PATH, body(b"a;b\n1;2\n"))
    source = url_file_source(server, canonical="insee_sdmx")
    with pytest.raises(
        FetchError,
        match=r"^127\.0\.0\.1: the answer is not readable XML: .*: http://127\.0\.0\.1:\d+/series/sdmx/data/DEMO",
    ):
        fetcher(server, tmp_path).fetch(source)
    assert not (tmp_path / "sources.lock.json").exists()


@pytest.mark.parametrize(
    "download_url",
    ["https://example.org/doc.pdf?filename=../x", "https://example.org/files/..%2Fx"],
    ids=["filename form", "decoded path form"],
)
def test_manual_name_that_is_a_path_is_refused_before_any_file_is_touched(
    server: FakeServer, tmp_path: Path, download_url: str
) -> None:
    source = load_manifest(MANIFEST_DIR)[MANUAL_ID]
    source = dataclasses.replace(source, access={**source.access, "download_url": download_url})
    with pytest.raises(ManifestError, match=rf"source {MANUAL_ID}.*'\.\./x'"):
        fetcher(server, tmp_path).fetch(source)
    assert not (tmp_path / "raw").exists()


def test_fetch_summary_counts_downloaded_copied_and_cached_files_each_once(
    server: FakeServer, tmp_path: Path
) -> None:
    sources = serve_manifest(server, load_manifest(MANIFEST_DIR), tmp_path / "manual")
    by_kind: dict[str, list[Source]] = {}
    for source in sources.values():
        by_kind.setdefault(source.access["kind"], []).append(source)
    cached = by_kind["records"][:2]
    downloaded, manual = by_kind["data_gouv"][0], by_kind["manual"][0]
    for source in cached:
        fetcher(server, tmp_path).fetch(source)
    files = fetcher(server, tmp_path).fetch_all([*cached, downloaded, manual])
    counts = (
        len(file_keys(downloaded)),
        len(file_keys(manual)),
        sum(len(file_keys(source)) for source in cached),
    )
    assert len(set(counts)) == 3, "each group needs its own count, so a swap of two groups fails"
    expected = (
        f"{len(files)} files, {counts[0]} downloaded, "
        f"{counts[1]} copied from the manual folder, {counts[2]} already in the cache"
    )
    assert fetch_summary(files) == expected
