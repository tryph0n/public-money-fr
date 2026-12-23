"""Builder of `state_budget_lines`: the State budget credits by programme, year and stage.

The parsers of `core.tables` each read one generation of files. This module calls them for
each source of the manifest, joins their rows and refuses two sources for the same year,
stage, budget part and credit type, because a sum of the two would count the same credits
twice. A parser that needs a fact that its records do not hold gets it here: the credit type
and the budget parts of the execution 2010 to 2012 datasets, and the year of the voted annex
budgets of 2010 to 2014, which comes from the manifest entry.
"""

import logging
import re
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

import pandas as pd

from core.parse.decoding import read_table_by_line
from core.sources.manifest import Source
from core.tables import (
    bill_sources,
    execution_ba,
    execution_g5,
    execution_plr,
    rap_synthese,
    voted_2018,
    voted_2019,
    voted_2020,
    voted_2021_2022,
    voted_2023,
)
from core.tables import execution_2010_2012 as exec_g1
from core.tables import execution_2013_2016 as exec_g2
from core.tables import execution_2017 as exec_2017
from core.tables import execution_2018 as exec_2018
from core.tables import voted_2010_2014 as voted_g1
from core.tables import voted_2011_annex as annex_2011
from core.tables import voted_2015_2017 as voted_g2
from core.tables import voted_annex_2016_2017 as annex_g2
from core.tables.build import Builder, BuildError, naming_file
from core.tables.manual import ManualFrame, read_rows, rows_file_name
from core.tables.schemas import LABEL_FRAME, LABEL_FRAME_KEY

logger = logging.getLogger(__name__)

TABLE = "state_budget_lines"
#: Name of the committed file of the label frame of a manual source.
LABELS = "label_frame"
DATASET = "core"
#: The credits that two sources must not both give.
OVERLAP_KEY = ["year", "stage", "budget_part", "credit_type"]

_G1_EXECUTION = re.compile(r"execution-201[012]-")
_PARTS = ("BG", "CAS", "CCF")
# Credit type and budget parts of each execution 2010 to 2012 dataset: its records hold neither.
EXECUTION_G1: dict[str, tuple[str, tuple[str, ...]]] = {
    **{
        f"execution-{year}-{part.lower()}-{credit.lower()}": (credit, (part,))
        for year in (2010, 2011)
        for part in _PARTS
        for credit in ("AE", "CP")
    },
    "execution-2012-ae": ("AE", _PARTS),
    "execution-2012-cp": ("CP", _PARTS),
}
_CREDITS_2021_2022 = {
    "voted-2021": "LFI2021_crédits-AE_CP.csv",
    "voted-2022": "LFI2022_detaillee.csv",
}

#: The rows and the label frame that a parser returns.
Parsed = tuple[pd.DataFrame, pd.DataFrame]
Loader = Callable[[Source, Mapping[str, Path]], list[Parsed]]


def check_overlap(rows: pd.DataFrame) -> None:
    """Refuse two sources that give rows for the same year, stage, budget part and credit type.

    The test is on the rows, not on the source id alone: two files of one manifest entry that
    repeat a key are refused by `validate_table`.

    Args:
        rows: The rows of all sources, with their `source_id`.

    Raises:
        BuildError: If a year, stage, budget part and credit type has rows of two sources; the
            message names them and both source ids.
    """
    pairs = rows[[*OVERLAP_KEY, "source_id"]].drop_duplicates()
    twice = pairs[pairs.duplicated(OVERLAP_KEY, keep=False)].sort_values(
        [*OVERLAP_KEY, "source_id"]
    )
    if not twice.empty:
        first = twice.iloc[0]
        same = twice[(twice[OVERLAP_KEY] == first[OVERLAP_KEY]).all(axis=1)]
        raise BuildError(
            f"two sources give the same credits: year {first['year']}, stage {first['stage']}, "
            f"budget part {first['budget_part']}, credit type {first['credit_type']}, "
            f"sources {' and '.join(same['source_id'])}"
        )


def _parsed(result: Any) -> list[Parsed]:
    """Give the `(rows, labels)` of a parser result: one pair or a dict of them."""
    return list(result.values()) if isinstance(result, dict) else [result]


