import re
from pathlib import Path

import pandas as pd
import pytest

from core.sources.manifest import Source, load_manifest
from core.tables import bill_sources
from core.tables.bill_sources import BillSource, load
from core.tables.build import BuildError

FIXTURES = Path(__file__).parent / "fixtures" / "bill_2015_2018"
BG_2018 = FIXTURES / "PLF2018-BG-Msn-Nat.csv"


@pytest.mark.parametrize("source_id", sorted(bill_sources.SOURCES))
def test_each_bill_source_has_a_parser_for_each_file_of_its_manifest_entry(source_id: str) -> None:
    files = load_manifest()[source_id].access["files"]
    assert set(bill_sources.SOURCES[source_id].files) == set(files)


def test_a_file_with_no_parser_is_refused_with_its_name() -> None:
    source = load_manifest()["plf-2018-bill"]
    with pytest.raises(BuildError, match=re.escape("no parser for the files ['other.csv']")):
        load(source, {BG_2018.name: BG_2018, "other.csv": BG_2018})


def test_a_parser_that_gives_another_stage_than_bill_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def voted_rows(path: Path, source: Source) -> tuple[pd.DataFrame, pd.DataFrame]:
        return pd.DataFrame({"stage": ["bill", "voted"]}), pd.DataFrame()

    monkeypatch.setitem(
        bill_sources.SOURCES,
        "plf-2018-bill",
        BillSource({"a.csv": voted_rows}, "", bill_sources.SOURCES["plf-2018-bill"].cells),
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
