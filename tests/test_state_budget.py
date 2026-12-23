import dataclasses
import re
from pathlib import Path

import pytest

from core.parse.decoding import read_text
from core.sources.manifest import load_manifest
from core.tables.build import BuildError
from core.tables.state_budget import (
    CHANGES,
    EXECUTION_G1,
    LOADERS,
    NOTE_613,
    assemble,
    builders,
)
from tests.bad_cell import copy_with_bad_cell
from tests.raw import RAW, require_pinned

EXECUTION = Path(__file__).parent / "fixtures" / "execution_2010_2012"
VOTED = Path(__file__).parent / "fixtures" / "voted_2010_2014"


def copy_of(source_id: str, new_id: str):
    return dataclasses.replace(load_manifest()[source_id], id=new_id)


def test_an_execution_2010_2012_source_with_no_credit_type_fails_and_is_named() -> None:
    source_id = "execution-2011-bg-xx"
    manifest = {source_id: copy_of("execution-2011-bg-ae", source_id)}
    with pytest.raises(BuildError, match=source_id):
        assemble({source_id: [EXECUTION / "bg_ae_2011_long.json"]}, manifest)


def test_the_build_function_reads_the_entries_that_it_is_given() -> None:
    source_id = "execution-2012-cp"
    entry = dataclasses.replace(load_manifest()[source_id], first_year=2011, last_year=2011)
    build = builders()[0].build
    table = build({source_id: [EXECUTION / "cp_2012.json"]}, {source_id: entry})
    assert set(table["year"]) == {2011}
    assert set(table["source_id"]) == {source_id}


def test_a_voted_annex_of_2010_2014_takes_its_year_from_the_manifest_entry() -> None:
    manifest = load_manifest()
    table = assemble({"voted-2013-ba": [VOTED / "ba_2012.json"]}, manifest)
    assert set(table["year"]) == {2013}
    assert set(table["source_id"]) == {"voted-2013-ba"}


