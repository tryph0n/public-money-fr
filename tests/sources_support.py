"""A fixture manifest and fixture marts for the tests of the sources of a page and its download."""

import dataclasses
import datetime
from pathlib import Path

from core.sources.manifest import Licence, Source, load_manifest
from core.tables.writer import write_table
from tests.publish_support import AMECO, macro_frame
from web.model import MartRef

REAL = load_manifest()
PLAIN = "plain-file"
OPEN = "open-file"
MART = MartRef("core", "macro_fr", ("year", "value"))
NOT_THERE = MartRef("finance", "voted_vs_executed", ("year", "voted"))
CHANGE = "Kept one series and wrote one row per year."
ASKS_FOR_CHANGES = {AMECO, "ameco-gdp", "eurostat-long-term-rate"}
COURT = "Cour des comptes, through data.gouv.fr"
DGFIP = "DGFiP, through data.economie.gouv.fr"


def source(source_id: str, licence: Licence, **fields: object) -> Source:
    return dataclasses.replace(REAL[AMECO], id=source_id, licence=licence, **fields)


def fixture_manifest() -> dict[str, Source]:
    day = datetime.date(2026, 1, 2)
    cc_by = dataclasses.replace(REAL[AMECO].licence, notice="© Fixture Union.")
    undeclared = Licence("notspecified", "https://fixture.test/none", day, basis="b", decision="d")
    open_licence = Licence("Licence Ouverte v2.0 (Etalab)", "https://fixture.test/lo", day)
    update = dataclasses.replace(
        REAL[AMECO].last_update, date=datetime.date(2026, 3, 1), url="https://fixture.test/date"
    )
    return {
        AMECO: source(AMECO, cc_by, title="Fixture series"),
        PLAIN: source(PLAIN, undeclared, producer=COURT, last_update=update),
        OPEN: source(OPEN, open_licence, producer=DGFIP, last_update=update),
    }


def write_mart(
    folder: Path, ref: MartRef, source_ids: list[str], *, with_changes: bool = True
) -> None:
    changes = {i: CHANGE for i in source_ids if i in ASKS_FOR_CHANGES} if with_changes else None
    frame = macro_frame(7.5)
    frame = frame.iloc[:0] if not source_ids else frame.assign(source_id=source_ids[:1] * 2)
    write_table(
        frame, ref.table, folder / ref.dataset / f"{ref.table}.parquet", source_ids,
        changes=changes,
    )  # fmt: skip
