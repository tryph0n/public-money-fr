import dataclasses
import datetime
import inspect
from collections.abc import Sequence
from pathlib import Path

import httpx2
import pandas as pd
import pandera.pandas as pa
import pyarrow.parquet as pq
import pytest
from huggingface_hub import CommitInfo, CommitOperationAdd, GitRefInfo, GitRefs

from core.cli import main
from core.publish import publisher
from core.publish.card_check import CardRejectedError, check_card
from core.publish.dataset_text import DATASET_TEXTS
from core.publish.versions import load_entries
from core.sources.manifest import Source, load_manifest
from core.tables.build import Builder
from core.tables.writer import read_metadata, write_table
from tests.conftest import accept_check, refuse_check, refuse_hub_client
from tests.publish_support import AMECO, COMMIT, DAY, LOCK, NOTE, write_macro
from tests.test_tables import good_frames

pytestmark = pytest.mark.usefixtures("test_tables_text")

OTHER_COMMIT = "fedcba9876543210fedcba9876543210fedcba98"
CRPA = "stability-programme-france-2016"
LFI = "lfi-2019-voted"


def write_commitments(path: Path) -> Path:
    frame = good_frames()["fiscal_commitments"].assign(source_id=CRPA)
    write_table(frame, "fiscal_commitments", path, [CRPA], build_date=DAY, commit=COMMIT)
    return path


@pytest.fixture
def manifest() -> dict[str, Source]:
    return load_manifest()


class FakeApi:
    """Returns stored values and records the calls."""

    def __init__(self, directory: Path, files: dict[str, bytes]) -> None:
        self.directory = directory
        self.files = files
        self.commits: list[tuple[list[str], str]] = []
        self.calls: list[str] = []
        #: Commit that the branch main points to; none until the first commit.
        self.head: str | None = None
        #: Commit of each tag, by name.
        self.tags: dict[str, str] = {}
        self.refs_error: Exception | None = None
        self.commit_error: Exception | None = None
        #: Another commit lands on main right after each upload, as a second writer would do.
        self.other_commit_after_upload = False
        self.tag_error: Exception | None = None

    def create_repo(self, repo_id: str, *, repo_type: str, exist_ok: bool) -> object:
        self.calls.append("create_repo")
        return None

    def list_repo_files(self, repo_id: str, *, repo_type: str) -> list[str]:
        return sorted(self.files)

    def hf_hub_download(self, repo_id: str, filename: str, *, repo_type: str) -> str:
        path = self.directory / "stored"
        path.write_bytes(self.files[filename])
        return str(path)

    def create_commit(
        self,
        repo_id: str,
        operations: Sequence[CommitOperationAdd],
        *,
        commit_message: str,
        repo_type: str,
    ) -> CommitInfo:
        self.calls.append("create_commit")
        if self.commit_error:
            raise self.commit_error
        self.commits.append(([operation.path_in_repo for operation in operations], commit_message))
        for operation in operations:
            self.files[operation.path_in_repo] = operation.path_or_fileobj
        oid = f"commit-{len(self.commits)}"
        self.head = "other-commit" if self.other_commit_after_upload else oid
        return CommitInfo(
            commit_url=f"https://huggingface.co/datasets/{repo_id}/commit/{oid}",
            commit_message=commit_message,
            commit_description="",
            oid=oid,
        )

    def list_repo_refs(self, repo_id: str, *, repo_type: str) -> GitRefs:
        if self.refs_error:
            raise self.refs_error
        branches = [GitRefInfo("main", "refs/heads/main", self.head)] if self.head else []
        tags = [GitRefInfo(name, f"refs/tags/{name}", oid) for name, oid in self.tags.items()]
        return GitRefs(branches=branches, converts=[], tags=tags)

    def create_tag(self, repo_id: str, *, tag: str, revision: str, repo_type: str) -> None:
        self.calls.append("create_tag")
        if self.tag_error:
            raise self.tag_error
        assert tag not in self.tags, "a tag is never created again"
        self.tags[tag] = revision


