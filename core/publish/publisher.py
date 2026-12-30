"""Publish tables to the Hugging Face dataset of their project.

Each table is uploaded as Parquet with a dataset card generated from the manifest. A content
hash of the data and the card, stored in the dataset, lets a second publish of the same
content do nothing, so it creates no commit. The hash describes the upload, not the dataset, so
a file of the upload that the dataset lacks is uploaded again even when the hash matches.

A publish never deletes a file. If the dataset holds a table file that the publish does not
hold, the publish stops before any upload, so a run that builds one table fewer cannot remove
a table that a reader of the dataset uses. Other files that the publish does not hold stay
as they are.

After the upload, the publish tags the commit of the upload `v<version>`, with the version that
the card gives, unless the dataset already has that tag. When the content did not change, it tags
the last commit of the dataset, which holds the same version. It never moves, creates again or
deletes a tag. A tag that cannot be read or created raises `TagError`: the data is published and
only the tag is missing, and the next run creates it.

A dry run makes no network call: it prints the files, the version and the card that a publish
would send. It does not read the dataset, so it shows neither a refusal, an unchanged hash nor
a missing tag.

A real publish first sends the text of the card to the YAML check of the Hub (`card_check`),
before any write call. A rejection raises `CardRejectedError`; the dry run makes no check.

The token is read by `huggingface_hub` from the `HF_TOKEN` environment variable. This module
never receives it as an argument and never logs it. A network or Hub error is not caught, except
the one of the tag: it ends the command with the library's own error.
"""

import hashlib
import io
import logging
import os
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath
from typing import Protocol

import httpx2
import pyarrow as pa
import pyarrow.parquet as pq
from huggingface_hub import CommitInfo, CommitOperationAdd, GitRefs, HfApi

from core.fetch.lockfile import Lockfile
from core.publish import hub
from core.publish.card import build_card
from core.publish.card_check import check_card
from core.publish.dataset_text import DATASET_TEXTS, with_versions
from core.publish.errors import PublishStop
from core.publish.freshness import check_last_update
from core.publish.hf_check import CARD_PATH
from core.publish.hub import DATASET_NAMES, TABLE_DIR, table_file
from core.sources.manifest import Source
from core.tables.writer import TableError, read_metadata

logger = logging.getLogger(__name__)

HASH_PATH = "content.sha256"


class PublishError(PublishStop):
    """The files to publish cannot go in the dataset."""


#: What a call of the Hub raises for a refusal or an answer that is not JSON; each call of the
#: tag step is wrapped alone, so that a `ValueError` of this code is not taken for one.
HUB_ERRORS = (httpx2.HTTPError, ValueError)


class TagError(Exception):
    """The data of a dataset is published, but its tag could not be read or created.

    This is not a `PublishStop`: it comes after the upload, so the data is on the Hub and only
    the tag is missing. The command logs `ERROR <message>`, exits with code 1 and goes on with
    the next dataset; the next run that publishes the same version creates the tag.
    """


class HubApi(Protocol):
    """The part of `huggingface_hub.HfApi` that the publisher uses."""

    def create_repo(self, repo_id: str, *, repo_type: str, exist_ok: bool) -> object: ...

    def list_repo_files(self, repo_id: str, *, repo_type: str) -> list[str]: ...

    def hf_hub_download(self, repo_id: str, filename: str, *, repo_type: str) -> str: ...

    def create_commit(
        self,
        repo_id: str,
        operations: Sequence[CommitOperationAdd],
        *,
        commit_message: str,
        repo_type: str,
    ) -> CommitInfo: ...

    def list_repo_refs(self, repo_id: str, *, repo_type: str) -> GitRefs: ...

    def create_tag(self, repo_id: str, *, tag: str, revision: str, repo_type: str) -> None: ...


@dataclass(frozen=True)
class Upload:
    """What a publish sends to one dataset."""

    repo_id: str
    #: Bytes of each file, by path in the dataset.
    files: Mapping[str, bytes]
    content_hash: str
    tables: int
    #: Ids of the sources that the tables use.
    source_ids: tuple[str, ...]
    #: Version that the card gives; none for a dataset with no text, so no tag.
    version: str | None = None


def repo_id_of(dataset: str) -> str:
    """Return the repository identifier of a dataset.

    Args:
        dataset: One of the dataset names: core, finance, security or election.

    Returns:
        For example `sam-bot/public-money-core`.

    Raises:
        PublishError: If the name is not one of the four.
    """
    if dataset not in DATASET_NAMES:
        raise PublishError(f"unknown dataset {dataset!r}; known: {', '.join(DATASET_NAMES)}")
    return hub.repo_id(dataset)


def _count(number: int, noun: str) -> str:
    return f"{number} {noun}" + ("" if number == 1 else "s")


