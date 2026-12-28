"""Builder of `nomenclature`: the programmes of each year with their labels, mission and family.

The build reads the sources of `state_budget_lines` for the budget rows and the label frames,
and two mission lists of data.economie.gouv.fr for the mission codes of 2011 and 2012
(`nomenclature.py`); the mission codes of 2024 and 2025 come from the label frames of the bills
of these years, which `bill_sources.SOURCES` marks with their dataset (`mission_dataset`). The
finance laws of 2012 to 2017 give the programme labels that no file of their year gives
(`nomenclature_finance_laws.py`). It
also writes the lists of the build, which the command `nomenclature-page` reads, to the folder
`nomenclature` of the build folder.
"""

import logging
from collections.abc import Mapping
from pathlib import Path

import pandas as pd

from core.fetch.adapters import RECORDS_FILE
from core.sources.manifest import Source
from core.tables import bill_sources
from core.tables.build import Builder
from core.tables.nomenclature import (
    Nomenclature,
    bill_missions,
    build_nomenclature,
    drop_bill_labels,
    read_mission_list,
    read_reviewed_files,
)
from core.tables.nomenclature_finance_laws import LAW_STATES, law_label_frames, law_labels
from core.tables.state_budget import DATASET, SOURCE_IDS, assemble_with_labels

logger = logging.getLogger(__name__)

TABLE = "nomenclature"
LISTS_FOLDER = "nomenclature"
MISSION_LISTS = {
    "nomenclature-2011": "lfi-2011-nomenclature-mission-programme",
    "nomenclature-2012": "lfi-2012-nomenclature-mission-programme",
}
#: The bills that give the mission codes of their year, with their dataset.
MISSION_BILLS = {
    source_id: bill.mission_dataset
    for source_id, bill in bill_sources.SOURCES.items()
    if bill.mission_dataset is not None
}
NOTE = (
    "The table keeps no amount: from this source it keeps only the labels and codes that the "
    "source gives, among the budget part, the programme code, the programme label, the mission "
    "label and the mission code of each year and programme. Project choices: the sources of one "
    "year are merged into one row for each year and programme, so that one row describes a "
    "programme whatever the file that names it; a label or a code that a file lacks is filled "
    "only by the rules of the page State budget model of the documentation (its address ends "
    "this note); the lists of the values filled are written by the build and are not "
    "published. The mission family is a grouping of the project: two files that the project "
    "reviewed give it, one for each mission label, and one for the 30 rows with no mission label "
    "(29 of 2010 and 1 of 2011), from the mission of the programme in the settlement law for "
    "2009 (text n° 138 (2009-2010) of the Sénat, https://www.senat.fr/leg/tas09-138.html) or for "
    "2010 (text n° 163 (2010-2011) of the Sénat, https://www.senat.fr/leg/tas10-163.html). "
    "Address of the page: https://public-money-fr.readthedocs.io/en/latest/state_budget_model.html"
)
NOTE_BILL = (
    "Project choice: from this bill, the table takes only the programmes that no other file of "
    "their year gives, with their labels, and changes no label, code or budget part that "
    "another file gives, because a bill can differ from the finance law."
)
NOTE_CODES = (
    "Project choice: the table takes from this source (Direction du budget, dataset {dataset}) "
    "{taken}. A code is taken only where the source gives the programme and its mission label "
    "equals the mission label of the table; else the code stays null, because a {kind} can "
    "differ from the finance law and a code of another mission would be wrong."
)
NOTE_LAW = (
    "Project choice: from this law, the table takes only the programme labels that no file of "
    "the State budget gives for its year{next_year}, typed by hand as the law prints them "
    "({states}). The law prints no programme code: the project links each label to its code, "
    "mainly by the amounts of the line. No amount is taken. The rules are on the page State "
    "budget model of the documentation, section 6: "
    "https://public-money-fr.readthedocs.io/en/latest/state_budget_model.html"
)
#: What the table takes from a mission list, in `NOTE_CODES`.
TAKEN_FROM_LIST = "only the mission code"
#: What the table takes from a bill of `MISSION_BILLS`, in `NOTE_CODES`.
TAKEN_FROM_BILL = (
    "the mission code, and the mission label that fills a null one; the amounts of the source "
    "are read by the table state_budget_lines as the stage bill, because they are the amounts "
    "of the bill, not of the vote"
)


def build_from_files(
    files: Mapping[str, list[Path]], manifest: Mapping[str, Source]
) -> Nomenclature:
    """Build the table `nomenclature` and the lists of its build.

    Args:
        files: The local files of each source, by source id: the sources of
            `state_budget_lines`, the two mission lists and the finance laws.
        manifest: The sources by id.

    Returns:
        The table and the lists.

    Raises:
        BuildError: If the State budget sources break a rule of their assembly.
        NomenclatureError: If the labels or the codes break a rule of the nomenclature build.
        ManualRowsError: If the committed labels of a finance law do not convert.
        TableError: If the committed labels of a finance law break their schema.
    """
    rows, labels = assemble_with_labels({i: files[i] for i in SOURCE_IDS}, manifest)
    bills = bill_missions(labels, MISSION_BILLS)
    labels = drop_bill_labels(labels, bill_sources.SOURCES)
    lists = pd.concat(
        [
            read_mission_list(
                next(path for path in files[i] if path.name == RECORDS_FILE),
                i,
                manifest[i].last_year,
            )
            for i in MISSION_LISTS
        ],
        ignore_index=True,
    )
    return build_nomenclature(
        labels,
        rows,
        bills,
        pd.concat([bills, lists], ignore_index=True),
        **read_reviewed_files(),
        law_labels=law_labels(files, manifest),
        bill_sources=bill_sources.SOURCES,
    )


def _build(
    files: Mapping[str, list[Path]], sources: Mapping[str, Source], lists_dir: Path
) -> pd.DataFrame:
    nomenclature = build_from_files(files, sources)
    nomenclature.to_folder(lists_dir)
    logger.info("wrote the lists of the nomenclature build to %s", lists_dir)
    return nomenclature.table


def _law_note(source_id: str, states: tuple[str, ...]) -> str:
    """Write the change note of a finance law; only a label of 2015 can come from the next year."""
    return NOTE_LAW.format(
        next_year=", and no file of 2016 either" if source_id == "finance-law-2015" else "",
        states=", ".join(f"état {state}" for state in states),
    )


def builders() -> list[Builder]:
    """Return the builder of `nomenclature` (entry point of the package)."""
    source_ids = (*SOURCE_IDS, *MISSION_LISTS, *LAW_STATES)
    codes_of_bill = {
        source_id: NOTE_CODES.format(dataset=dataset, taken=TAKEN_FROM_BILL, kind="bill")
        for source_id, dataset in MISSION_BILLS.items()
    }
    changes = (
        dict.fromkeys(SOURCE_IDS, NOTE)
        | {
            source_id: " ".join(filter(None, (NOTE_BILL, codes_of_bill.get(source_id), NOTE)))
            for source_id in bill_sources.SOURCES
        }
        | {
            source_id: NOTE_CODES.format(dataset=dataset, taken=TAKEN_FROM_LIST, kind="list")
            for source_id, dataset in MISSION_LISTS.items()
        }
        | {source_id: _law_note(source_id, states) for source_id, states in LAW_STATES.items()}
    )
    return [
        Builder(
            TABLE,
            DATASET,
            source_ids,
            _build,
            changes=changes,
            manual_frames=law_label_frames(),
            lists_folder=LISTS_FOLDER,
            names_every_source=True,
        )
    ]