def _execution_g1(source: Source, paths: Mapping[str, Path]) -> list[Parsed]:
    if source.id not in EXECUTION_G1:
        raise BuildError(f"{source.id}: no credit type and budget parts for this source")
    credit, parts = EXECUTION_G1[source.id]
    year = exec_g1.entry_year(source)
    path = next(iter(paths.values()))
    with naming_file(path):
        table = exec_g1.read_execution(path, source.id)
        return _parsed(
            exec_g1.parse_execution(
                table, source_id=source.id, year=year, credit_type=credit, parts=parts
            )
        )


def _voted_g1(source: Source, paths: Mapping[str, Path]) -> list[Parsed]:
    path = next(iter(paths.values()))
    year = voted_g1.entry_year(source)
    part = source.id.rsplit("-", 1)[1].upper()
    with naming_file(path):
        if source.id == "voted-2011-ba":
            table = annex_2011.read_attachment(path, source.id, year)
            return _parsed(
                annex_2011.parse_voted_annex_attachment(table, source_id=source.id, year=year)
            )
        table = voted_g1.read_voted(path, source.id)
        if part == "BA":
            return _parsed(voted_g1.parse_voted_annex(table, source_id=source.id, year=year))
        return _parsed(voted_g1.parse_voted(table, source_id=source.id, year=year, part=part))


def _each_file(source: Source, paths: Mapping[str, Path]) -> list[Parsed]:
    out = []
    for path in paths.values():
        with naming_file(path):
            out += _parsed(exec_g2.parse_execution_file(path, source))
    return out


def _execution_2017(source: Source, paths: Mapping[str, Path]) -> list[Parsed]:
    out = []
    for credit in ("AE", "CP"):
        for part in _PARTS:
            path = paths[exec_2017.MISSION_FILE.format(credit=credit, part=part)]
            with naming_file(path):
                table = read_table_by_line(path)
                out += _parsed(exec_2017.parse_mission_file(table, part, credit, source.id))
    path = paths[exec_2017.STAFF_FILE]
    with naming_file(path):
        staff = read_table_by_line(path)
        return [*out, *_parsed(exec_2017.parse_staff_annex(staff, source.id))]


def _execution_plr(source: Source, paths: Mapping[str, Path]) -> list[Parsed]:
    year = source.last_year
    path = paths[f"PLR{year}-Nomenclature.xls"]
    with naming_file(path):
        programmes, missions = execution_plr.read_nomenclature(path)
    path = paths[f"PLR{year}-Credits_Destination_Nature.xls"]
    with naming_file(path):
        table, _ = execution_plr.read_credits(path, source.id)
        return _parsed(
            execution_plr.parse_credits(table, programmes, missions, year=year, source_id=source.id)
        )


def _execution_g5(source: Source, paths: Mapping[str, Path]) -> list[Parsed]:
    year = source.last_year
    files = {
        (annex, credit): paths[f"Annexe{annex}-Etat_{credit}-{year}.csv"]
        for annex in (1, 2)
        for credit in ("AE", "CP")
    }
    tables = {}
    for key, path in files.items():
        with naming_file(path):
            tables[key] = execution_g5.read_annex(path, source)
    out: list[Parsed] = []
    for (annex, credit), table in tables.items():
        with naming_file(files[annex, credit]):
            parsed = execution_g5.parse_annex(
                table,
                annex=annex,
                credit=credit,
                year=year,
                source_id=source.id,
                reference=tables[annex, "CP"] if credit == "AE" else None,
            )
        out += _parsed(parsed.rows)
    for name in execution_ba.CREDIT_OF_FILE:
        path = paths[f"{name}-{year}.csv"]
        with naming_file(path):
            table, credit = execution_ba.read_file(path, source)
            annex_budget = execution_ba.parse_ba(
                table, credit=credit, year=year, source_id=source.id
            )
        out.append((annex_budget.rows, annex_budget.labels))
    return out