def unused(files: object, sources: object) -> pd.DataFrame:
    raise AssertionError("publish does not build")


def run_cli(
    tmp_path: Path,
    paths: Sequence[Path],
    *extra: str,
    builders: Sequence[Builder] = (Builder("macro_fr", "core", (AMECO,), unused),),
) -> int:
    """Run `publish core` on a build folder that holds copies of the given table files.

    Each copy is named after its table, as `build` names it, so that `validate` reads it.
    """
    folder = tmp_path / "build" / "core"
    folder.mkdir(parents=True, exist_ok=True)
    for path in paths:
        (folder / f"{read_metadata(path).table}.parquet").write_bytes(path.read_bytes())
    return main(["publish", "core", "--build-dir", str(tmp_path / "build"), *extra], list(builders))


def upload_of(tmp_path: Path, manifest: dict[str, Source], *names: str) -> publisher.Upload:
    paths = [write_macro(tmp_path / "a.parquet")]
    if "commitments" in names:
        paths.append(write_commitments(tmp_path / "b.parquet"))
    return publisher.prepare("core", paths, manifest)


def test_rebuild_with_other_dates_and_commit_gives_the_same_hash(
    tmp_path: Path, manifest: dict[str, Source]
) -> None:
    first = write_macro(tmp_path / "a.parquet", build_date=DAY, commit=COMMIT)
    again = write_macro(
        tmp_path / "b.parquet", build_date=datetime.date(2026, 11, 2), commit=OTHER_COMMIT
    )
    one = publisher.prepare("core", [first], manifest)
    two = publisher.prepare("core", [again], manifest)
    assert one.content_hash == two.content_hash
    assert one.files["README.md"] != two.files["README.md"]


def test_changed_rows_change_the_hash(tmp_path: Path, manifest: dict[str, Source]) -> None:
    first = publisher.prepare("core", [write_macro(tmp_path / "a.parquet")], manifest)
    changed = publisher.prepare("core", [write_macro(tmp_path / "b.parquet", value=3.0)], manifest)
    assert first.content_hash != changed.content_hash


def test_changed_card_text_changes_the_hash(
    tmp_path: Path, manifest: dict[str, Source], monkeypatch: pytest.MonkeyPatch
) -> None:
    path = write_macro(tmp_path / "a.parquet")
    noted = write_macro(tmp_path / "b.parquet", note="Kept one series only.")
    base = publisher.prepare("core", [path], manifest).content_hash
    assert publisher.prepare("core", [noted], manifest).content_hash != base
    source = manifest[AMECO]
    assert source.last_update is not None
    later = dataclasses.replace(
        source,
        last_update=dataclasses.replace(source.last_update, date=datetime.date(2026, 11, 25)),
    )
    dated = publisher.prepare("core", [path], {**manifest, AMECO: later}).content_hash
    assert dated != base
    monkeypatch.setitem(
        DATASET_TEXTS,
        "core",
        dataclasses.replace(DATASET_TEXTS["core"], summary="Another summary."),
    )
    retold = publisher.prepare("core", [path], manifest)
    assert retold.content_hash != base
    assert b"\nAnother summary.\n" in retold.files["README.md"]


def test_the_published_card_gives_the_version_of_the_file_of_versions(
    tmp_path: Path, manifest: dict[str, Source]
) -> None:
    upload = publisher.prepare("core", [write_macro(tmp_path / "a.parquet")], manifest)

    card = upload.files["README.md"].decode()

    version = load_entries("core")[-1].version
    assert f"\nVersion: {version} (" in card
    assert "\n## Versions\n" in card