def test_two_sources_with_ae_of_the_same_year_and_part_fail_naming_both(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    manifest = load_manifest()
    other = "execution-2012-ae-other"
    manifest[other] = copy_of("execution-2012-ae", other)
    monkeypatch.setitem(EXECUTION_G1, other, EXECUTION_G1["execution-2012-ae"])
    files = {"execution-2012-ae": [EXECUTION / "cp_2012.json"], other: [EXECUTION / "cp_2012.json"]}
    with pytest.raises(BuildError) as error:
        assemble(files, manifest)
    assert (
        "year 2012, stage executed, budget part BG, credit type AE, "
        "sources execution-2012-ae and execution-2012-ae-other"
    ) in str(error.value)


def test_ae_from_one_source_and_cp_from_another_are_not_an_overlap() -> None:
    manifest = load_manifest()
    files = {
        "execution-2011-bg-ae": [EXECUTION / "bg_ae_2011_long.json"],
        "execution-2011-bg-cp": [EXECUTION / "bg_cp_2010.json"],
    }
    table = assemble(files, manifest)
    pairs = set(zip(table["source_id"], table["credit_type"], strict=True))
    assert pairs == {("execution-2011-bg-ae", "AE"), ("execution-2011-bg-cp", "CP")}
    assert set(table["year"]) == {2011}
    assert set(table["budget_part"]) == {"BG"}
    assert set(table["stage"]) == {"executed"}


@pytest.mark.parametrize("source_id", sorted(NOTE_613))
def test_the_note_on_programme_613_names_the_producer_and_the_file_of_its_source(
    source_id: str,
) -> None:
    source = load_manifest()[source_id]
    note = CHANGES[source_id]
    names = [source.access["dataset_id"], *source.access.get("files", [])]
    assert NOTE_613[source_id] in note
    assert "Direction du budget" in note
    assert any(name in note for name in names)
    assert "programme 613" in note


@pytest.mark.parametrize("shift", ["blank-line", "quoted-break"])
@pytest.mark.parametrize(
    ("source_id", "name", "amount", "label", "only"),
    [
        pytest.param(
            "execution-2017",
            "PLR2017-Exec-Msn_CP-BG.csv",
            "EXEC CP",
            "Mission",
            None,
            id="execution-2017-mission-file",
        ),
        pytest.param(
            "execution-2017",
            "PLR2017-Exec-Min_T2_HT2_ETPT-BG_BA.csv",
            "EXEC T2 (AE=CP)",
            "Mission",
            ("Type de Budget", "Budgets annexes"),
            id="execution-2017-staff-file",
        ),
        pytest.param(
            "voted-2018",
            "LFI_2018_ACT_CAT_TIT_BG_CAS_CCF.csv",
            "AE LFI 2018",
            "Mission",
            None,
            id="voted-2018-credits-file",
        ),
        pytest.param(
            "voted-2018",
            "LFI_2018_T2_HT2-ETPT-BG_CAS_CCF_BA_PROG_MIN.csv",
            "T2 AE=CP",
            "Mission",
            ("Type de Budget", "Budgets annexes"),
            id="voted-2018-staff-file",
        ),
        pytest.param(
            "voted-2020", "LFI2020-crédits.csv", "AE LFI 2020", "loi", None, id="voted-2020"
        ),
        pytest.param(
            "execution-2023",
            "Annexe1-Etat_CP-2023.csv",
            "Total_CP_Ouverts",
            "Mission",
            None,
            id="execution-2023-annex-file",
        ),
        pytest.param(
            "execution-2023",
            "BACEA-Dev_AEN-2023.csv",
            "Total_des_autorisations",
            "Libelle",
            ("Libelle", "Titre"),
            id="execution-2023-annex-budget-file",
        ),
    ],
)
def test_a_bad_amount_in_a_real_file_names_the_file_the_line_and_the_column_of_each_loader(
    tmp_path: Path,
    shift: str,
    source_id: str,
    name: str,
    amount: str,
    label: str,
    only: tuple[str, str] | None,
) -> None:
    require_pinned(source_id)
    folder = RAW / source_id
    paths = {path.name: path for path in folder.iterdir()}
    line = copy_with_bad_cell(
        folder / name,
        tmp_path / name,
        amount_column=amount,
        label_column=label,
        shift=shift,
        only=only,
    )
    paths[name] = tmp_path / name
    with pytest.raises(BuildError, match=rf"^{re.escape(name)}: {source_id}: line {line}, column"):
        LOADERS[source_id](load_manifest()[source_id], paths)


def _fixture_paths(source_id: str, folder: Path) -> dict[str, Path]:
    """Give the fixture files that the loader of a source reads, by the name that it looks up."""
    fixtures = Path(__file__).parent / "fixtures"
    if source_id == "voted-2018":
        return {path.name: path for path in (fixtures / "voted_2018").glob("LFI_2018_*.csv")}
    if source_id == "voted-2020":
        return {
            "LFI2020-crédits.csv": fixtures / "voted_2020" / "credits.csv",
            "LFI2020-Nomenclature.csv": fixtures / "voted_2020" / "nomenclature.csv",
        }
    paths = {}
    for path in (fixtures / "execution_2017").glob("PLR2017-*.csv"):
        paths[path.name] = path
        if "_CP-" not in path.name:
            continue
        ae = folder / path.name.replace("CP", "AE")
        ae.write_text(read_text(path).replace("EXEC CP", "EXEC AE"), encoding="utf-8")
        paths[ae.name] = ae
    return paths


@pytest.mark.parametrize("shift", ["blank-line", "quoted-break"])
@pytest.mark.parametrize(
    ("source_id", "name", "amount", "only"),
    [
        pytest.param("execution-2017", "PLR2017-Exec-Msn_CP-BG.csv", "EXEC CP", None, id="mission"),
        pytest.param(
            "execution-2017",
            "PLR2017-Exec-Min_T2_HT2_ETPT-BG_BA.csv",
            "EXEC T2 (AE=CP)",
            ("Type de Budget", "Budgets annexes"),
            id="2017-staff",
        ),
        pytest.param(
            "voted-2018", "LFI_2018_ACT_CAT_TIT_BG_CAS_CCF.csv", "AE LFI 2018", None, id="credits"
        ),
        pytest.param(
            "voted-2018",
            "LFI_2018_T2_HT2-ETPT-BG_CAS_CCF_BA_PROG_MIN.csv",
            "T2 AE=CP",
            ("Type de Budget", "Budgets annexes"),
            id="2018-staff",
        ),
        pytest.param("voted-2020", "LFI2020-crédits.csv", "AE LFI 2020", None, id="2020"),
    ],
)
def test_a_loader_reads_a_text_file_by_line(
    tmp_path: Path, shift: str, source_id: str, name: str, amount: str, only: tuple[str, str] | None
) -> None:
    (tmp_path / "ae").mkdir()
    paths = _fixture_paths(source_id, tmp_path / "ae")
    label = "loi" if source_id == "voted-2020" else "Mission"
    line = copy_with_bad_cell(
        paths[name],
        tmp_path / name,
        amount_column=amount,
        label_column=label,
        shift=shift,
        only=only,
    )
    paths[name] = tmp_path / name
    with pytest.raises(BuildError, match=rf"^{re.escape(name)}: {source_id}: line {line}, column"):
        LOADERS[source_id](load_manifest()[source_id], paths)


FIXTURES = Path(__file__).parent / "fixtures"
_VOTED_2016_BG = ("voted_2015_2017", "LFI2016-BG-Action_Titre.csv")
_VOTED_2016_OTHER = [
    ("voted_2015_2017", "LFI2016-CAS-Action_Titre.csv"),
    ("voted_2015_2017", "LFI2016-CCF-Action_Titre.csv"),
]
_VOTED_2016_BA = ("g2_pivot", "LFI2016-T2_HT2-BA-Programme.csv")


@pytest.mark.parametrize("shift", ["blank-line", "quoted-break"])
@pytest.mark.parametrize(
    ("source_id", "bad", "amount", "header_line", "others"),
    [
        pytest.param(
            "execution-2014", ("g2_pivot", "PLR2014-Exec-Msn_CP.csv"), "T1", 5, [], id="execution"
        ),
        pytest.param(
            "voted-2016",
            _VOTED_2016_BG,
            "AEPLF",
            4,
            [*_VOTED_2016_OTHER, _VOTED_2016_BA],
            id="voted",
        ),
        pytest.param(
            "voted-2016",
            _VOTED_2016_BA,
            "AE Titre 2",
            4,
            [_VOTED_2016_BG, *_VOTED_2016_OTHER],
            id="voted-annex",
        ),
        pytest.param(
            "plf-2018-bill",
            ("bill_2015_2018", "PLF2018-BG-Msn-Nat.csv"),
            "AEPLF",
            4,
            [],
            id="bill",
        ),
        pytest.param(
            "plf-2016-bill",
            ("bill_annex", "PLF2016-BA-Msn-T2_HT2.csv"),
            "AE Titre 2",
            4,
            [],
            id="bill-annex",
        ),
    ],
)
def test_a_loader_reads_a_pivot_file_by_line(
    tmp_path: Path,
    shift: str,
    source_id: str,
    bad: tuple[str, str],
    amount: str,
    header_line: int,
    others: list[tuple[str, str]],
) -> None:
    name = bad[1]
    paths = {file: FIXTURES / folder / file for folder, file in [bad, *others]}
    line = copy_with_bad_cell(
        paths[name],
        tmp_path / name,
        amount_column=amount,
        label_column="Mission",
        shift=shift,
        header_line=header_line,
    )
    paths[name] = tmp_path / name
    with pytest.raises(ValueError, match=rf"^{re.escape(name)}: .*line {line}, column"):
        LOADERS[source_id](load_manifest()[source_id], paths)