def _voted_g2(source: Source, paths: Mapping[str, Path]) -> list[Parsed]:
    year = source.last_year
    out = []
    for part in _PARTS:
        path = paths[f"LFI{year}-{part}-Action_Titre.csv"]
        with naming_file(path):
            out += _parsed(voted_g2.parse_voted_file(path, source))
            if source.first_year < year and part in voted_g2.YEAR_BEFORE_PARTS:
                out += _parsed(voted_g2.parse_voted_year_before(path, source))
    annex = paths[f"LFI{year}-T2_HT2-BA-Programme.csv"]
    with naming_file(annex):
        return [*out, *_parsed(annex_g2.parse_voted_annex_file(annex, source))]


def _voted_2018(source: Source, paths: Mapping[str, Path]) -> list[Parsed]:
    path = paths[voted_2018.CREDITS_FILE]
    with naming_file(path):
        credits = voted_2018.parse_credits(read_table_by_line(path), source.id)
    path = paths[voted_2018.STAFF_FILE]
    with naming_file(path):
        staff = voted_2018.parse_staff_annex(read_table_by_line(path), source.id)
    return [*_parsed(credits), *_parsed(staff)]


def _voted_2020(source: Source, paths: Mapping[str, Path]) -> list[Parsed]:
    path = paths[voted_2020.NOMENCLATURE_FILE]
    with naming_file(path):
        programmes, missions = voted_2020.read_nomenclature(path, source.id)
    path = paths[voted_2020.CREDITS_FILE]
    with naming_file(path):
        table = read_table_by_line(path)
        return _parsed(voted_2020.parse_credits(table, programmes, missions, source.id))


def _voted_2021_2022(source: Source, paths: Mapping[str, Path]) -> list[Parsed]:
    path = paths[_CREDITS_2021_2022[source.id]]
    with naming_file(path):
        table = voted_2021_2022.read_credits(path)
        return _parsed(voted_2021_2022.parse_credits(table, source))


def _rap_synthese(source: Source, paths: Mapping[str, Path]) -> list[Parsed]:
    """Read the committed files of a manual source: its rows and its label frame."""
    rows = read_rows(paths[rows_file_name(TABLE)], TABLE)
    labels = read_rows(
        paths[rows_file_name(LABELS)], LABELS, schema=LABEL_FRAME, key=LABEL_FRAME_KEY
    )
    return [(rows, labels)]


def _only(read: Callable[..., Any], parse: Callable[..., Any]) -> Loader:
    """Make a loader for a source of one records file, read and parsed with the source id."""

    def load(source: Source, paths: Mapping[str, Path]) -> list[Parsed]:
        path = next(iter(paths.values()))
        with naming_file(path):
            return _parsed(parse(read(path, source.id), source.id))

    return load


def _voted_2023(source: Source, paths: Mapping[str, Path]) -> list[Parsed]:
    path = next(iter(paths.values()))
    with naming_file(path):
        table = voted_2023.read_credits(path, source)
        return _parsed(voted_2023.parse_credits(table, source))


LOADERS: dict[str, Loader] = {
    **dict.fromkeys(
        ("execution-2013", "execution-2014", "plr-2015-execution", "execution-2016"), _each_file
    ),
    "execution-2017": _execution_2017,
    "execution-2018-msn": _only(exec_2018.read_mission, exec_2018.parse_mission),
    "execution-2018-staff": _only(exec_2018.read_staff, exec_2018.parse_staff_annex),
    **dict.fromkeys(("execution-2019", "execution-2020"), _execution_plr),
    **dict.fromkeys(("execution-2023", "plrg-2024-execution", "execution-2025"), _execution_g5),
    **{
        f"voted-{year}-{part}": _voted_g1
        for year in (2011, 2012, 2013, 2014)
        for part in ("bg", "cas", "ccf", "ba")
    },
    **dict.fromkeys(("voted-2016", "voted-2017"), _voted_g2),
    "voted-2018": _voted_2018,
    "lfi-2019-voted": _only(voted_2019.read_credits, voted_2019.parse_credits),
    "voted-2019-staff": _only(voted_2019.read_staff, voted_2019.parse_staff_annex),
    "voted-2020": _voted_2020,
    **dict.fromkeys(_CREDITS_2021_2022, _voted_2021_2022),
    "voted-2023-credits": _voted_2023,
    **dict.fromkeys(rap_synthese.YEARS, _rap_synthese),
    **dict.fromkeys(bill_sources.SOURCES, bill_sources.load),
}
SOURCE_IDS = (*EXECUTION_G1, *LOADERS)

