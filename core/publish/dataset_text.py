"""The text of each dataset on its card: a summary and extra statements.

The Hub search indexes the text of a card, and the card template asks first for a quick summary
of the dataset, so each dataset has one text here. A dataset gets its text with its first
tables: `finance`, `security` and `election` have none until then, and a test over the
registered builders fails when the dataset of a builder has no text.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Statement:
    """An extra statement of a dataset card, for example about personal data."""

    heading: str
    text: str


@dataclass(frozen=True)
class DatasetText:
    """What the card says about a dataset, apart from its tables and its inputs."""

    #: Two to four sentences that say what the tables hold, the unit and the producers. No year
    #: range and no count, because a build that adds a year would make them false; the Inputs
    #: table of the card gives the years.
    summary: str
    #: Each statement is printed under its own heading, after the section Licence.
    statements: tuple[Statement, ...] = ()


DATASET_TEXTS: dict[str, DatasetText] = {
    "core": DatasetText(
        summary=(
            "Tables of the budget of the French State: the budget lines voted by the finance "
            "acts and executed, the revenue lines, and the nomenclature of missions and "
            "programmes that names them. Amounts are in euros. The producers are the Direction "
            "du budget and the Direction générale des finances publiques (Ministères "
            "économiques et financiers), the Cour des comptes and the European Commission, "
            "read from data.economie.gouv.fr, data.gouv.fr, budget.gouv.fr and the "
            "Commission site."
        )
    ),
}
