"""Programme labels of the initial finance laws, typed by hand for `nomenclature`.

No file of the State budget labels some programmes of 2012 to 2017 (docs page "State budget
model", rules 1 and 6). Their labels are printed in the finance law of the year: état B for the
budget général, état C for the annex budgets, état D for the special accounts. Each law is a
manual source with one typed file, `core/sources/typed/<source id>/programme_labels.csv` (docs
page "Type the rows of a pinned document"). `reference` is the état and the page of the pinned
file where the label is printed. A typed file has no year: the year is the one of its law, so a
label cannot name the law of another year.
"""

from collections.abc import Mapping
from pathlib import Path

import pandas as pd
import pandera.pandas as pa

from core.sources.manifest import Source
from core.tables.manual import ManualFrame, read_rows, rows_file_name, typed_frame
from core.tables.schemas import PROGRAMME_CODE_PATTERN, text

FRAME = "programme_labels"
PLACE_COLUMN = "reference"
#: The laws, each with the états that print the labels typed from it.
LAW_STATES = {
    "finance-law-2012": ("C",),
    "finance-law-2013": ("C",),
    "finance-law-2014": ("C",),
    "finance-law-2015": ("B",),
    "finance-law-2016": ("B", "C", "D"),
    "finance-law-2017": ("B", "D"),
}
SOURCE_IDS = tuple(LAW_STATES)
SCHEMA = pa.DataFrameSchema(
    {
        "programme_code": text(
            "Programme code, three digits; the law does not print it.",
            pattern=PROGRAMME_CODE_PATTERN,
        ),
        "programme_label": text("Programme label, as the law prints it."),
        "reference": text(
            "État and page of the pinned file where the label is printed.",
            pattern=r"état [BCD], p\. [0-9]+",
        ),
        "source_id": text("Manifest id of the law."),
    },
    strict=True,
    name=FRAME,
)
KEY = ("programme_code",)


def law_label_frames() -> tuple[ManualFrame, ...]:
    """Declare the typed file of each law (`Builder.manual_frames`)."""
    return tuple(
        typed_frame(source_id, FRAME, PLACE_COLUMN, schema=SCHEMA, key=KEY)
        for source_id in SOURCE_IDS
    )


def law_labels(files: Mapping[str, list[Path]], manifest: Mapping[str, Source]) -> pd.DataFrame:
    """Read the committed programme labels of the finance laws.

    Args:
        files: The local files of each source, by source id; for a manual source, the committed
            rows that `build` gives.
        manifest: The sources by id.

    Returns:
        The columns of `SCHEMA` and `year`, the year of the law, one row for each label.

    Raises:
        ManualRowsError: If a committed file is for another frame or a cell does not convert.
        TableError: If the rows break `SCHEMA` or repeat a programme.
    """
    frames = []
    for source_id in SOURCE_IDS:
        (path,) = [p for p in files[source_id] if p.name == rows_file_name(FRAME)]
        rows = read_rows(path, FRAME, schema=SCHEMA, key=KEY)
        frames.append(rows.assign(year=manifest[source_id].last_year))
    return pd.concat(frames, ignore_index=True).astype({"year": "int16"})