NOTE_VOTED_2023 = (
    "Source error (Direction du budget, dataset credits-ae-et-cp-votes-nomenclature-par-"
    "destination-et-nature-lfi-2023): the voted columns of the dataset hold 4.0 in every "
    "record. Project choice: this project computes voted 2023 as the bill plus the "
    "amendments of each record; the amount is not published by the producer. The sum is "
    "exact to the euro, also for programme 200, whose LFI cell in the Annexe1 files of 2023 "
    "is rounded by DGFiP, the producer of those files."
)
NOTE_2023_ANNEX = (
    "Not loaded, by project choice: the LFI column of the Annexe1 and Annexe2 files of 2023 "
    "(voted 2023), because voted 2023 comes from the dataset of the Direction du budget "
    "(one source for each year, stage, budget part and credit type); the LFI cells are "
    "only compared with it."
)
NOTE_2023_ROUNDED = (
    "Source limit (DGFiP, files Annexe1-Etat_AE-2023.csv, Annexe1-Etat_CP-2023.csv, "
    "Annexe2-Etat_AE-2023.csv and Annexe2-Etat_CP-2023.csv): the producer rounded 8 loaded "
    "amount cells to at most six significant digits and wrote them in scientific notation: "
    "opened and executed of programme 200 (line 147 of the AE file: 1,39544E+11 and "
    "1,37324E+11; line 150 of the CP file: 1,39544E+11 and 1,37322E+11) and of programme 833 "
    "(line 10 of each Annexe2 file: 1,25945E+11 and 1,23817E+11). They are loaded with the "
    "digits they show, so a total that holds one is not exact to the euro."
)


_P613 = (
    'Source limit ({source}): the voted credits of programme 613 "Soutien aux prestations de '
    'l\'aviation civile" (annex budget "Contrôle et exploitation aériens") are above état C '
    "of the finance law {years}. They are kept as published; the cause is not known."
)
NOTE_613 = {
    "voted-2011-ba": _P613.format(
        source='Direction du budget, attachment "Loi de finances initiale 2011,budgets '
        'annexes .csv" of the dataset loi-de-finances-initiale-2011-budgets-annexes',
        years="of 2010, by 121,553,148 euros in AE and 121,552,948 in CP, and of 2011, by "
        "160,000,000 euros in AE and in CP",
    ),
    "voted-2012-ba": _P613.format(
        source="Direction du budget, dataset lfi-2012-dotation-ba-titre-2-et-hors-titre-2-par-"
        "programme",
        years="of 2012, by 160,000,000 euros in AE and in CP: 1,550,092,222 euros in AE in the "
        "dataset against 1,390,092,222 in état C",
    ),
    "voted-2013-ba": _P613.format(
        source="Direction du budget, dataset lfi-2013-dotation-ba-titre-2-et-hors-titre-2-par-"
        "programme",
        years="of 2013, by 192,000,000 euros in AE and in CP",
    ),
    "voted-2014-ba": _P613.format(
        source="Direction du budget, dataset lfi-2014-dotation-t2-ht2-par-programme-des-ba",
        years="of 2014, by 165,500,000 euros in AE and in CP",
    ),
    "voted-2016": _P613.format(
        source="Direction du budget, file LFI2016-T2_HT2-BA-Programme.csv",
        years="of 2016, by 160,000,000 euros in AE and in CP: 1,697,046,987 euros in AE in the "
        "file against 1,537,046,987 in état C",
    ),
}


def _join(*notes: str) -> str:
    return " ".join(notes)