def test_row_groups_do_not_change_the_content_hash(
    tmp_path: Path, manifest: dict[str, Source]
) -> None:
    path = write_macro(tmp_path / "a.parquet")
    split = tmp_path / "b.parquet"
    pq.write_table(pq.read_table(path), split, row_group_size=1)
    assert pq.ParquetFile(split).num_row_groups == 2
    first = publisher.prepare("core", [path], manifest)
    second = publisher.prepare("core", [split], manifest)
    assert first.content_hash == second.content_hash


def test_plan_adds_every_file_and_counts_the_tables(
    tmp_path: Path, manifest: dict[str, Source]
) -> None:
    upload = upload_of(tmp_path, manifest, "commitments")
    plan = publisher.plan_commit([], None, upload)
    assert plan is not None
    assert all(isinstance(operation, CommitOperationAdd) for operation in plan.operations)
    assert [operation.path_in_repo for operation in plan.operations] == sorted(upload.files)
    assert plan.message == "data: publish 2 tables"
    one = publisher.plan_commit([], None, upload_of(tmp_path, manifest))
    assert one is not None
    assert one.message == "data: publish 1 table"


def test_plan_is_none_when_the_stored_hash_is_the_new_hash(
    tmp_path: Path, manifest: dict[str, Source]
) -> None:
    upload = upload_of(tmp_path, manifest)
    present = ["README.md", "content.sha256", "data/macro_fr.parquet"]
    assert publisher.plan_commit(present, upload.content_hash, upload) is None
    assert publisher.plan_commit(present, "0" * 64, upload) is not None


def test_plan_adds_a_missing_file_even_when_the_stored_hash_matches(
    tmp_path: Path, manifest: dict[str, Source]
) -> None:
    upload = upload_of(tmp_path, manifest)
    present = ["README.md", "content.sha256"]
    plan = publisher.plan_commit(present, upload.content_hash, upload)
    assert plan is not None
    assert "data/macro_fr.parquet" in {operation.path_in_repo for operation in plan.operations}


def test_plan_refuses_a_table_file_that_the_upload_does_not_hold(
    tmp_path: Path, manifest: dict[str, Source]
) -> None:
    upload = upload_of(tmp_path, manifest)
    present = ["data/old_b.parquet", "data/macro_fr.parquet", "data/old_a.parquet"]
    with pytest.raises(publisher.PublishError) as error:
        publisher.plan_commit(present, None, upload)
    assert "data/old_a.parquet, data/old_b.parquet" in str(error.value)
    assert "macro_fr" not in str(error.value)


def test_plan_refuses_even_when_the_stored_hash_is_the_new_hash(
    tmp_path: Path, manifest: dict[str, Source]
) -> None:
    upload = upload_of(tmp_path, manifest)
    with pytest.raises(publisher.PublishError):
        publisher.plan_commit(["data/old.parquet"], upload.content_hash, upload)


def test_plan_keeps_the_other_files_without_blocking(
    tmp_path: Path, manifest: dict[str, Source]
) -> None:
    upload = upload_of(tmp_path, manifest)
    present = [
        ".gitattributes",
        "notes.parquet",
        "extra/x.parquet",
        "data/notes.txt",
        "data/sub/y.parquet",
    ]
    plan = publisher.plan_commit(present, None, upload)
    assert plan is not None
    assert {operation.path_in_repo for operation in plan.operations} == set(upload.files)


def test_publish_commits_the_plan_through_the_client(
    tmp_path: Path, manifest: dict[str, Source]
) -> None:
    api = FakeApi(tmp_path, {".gitattributes": b""})
    upload = upload_of(tmp_path, manifest)
    assert publisher.publish(api, upload, accept_check)
    assert api.commits == [(sorted(upload.files), "data: publish 1 table")]


def test_publish_twice_commits_once_and_uploads_again_a_deleted_file(
    tmp_path: Path, manifest: dict[str, Source]
) -> None:
    api = FakeApi(tmp_path, {})
    upload = upload_of(tmp_path, manifest)
    assert publisher.publish(api, upload, accept_check)
    assert not publisher.publish(api, upload, accept_check)
    assert len(api.commits) == 1
    del api.files["data/macro_fr.parquet"]
    assert publisher.publish(api, upload, accept_check)
    assert len(api.commits) == 2
    assert api.files == dict(upload.files)


