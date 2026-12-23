import re
from pathlib import Path

import pandas as pd
import pytest

from core.fetch.adapters import file_keys
from core.fetch.lockfile import Lockfile
from core.sources.manifest import Source, load_manifest
from core.tables import bill_sources
from core.tables.bill_sources import BillFile, BillSource, count_cells, load
from core.tables.build import BuildError
from tests.raw import LOCK

FIXTURES = Path(__file__).parent / "fixtures" / "bill_2015_2018"
BG_2018 = FIXTURES / "PLF2018-BG-Msn-Nat.csv"


@pytest.mark.parametrize("source_id", sorted(bill_sources.SOURCES))
def test_each_file_of_a_manifest_entry_is_read_or_skipped_on_purpose(source_id: str) -> None:
    # The loaders get each file by the name of its lockfile entry, which is `records.json` for a
    # records dataset; the first check ties these entries to the files of the manifest entry.
    source = bill_sources.SOURCES[source_id]
    read, skipped = set(source.files), set(source.skipped)
    entries = Lockfile.load(LOCK).entries[source_id]
    assert set(entries) == set(file_keys(load_manifest()[source_id]))
    assert read
    assert not read & skipped
    assert read | skipped == {entry.path for entry in entries.values()}


def test_a_manifest_file_with_no_entry_is_skipped_by_the_load_and_the_cell_count() -> None:
    source = load_manifest()["plf-2018-bill"]
    paths = {BG_2018.name: BG_2018, "staff.csv": Path("missing.csv")}
    (loaded,) = load(source, paths)
    cells = count_cells(source, paths)
    assert set(loaded[0]["stage"]) == {"bill"}
    assert cells.value_counts().to_dict() == {("BG", "AE"): 3, ("BG", "CP"): 4}


def test_a_parser_that_gives_another_stage_than_bill_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def voted_rows(path: Path, source: Source) -> tuple[pd.DataFrame, pd.DataFrame]:
        return pd.DataFrame({"stage": ["bill", "voted"]}), pd.DataFrame()

    monkeypatch.setitem(
        bill_sources.SOURCES,
        "plf-2018-bill",
        BillSource(
            {
                "a.csv": BillFile(
                    voted_rows, bill_sources.SOURCES["plf-2018-bill"].files[BG_2018.name].cells
                )
            },
            "",
            frozenset(),
        ),
    )
    source = load_manifest()["plf-2018-bill"]
    with pytest.raises(
        BuildError, match=re.escape("a.csv: a bill source gives the stages ['voted']")
    ):
        load(source, {"a.csv": Path("a.csv")})


def test_a_bad_amount_stops_the_load_and_names_the_file_the_line_and_the_column(
    tmp_path: Path,
) -> None:
    path = tmp_path / BG_2018.name
    path.write_bytes(BG_2018.read_bytes().replace(b";21 611 586;", b";21 611 586 EUR;", 1))
    source = load_manifest()["plf-2018-bill"]
    with pytest.raises(BuildError, match=r"^PLF2018-BG-Msn-Nat\.csv: .*line 6, column 'aeplf'"):
        load(source, {path.name: path})


def test_a_bad_file_of_the_cell_count_is_named_as_the_load_names_it(tmp_path: Path) -> None:
    source = load_manifest()["plf-2024-bill"]
    path = tmp_path / "records.json"
    path.write_text('[{"mission": "1"}]')
    with pytest.raises(BuildError, match=r"^records\.json: "):
        count_cells(source, {"records.json": path})
