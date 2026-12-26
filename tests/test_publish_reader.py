import inspect
import io
from pathlib import Path

import httpx2
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from huggingface_hub import hf_hub_download
from huggingface_hub.errors import (
    GatedRepoError,
    LocalEntryNotFoundError,
    RemoteEntryNotFoundError,
    RepositoryNotFoundError,
    RevisionNotFoundError,
)

from core.publish import hub, reader
from core.publish.reader import HubUnreachable, MartError, MartNotPublished, load_mart
from core.tables.writer import METADATA_KEY
from tests.publish_support import AMECO, write_macro

RESPONSE = httpx2.Response(
    503, request=httpx2.Request("GET", "https://huggingface.co/datasets/sam-bot/x")
)
DOWNLOAD_SIGNATURE = inspect.signature(hf_hub_download)


class FakeHub:
    """A `hf_hub_download` that checks each call against the real signature."""

    def __init__(self, result: Path | Exception) -> None:
        self.result = result
        self.calls: list[tuple[str, str]] = []

    def __call__(self, *args: object, **kwargs: object) -> str:
        bound = DOWNLOAD_SIGNATURE.bind(*args, **kwargs)
        self.calls.append((str(bound.arguments["repo_id"]), str(bound.arguments["filename"])))
        assert bound.arguments["token"] is False
        assert bound.arguments["repo_type"] == "dataset"
        if isinstance(self.result, Exception):
            raise self.result
        return str(self.result)


@pytest.fixture(autouse=True)
def fresh_download_cache(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(reader.MARTS_DIR_ENV, raising=False)
    reader._download.cache_clear()


def use_hub(monkeypatch: pytest.MonkeyPatch, result: Path | Exception) -> FakeHub:
    fake = FakeHub(result)
    monkeypatch.setattr(reader, "hf_hub_download", fake)
    return fake


def parquet_with_metadata(metadata: dict[bytes, bytes]) -> bytes:
    file = io.BytesIO()
    pq.write_table(pa.table({"value": [1.0]}).replace_schema_metadata(metadata), file)
    return file.getvalue()


def test_the_local_folder_gives_the_rows_and_the_metadata_of_a_mart(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_macro(tmp_path / "finance" / "macro_fr.parquet", value=7.5)
    monkeypatch.setenv(reader.MARTS_DIR_ENV, str(tmp_path))
    fake = use_hub(monkeypatch, AssertionError("the Hub was read"))

    mart = load_mart("finance", "macro_fr")

    assert mart.rows["value"].tolist() == [7.5, 2.0]
    assert mart.metadata.table == "macro_fr"
    assert mart.metadata.source_ids == (AMECO,)
    assert fake.calls == []


def test_a_missing_local_file_names_the_file_and_does_not_fall_back_to_the_hub(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(reader.MARTS_DIR_ENV, str(tmp_path))
    fake = use_hub(monkeypatch, AssertionError("the Hub was read"))

    with pytest.raises(MartNotPublished) as caught:
        load_mart("finance", "macro_fr")

    assert str(tmp_path / "finance" / "macro_fr.parquet") in str(caught.value)
    assert fake.calls == []


@pytest.mark.parametrize(
    ("raised", "expected"),
    [
        pytest.param(
            RemoteEntryNotFoundError("404", response=RESPONSE),
            MartNotPublished,
            id="file-not-in-dataset",
        ),
        pytest.param(
            RepositoryNotFoundError("404", response=RESPONSE), MartNotPublished, id="no-repository"
        ),
        pytest.param(
            RevisionNotFoundError("404", response=RESPONSE),
            MartNotPublished,
            id="repository-with-no-commit",
        ),
        pytest.param(
            LocalEntryNotFoundError("no network, or a 5xx or a 429 after the retries"),
            HubUnreachable,
            id="hub-does-not-answer",
        ),
        pytest.param(
            GatedRepoError("401", response=RESPONSE), HubUnreachable, id="gated-repository"
        ),
    ],
)
def test_each_failure_of_the_download_gives_its_error_that_names_dataset_and_file(
    monkeypatch: pytest.MonkeyPatch, raised: Exception, expected: type[Exception]
) -> None:
    use_hub(monkeypatch, raised)

    with pytest.raises(expected) as caught:
        load_mart("finance", "macro_fr")

    assert type(caught.value) is expected
    assert "'finance'" in str(caught.value)
    assert "data/macro_fr.parquet" in str(caught.value)


def test_the_hub_file_is_read_with_its_rows_and_downloaded_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = use_hub(monkeypatch, write_macro(tmp_path / "cached.parquet", value=3.0))

    first = load_mart("finance", "macro_fr")
    load_mart("finance", "macro_fr")

    assert first.rows["value"].tolist() == [3.0, 2.0]
    assert fake.calls == [("sam-bot/public-money-finance", "data/macro_fr.parquet")]


def test_the_repository_and_the_file_come_from_the_hub_module(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = use_hub(monkeypatch, write_macro(tmp_path / "cached.parquet"))
    monkeypatch.setattr(hub, "NAMESPACE", "someone-else")
    monkeypatch.setattr(hub, "TABLE_DIR", "marts")

    load_mart("finance", "macro_fr")

    assert fake.calls == [("someone-else/public-money-finance", "marts/macro_fr.parquet")]


def test_a_file_that_lacks_a_column_of_the_caller_is_a_mart_not_published_yet(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    use_hub(monkeypatch, write_macro(tmp_path / "cached.parquet"))

    with pytest.raises(MartNotPublished) as caught:
        load_mart("finance", "macro_fr", columns=["value", "growth", "debt"])

    assert caught.value.missing_columns == ("growth", "debt")
    assert "growth, debt" in str(caught.value)
    assert load_mart("finance", "macro_fr", columns=["value"]).table == "macro_fr"


def test_a_missing_column_is_reported_before_the_metadata_and_names_the_local_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "finance" / "macro_fr.parquet"
    path.parent.mkdir()
    path.write_bytes(parquet_with_metadata({}))
    monkeypatch.setenv(reader.MARTS_DIR_ENV, str(tmp_path))

    with pytest.raises(MartNotPublished) as caught:
        load_mart("finance", "macro_fr", columns=["growth"])

    assert caught.value.missing_columns == ("growth",)
    assert str(path) in str(caught.value)


def test_an_unknown_dataset_is_refused_before_any_read(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = use_hub(monkeypatch, AssertionError("the Hub was read"))

    with pytest.raises(ValueError, match="unknown dataset 'financee'"):
        load_mart("financee", "macro_fr")

    assert fake.calls == []


@pytest.mark.parametrize(
    "content",
    [
        b"not parquet",
        parquet_with_metadata({}),
        parquet_with_metadata({METADATA_KEY: b'{"table": "macro_fr"}'}),
    ],
    ids=["not-a-parquet-file", "no-metadata-of-this-project", "incomplete-metadata"],
)
def test_a_file_that_cannot_be_read_stops_with_an_error_that_names_dataset_and_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, content: bytes
) -> None:
    path = tmp_path / "cached.parquet"
    path.write_bytes(content)
    use_hub(monkeypatch, path)

    with pytest.raises(MartError) as caught:
        load_mart("finance", "macro_fr")

    assert type(caught.value) is MartError
    assert "'finance'" in str(caught.value)
    assert "data/macro_fr.parquet" in str(caught.value)