def test_publish_stops_before_any_commit_when_a_table_would_be_dropped(
    tmp_path: Path, manifest: dict[str, Source]
) -> None:
    api = FakeApi(tmp_path, {"data/old.parquet": b"x"})
    with pytest.raises(publisher.PublishError, match=r"data/old\.parquet"):
        publisher.publish(api, upload_of(tmp_path, manifest), accept_check)
    assert api.commits == []
    assert api.tags == {}


def test_publish_tags_the_commit_of_the_upload_with_the_version_of_the_card(
    tmp_path: Path, manifest: dict[str, Source]
) -> None:
    api = FakeApi(tmp_path, {})
    upload = upload_of(tmp_path, manifest)
    version = load_entries("core")[-1].version
    assert upload.version == version
    assert publisher.publish(api, upload, accept_check)
    assert api.tags == {f"v{version}": "commit-1"}


def test_the_tag_goes_on_the_commit_of_the_upload_when_another_commit_comes_after_it(
    tmp_path: Path, manifest: dict[str, Source]
) -> None:
    api = FakeApi(tmp_path, {})
    api.other_commit_after_upload = True
    upload = dataclasses.replace(upload_of(tmp_path, manifest), version="0.9.0")
    assert publisher.publish(api, upload, accept_check)
    assert api.head == "other-commit"
    assert api.tags == {"v0.9.0": "commit-1"}


def test_a_failed_upload_creates_no_tag(tmp_path: Path, manifest: dict[str, Source]) -> None:
    api = FakeApi(tmp_path, {})
    api.commit_error = httpx2.ConnectError("no route")
    with pytest.raises(httpx2.ConnectError):
        publisher.publish(api, upload_of(tmp_path, manifest), accept_check)
    assert api.tags == {}
    assert "create_tag" not in api.calls


def test_publish_does_not_move_a_tag_that_exists_also_when_the_data_changed(
    tmp_path: Path, manifest: dict[str, Source]
) -> None:
    api = FakeApi(tmp_path, {})
    first = upload_of(tmp_path, manifest)
    publisher.publish(api, first, accept_check)
    tags = dict(api.tags)
    changed = dataclasses.replace(first, content_hash="0" * 64)
    assert publisher.publish(api, changed, accept_check)
    assert len(api.commits) == 2
    assert api.tags == tags
    assert api.calls.count("create_tag") == 1


@pytest.mark.parametrize(
    ("failing", "error"),
    [
        ("refs_error", httpx2.ConnectError("no route")),
        ("tag_error", httpx2.ConnectError("no route")),
        ("refs_error", ValueError("no route")),
    ],
    ids=["tags unreadable", "tag refused", "answer that is not JSON"],
)
def test_a_failed_tag_raises_after_the_upload_and_the_next_run_with_no_change_creates_it(
    tmp_path: Path, manifest: dict[str, Source], failing: str, error: Exception
) -> None:
    api = FakeApi(tmp_path, {})
    upload = dataclasses.replace(upload_of(tmp_path, manifest), version="0.9.0")
    setattr(api, failing, error)
    with pytest.raises(publisher.TagError, match=r"public-money-core.*v0\.9\.0.*no route"):
        publisher.publish(api, upload, accept_check)
    assert len(api.commits) == 1
    assert api.tags == {}
    setattr(api, failing, None)
    assert not publisher.publish(api, upload, accept_check)
    assert len(api.commits) == 1
    assert api.tags == {"v0.9.0": "commit-1"}