def _data_hash(path: Path) -> str:
    """Hash the rows and the schema of a Parquet file, not its metadata or its row groups."""
    table = pq.read_table(path).replace_schema_metadata(None).combine_chunks()
    sink = io.BytesIO()
    with pa.ipc.new_stream(sink, table.schema) as writer:
        writer.write_table(table)
    return hashlib.sha256(sink.getvalue()).hexdigest()


def prepare(dataset: str, paths: Sequence[Path], manifest: Mapping[str, Source]) -> Upload:
    """Build the files of a publish: the Parquet tables, the card and the content hash.

    The content hash covers the rows of each table and the card without the build dates and
    commits, so a rebuild that changes nothing but those gives the same hash.

    Args:
        dataset: Name of the dataset.
        paths: Parquet files written by `write_table`.
        manifest: The sources by id.

    Returns:
        The upload.

    Raises:
        PublishError: If the dataset is unknown, no file is given, a file does not exist, a
            file is not a Parquet file written by `write_table` (the message is the one of the
            `TableError` of the reader), or two files hold the same table.
        CardError: If `build_card` refuses the tables or the dataset text (see its Raises).
        VersionsFileError: If the file of versions of the dataset cannot be read, is missing or
            holds no version.
    """
    repo_id = repo_id_of(dataset)
    if not paths:
        raise PublishError("no table to publish")
    missing = [str(path) for path in paths if not path.is_file()]
    if missing:
        raise PublishError(f"no such file: {', '.join(missing)}")
    try:
        metadata = [read_metadata(path) for path in paths]
    except TableError as error:
        raise PublishError(str(error)) from error
    names = sorted(item.table for item in metadata)
    if len(set(names)) != len(names):
        raise PublishError(f"two files hold the same table: {', '.join(names)}")
    text = DATASET_TEXTS.get(dataset)
    if text is not None:
        text = with_versions(text, dataset)
    digest = hashlib.sha256()
    stable = [replace(item, build_date="", commit="") for item in metadata]
    digest.update(build_card(repo_id, stable, manifest, text).encode())
    for item, path in sorted(zip(metadata, paths, strict=True), key=lambda pair: pair[0].table):
        digest.update(f"{item.table}:{_data_hash(path)}\n".encode())
    content_hash = digest.hexdigest()
    files = {
        table_file(item.table): path.read_bytes()
        for item, path in zip(metadata, paths, strict=True)
    }
    files[CARD_PATH] = build_card(repo_id, metadata, manifest, text).encode()
    files[HASH_PATH] = (content_hash + "\n").encode()
    source_ids = tuple(sorted({i for item in metadata for i in item.source_ids}))
    return Upload(
        repo_id=repo_id,
        files=files,
        content_hash=content_hash,
        tables=len(paths),
        source_ids=source_ids,
        version=text.version if text else None,
    )


def describe(upload: Upload) -> str:
    """Describe an upload for a dry run.

    Args:
        upload: What a publish would send.

    Returns:
        One line for the dataset, one line for each file with its size, then the card.
    """
    lines = [f"dry run: would upload to {upload.repo_id} (content hash {upload.content_hash})"]
    if upload.version:
        lines.append(
            f"  version {upload.version}: would create the tag {hub.tag_of(upload.version)} "
            "if the dataset has none"
        )
    lines.extend(f"  {path} ({len(data)} bytes)" for path, data in sorted(upload.files.items()))
    lines.extend(["", f"{CARD_PATH}:", upload.files[CARD_PATH].decode()])
    return "\n".join(lines)


@dataclass(frozen=True)
class CommitPlan:
    """The commit of a publish."""

    operations: Sequence[CommitOperationAdd]
    message: str


def plan_commit(
    present_files: Sequence[str], stored_hash: str | None, upload: Upload
) -> CommitPlan | None:
    """Decide what a publish commits.

    Args:
        present_files: The files that the dataset holds now.
        stored_hash: The content hash stored in the dataset, or None if it holds none.
        upload: What the publish sends.

    Returns:
        The commit, or None if the stored hash equals the hash of the upload and the dataset
        holds every file of the upload.

    Raises:
        PublishError: If the dataset holds a table file that the upload does not hold.
    """
    missing = sorted(
        path
        for path in present_files
        if path.endswith(".parquet")
        and PurePosixPath(path).parent == PurePosixPath(TABLE_DIR)
        and path not in upload.files
    )
    if missing:
        raise PublishError(
            f"{upload.repo_id} holds table files that this publish does not hold, so it would "
            f"drop them from the dataset: {', '.join(missing)}. Nothing was uploaded."
        )
    if stored_hash == upload.content_hash and set(upload.files) <= set(present_files):
        return None
    operations = [
        CommitOperationAdd(path_in_repo=path, path_or_fileobj=data)
        for path, data in sorted(upload.files.items())
    ]
    return CommitPlan(operations, f"data: publish {_count(upload.tables, 'table')}")


