"""Helpers that several publish test modules share."""

import dataclasses
import datetime
import inspect
from pathlib import Path
from unittest.mock import create_autospec

import httpx2
import pandas as pd
import pytest
from huggingface_hub import hf_hub_download

from core.fetch.lockfile import Lockfile
from core.publish import card_check, reader
from core.tables.writer import write_table
from tests.raw import LOCK as LOCK_PATH

COMMIT = "0123456789abcdef0123456789abcdef01234567"
AMECO = "ameco-net-lending"
NOTE = "Kept the series FRA.1.0.99.0.UBLGE and wrote one row per year."
DAY = datetime.date(2026, 11, 1)
LOCK = Lockfile.load(LOCK_PATH)
URL = "https://huggingface.co/api/validate-yaml"
DOWNLOAD_SIGNATURE = inspect.signature(hf_hub_download)


def macro_frame(value: float) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "year": pd.array([2020, 2021], dtype="int16"),
            "month": pd.array([None, None], dtype="Int8"),
            "indicator": ["net_lending", "net_lending"],
            "sector": pd.array([None, None], dtype="string"),
            "value": [value, 2.0],
            "unit": ["eur", "eur"],
            "is_forecast": [False, False],
            "source_id": [AMECO, AMECO],
        }
    )


def write_macro(
    path: Path,
    *,
    value: float = 1.0,
    build_date: datetime.date = DAY,
    commit: str = COMMIT,
    sources: tuple[str, ...] = (AMECO,),
    note: str = NOTE,
) -> Path:
    write_table(
        macro_frame(value),
        "macro_fr",
        path,
        list(sources),
        changes={AMECO: note} if AMECO in sources else None,
        build_date=build_date,
        commit=commit,
    )
    return path


def relocked(lock: Lockfile, source_id: str, **changes: str | None) -> Lockfile:
    """Copy a lockfile and change the entry of the single file of a source."""
    entries = {key: dict(files) for key, files in lock.entries.items()}
    (key,) = entries[source_id]
    entries[source_id][key] = dataclasses.replace(entries[source_id][key], **changes)
    return Lockfile(entries)


def session_answering(
    monkeypatch: pytest.MonkeyPatch, status: int, text: str = ""
) -> httpx2.Client:
    session = create_autospec(httpx2.Client, instance=True)
    session.post.return_value = httpx2.Response(
        status, text=text, request=httpx2.Request("POST", URL)
    )
    monkeypatch.setattr(card_check, "get_session", lambda: session)
    return session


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


def use_hub(monkeypatch: pytest.MonkeyPatch, result: Path | Exception) -> FakeHub:
    """Give the loader a fake Hub, with no file kept from an earlier test."""
    fake = FakeHub(result)
    monkeypatch.setattr(reader, "hf_hub_download", fake)
    reader._download.cache_clear()
    return fake