CHANGES: dict[str, str] = {
    **dict.fromkeys(EXECUTION_G1, exec_g1.CHANGES),
    **dict.fromkeys(
        ("execution-2013", "execution-2014", "plr-2015-execution", "execution-2016"),
        exec_g2.CHANGES,
    ),
    "execution-2017": exec_2017.CHANGES,
    **dict.fromkeys(("execution-2018-msn", "execution-2018-staff"), exec_2018.CHANGES),
    **dict.fromkeys(("execution-2019", "execution-2020"), execution_plr.CHANGES),
    "execution-2023": _join(
        execution_g5.CHANGES, execution_ba.CHANGES, NOTE_2023_ANNEX, NOTE_2023_ROUNDED
    ),
    **dict.fromkeys(
        ("plrg-2024-execution", "execution-2025"),
        _join(execution_g5.CHANGES, execution_ba.CHANGES),
    ),
    **{
        f"voted-{year}-{part}": voted_g1.CHANGES
        for year in (2012, 2013, 2014)
        for part in ("bg", "cas", "ccf")
    },
    **{
        f"voted-{year}-ba": _join(voted_g1.CHANGES, NOTE_613[f"voted-{year}-ba"])
        for year in (2012, 2013, 2014)
    },
    **dict.fromkeys(("voted-2011-bg", "voted-2011-cas", "voted-2011-ccf"), voted_g1.CHANGES),
    "voted-2011-ba": _join(annex_2011.CHANGES, NOTE_613["voted-2011-ba"]),
    "voted-2016": _join(voted_g2.CHANGES, annex_g2.CHANGES, NOTE_613["voted-2016"]),
    "voted-2017": _join(voted_g2.CHANGES, annex_g2.CHANGES),
    "voted-2018": voted_2018.CHANGES,
    **dict.fromkeys(("lfi-2019-voted", "voted-2019-staff"), voted_2019.CHANGES),
    "voted-2020": voted_2020.CHANGES,
    **dict.fromkeys(_CREDITS_2021_2022, voted_2021_2022.CHANGES),
    "voted-2023-credits": _join(voted_2023.CHANGES, NOTE_VOTED_2023),
    **rap_synthese.CHANGES,
    **{source_id: bill.changes for source_id, bill in bill_sources.SOURCES.items()},
}


def assemble_with_labels(
    files: Mapping[str, list[Path]], manifest: Mapping[str, Source]
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Join the rows and the label frames of the parsers and check that no credits come twice.

    Args:
        files: The local files of each source, by source id.
        manifest: The sources by id.

    Returns:
        The rows of `state_budget_lines` and the label frames of the parsers, end to end.

    Raises:
        BuildError: If a source has no loader, an execution 2010 to 2012 source has no credit
            type, or two sources give the same credits (see `check_overlap`).
    """
    parsed: list[Parsed] = []
    for source_id, paths in files.items():
        source = manifest[source_id]
        load: Loader
        if _G1_EXECUTION.match(source_id):
            load = _execution_g1
        elif source_id in LOADERS:
            load = LOADERS[source_id]
        else:
            raise BuildError(f"{source_id}: no loader for this source")
        pairs = load(source, {path.name: path for path in paths})
        logger.info("%s: %d rows", source_id, sum(len(rows) for rows, _ in pairs))
        parsed.extend(pairs)
    table = pd.concat([rows for rows, _ in parsed], ignore_index=True)
    check_overlap(table)
    return table, pd.concat([labels for _, labels in parsed], ignore_index=True)


def assemble(files: Mapping[str, list[Path]], manifest: Mapping[str, Source]) -> pd.DataFrame:
    """Join the rows of the parsers of the sources and check that no credits come twice.

    Args:
        files: The local files of each source, by source id.
        manifest: The sources by id.

    Returns:
        The rows of `state_budget_lines`.

    Raises:
        BuildError: As `assemble_with_labels`.
    """
    return assemble_with_labels(files, manifest)[0]


def _build(files: Mapping[str, list[Path]], sources: Mapping[str, Source]) -> pd.DataFrame:
    return assemble(files, sources)


def builders() -> list[Builder]:
    """Return the builder of `state_budget_lines` (entry point of the package)."""
    frames = tuple(
        frame
        for source_id in rap_synthese.YEARS
        for frame in (
            ManualFrame(source_id, TABLE, rap_synthese.parser(source_id)),
            ManualFrame(
                source_id,
                LABELS,
                rap_synthese.label_parser(source_id),
                LABEL_FRAME,
                LABEL_FRAME_KEY,
            ),
        )
    )
    return [Builder(TABLE, DATASET, SOURCE_IDS, _build, changes=CHANGES, manual_frames=frames)]