def test_a_dataset_with_no_version_is_uploaded_and_gets_no_tag(
    tmp_path: Path, manifest: dict[str, Source]
) -> None:
    api = FakeApi(tmp_path, {})
    upload = dataclasses.replace(upload_of(tmp_path, manifest), version=None)
    api.refs_error = httpx2.ConnectError("never read")
    assert publisher.publish(api, upload, accept_check)
    assert api.tags == {}


def test_dry_run_prints_files_and_card_and_makes_no_network_call(
    tmp_path: Path,
    manifest: dict[str, Source],
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("HF_TOKEN", raising=False)
    monkeypatch.setattr(publisher, "HfApi", refuse_hub_client)
    monkeypatch.setattr(publisher, "check_card", refuse_check)
    path = write_macro(tmp_path / "a.parquet")
    upload = publisher.prepare("core", [path], manifest)
    assert run_cli(tmp_path, [path], "--dry-run") == 0
    out = capsys.readouterr().out
    assert out.startswith("dry run: would upload to sam-bot/public-money-core")
    assert upload.content_hash in out
    version = load_entries("core")[-1].version
    assert f"version {version}: would create the tag v{version} if the dataset has none" in out
    for name, data in upload.files.items():
        assert f"  {name} ({len(data)} bytes)" in out
    assert upload.files["README.md"].decode() in out
    assert "delete" not in out.split("README.md:")[0]


def test_real_run_without_token_builds_no_client(
    tmp_path: Path, manifest: dict[str, Source], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("HF_TOKEN", raising=False)
    monkeypatch.setattr(publisher, "HfApi", refuse_hub_client)
    path = write_macro(tmp_path / "a.parquet")
    assert publisher.run("core", [path], manifest, LOCK, dry_run=False) == 1


def test_a_project_table_is_published_next_to_a_shared_table(
    tmp_path: Path,
    manifest: dict[str, Source],
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    schema = pa.DataFrameSchema(
        {
            "year": pa.Column("int16", description="Year."),
            "source_id": pa.Column("string", description="Source id."),
        },
        strict=True,
        name="mart_example",
    )
    frame = pd.DataFrame({"year": pd.array([2020], dtype="int16"), "source_id": [AMECO]})
    mart = tmp_path / "mart.parquet"
    write_table(
        frame,
        "mart_example",
        mart,
        [AMECO],
        changes={AMECO: NOTE},
        schema=schema,
        key=("year",),
        build_date=DAY,
        commit=COMMIT,
    )
    macro = write_macro(tmp_path / "macro.parquet")
    upload = publisher.prepare("core", [mart, macro], manifest)
    assert "data/mart_example.parquet" in upload.files
    assert "data/macro_fr.parquet" in upload.files
    monkeypatch.delenv("HF_TOKEN", raising=False)
    builders = [
        Builder("macro_fr", "core", (AMECO,), unused),
        Builder("mart_example", "core", (AMECO,), unused, schema=schema, key=("year",)),
    ]
    assert run_cli(tmp_path, [mart, macro], "--dry-run", builders=builders) == 0
    assert "  data/mart_example.parquet (" in capsys.readouterr().out


@pytest.mark.usefixtures("hub_check_accepts")
def test_a_network_error_is_not_wrapped(
    tmp_path: Path, manifest: dict[str, Source], monkeypatch: pytest.MonkeyPatch
) -> None:
    class Unreachable:
        def create_repo(self, *args: object, **kwargs: object) -> object:
            raise ConnectionError("no route")

    monkeypatch.setenv("HF_TOKEN", "test-value")
    monkeypatch.setattr(publisher, "HfApi", Unreachable)
    path = write_macro(tmp_path / "a.parquet")
    with pytest.raises(ConnectionError, match="no route"):
        run_cli(tmp_path, [path])


def test_missing_file_is_refused_with_its_path(tmp_path: Path, manifest: dict[str, Source]) -> None:
    missing = tmp_path / "none.parquet"
    with pytest.raises(publisher.PublishError, match=r"no such file: .*none\.parquet"):
        publisher.prepare("core", [missing], manifest)


def test_unknown_dataset_and_duplicate_tables_are_refused(
    tmp_path: Path, manifest: dict[str, Source]
) -> None:
    path = write_macro(tmp_path / "a.parquet")
    with pytest.raises(publisher.PublishError, match="unknown dataset"):
        publisher.prepare("other", [path], manifest)
    with pytest.raises(publisher.PublishError, match="same table"):
        publisher.prepare("core", [path, path], manifest)


def test_publish_sends_the_exact_card_to_the_check_before_any_write_call(
    tmp_path: Path, manifest: dict[str, Source]
) -> None:
    api = FakeApi(tmp_path, {})
    upload = upload_of(tmp_path, manifest)
    sent: list[tuple[str, str]] = []

    def record(repo_id: str, content: str) -> None:
        api.calls.append("check")
        sent.append((repo_id, content))

    assert publisher.publish(api, upload, record)
    assert sent == [("sam-bot/public-money-core", upload.files["README.md"].decode())]
    assert api.calls == ["check", "create_repo", "create_commit", "create_tag"]


def test_the_fake_of_the_check_keeps_the_signature_of_the_real_one() -> None:
    assert inspect.signature(accept_check) == inspect.signature(check_card)
    assert inspect.signature(refuse_check) == inspect.signature(check_card)


def test_a_rejected_card_logs_an_error_exits_2_and_makes_no_write_call(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    api = FakeApi(tmp_path, {})

    def reject(repo_id: str, content: str) -> None:
        raise CardRejectedError(f"{repo_id}: the Hub rejects the card: bad key")

    monkeypatch.setenv("HF_TOKEN", "test-value")
    monkeypatch.setattr(publisher, "HfApi", lambda: api)
    monkeypatch.setattr(publisher, "check_card", reject)
    path = write_macro(tmp_path / "a.parquet")
    assert run_cli(tmp_path, [path]) == 2
    assert [(r.levelname, r.getMessage()) for r in caplog.records if r.levelname == "ERROR"] == [
        ("ERROR", "sam-bot/public-money-core: the Hub rejects the card: bad key")
    ]
    assert api.calls == []


def test_a_failed_tag_exits_1_names_the_dataset_and_the_tag_and_goes_on_with_the_next_dataset(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    published: list[str] = []

    def fake_run(dataset: str, *args: object, **kwargs: object) -> int:
        published.append(dataset)
        if dataset == "core":
            raise publisher.TagError(
                "the data of sam-bot/public-money-core is published, but its tag v0.9.0 "
                "was not created: no route"
            )
        return 0

    monkeypatch.setattr("core.cli.run", fake_run)
    builders = [
        Builder("macro_fr", "core", (AMECO,), unused),
        Builder("debt", "finance", (AMECO,), unused),
    ]
    monkeypatch.setattr("core.cli.validate_build", lambda *args: [])
    code = main(["publish", "core", "finance", "--build-dir", str(tmp_path)], builders)
    assert code == 1
    assert published == ["core", "finance"]
    assert [r.getMessage() for r in caplog.records if r.levelname == "ERROR"] == [
        "the data of sam-bot/public-money-core is published, but its tag v0.9.0 "
        "was not created: no route"
    ]


def test_a_network_error_of_the_check_is_not_caught_and_no_write_call_is_made(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    api = FakeApi(tmp_path, {})

    def unreachable(repo_id: str, content: str) -> None:
        raise ConnectionError("no route")

    monkeypatch.setenv("HF_TOKEN", "test-value")
    monkeypatch.setattr(publisher, "HfApi", lambda: api)
    monkeypatch.setattr(publisher, "check_card", unreachable)
    path = write_macro(tmp_path / "a.parquet")
    with pytest.raises(ConnectionError, match="no route"):
        run_cli(tmp_path, [path])
    assert api.calls == []