def _tag_error(upload: Upload, tag: str, cause: object) -> TagError:
    # The message of a 400, 403 or 429 holds the request ID, an empty line, then the code;
    # the failure issue shows the first line only, so the cause goes on one line.
    return TagError(
        f"the data of {upload.repo_id} is published, but its tag {tag} was not created: "
        + " ".join(str(cause).split())
    )


def ensure_tag(api: HubApi, upload: Upload, commit: str | None) -> None:
    """Tag a commit of the dataset with its version, unless the dataset has the tag.

    A tag is never moved, created again or deleted.

    Args:
        api: Hub client.
        upload: What the publish sent; no version means no tag.
        commit: The commit of the upload, or None when the content did not change: the tag then
            goes on the last commit of the branch, which holds the same version.

    Raises:
        TagError: If the tags or the last commit cannot be read, or the Hub refuses the tag.
    """
    if upload.version is None:
        return
    tag = hub.tag_of(upload.version)
    try:
        refs = api.list_repo_refs(upload.repo_id, repo_type="dataset")
    except HUB_ERRORS as error:
        raise _tag_error(upload, tag, error) from error
    if any(ref.name == tag for ref in refs.tags):
        return
    if commit is None:
        heads = [ref.target_commit for ref in refs.branches if ref.name == hub.DEFAULT_BRANCH]
        if not heads:
            raise _tag_error(upload, tag, f"the dataset has no branch {hub.DEFAULT_BRANCH}")
        commit = heads[0]
    try:
        api.create_tag(upload.repo_id, tag=tag, revision=commit, repo_type="dataset")
    except HUB_ERRORS as error:
        raise _tag_error(upload, tag, error) from error
    logger.info("%s: created the tag %s on %s", upload.repo_id, tag, commit)


def publish(api: HubApi, upload: Upload, check: Callable[[str, str], None]) -> bool:
    """Check the card, upload the files in one commit unless nothing changed, then tag.

    Args:
        api: Hub client.
        upload: What to send.
        check: The YAML check of the card, called with the repository and the exact text of the
            card before any write call (`card_check.check_card`).

    Returns:
        True if a commit was created, False if the content hash had not changed and
        the dataset holds every file.

    Raises:
        CardRejectedError: If the Hub rejects the YAML of the card.
        PublishError: If the dataset holds a table file that the upload does not hold.
        TagError: If the upload passed but the tag could not be read or created.
    """
    commit = _upload(api, upload, check)
    ensure_tag(api, upload, commit)
    return commit is not None


def _upload(api: HubApi, upload: Upload, check: Callable[[str, str], None]) -> str | None:
    """Return the commit id of the upload, or None when the content did not change."""
    check(upload.repo_id, upload.files[CARD_PATH].decode())
    api.create_repo(upload.repo_id, repo_type="dataset", exist_ok=True)
    present = api.list_repo_files(upload.repo_id, repo_type="dataset")
    stored = None
    if HASH_PATH in present:
        path = api.hf_hub_download(upload.repo_id, HASH_PATH, repo_type="dataset")
        stored = Path(path).read_text(encoding="utf-8").strip()
    plan = plan_commit(present, stored, upload)
    if plan is None:
        logger.info("%s: content unchanged, nothing to commit", upload.repo_id)
        return None
    info = api.create_commit(
        upload.repo_id, plan.operations, commit_message=plan.message, repo_type="dataset"
    )
    logger.info("%s: committed %d files", upload.repo_id, len(upload.files))
    return info.oid


def run(
    dataset: str,
    paths: Sequence[Path],
    manifest: Mapping[str, Source],
    lock: Lockfile,
    *,
    dry_run: bool,
) -> int:
    """Prepare a publish, then print it (dry run) or send it.

    Args:
        dataset: Name of the dataset.
        paths: Parquet files written by `write_table`; every table of the dataset, because
            a publish refuses to drop a table that the dataset holds.
        manifest: The sources by id.
        lock: The lockfile; a source whose pinned checksums do not match its date of last update
            stops the publish, the dry run included.
        dry_run: Print the files and the card that would be uploaded, then stop. It makes no
            network call and does not read the dataset.

    Returns:
        0 on success, 1 if the token is missing for a real run.

    Raises:
        PublishError: If the dataset is unknown, a file is missing or is not a Parquet file
            written by `write_table`, two files hold the same table, or the dataset holds a
            table that the files do not hold.
        CardError: If `build_card` refuses the tables or the dataset text (see its Raises).
        VersionsFileError: If the file of versions of the dataset cannot be read, is missing or
            holds no version.
        StaleDateError: If the pinned checksums of an input do not match its date of last update.
        CardRejectedError: If the Hub rejects the YAML of the card (real run only).
        TagError: If the data is published and the tag could not be read or created.
    """
    upload = prepare(dataset, paths, manifest)
    check_last_update(upload.source_ids, manifest, lock)
    if dry_run:
        print(describe(upload))
        return 0
    if not os.environ.get("HF_TOKEN"):
        logger.error("HF_TOKEN is not set")
        return 1
    publish(HfApi(), upload, check_card)
    return 0
