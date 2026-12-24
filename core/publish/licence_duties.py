"""What the licence of an input asks of the dataset card, recorded once for each licence.

The card reads the duties here and names no licence in its own code, so a licence with a new
duty gets a row in `DUTIES` and no change in `core/publish/card.py`. A duty belongs to the
licence name, not to a manifest entry: a second input under the same licence gets it with no
new record, and an entry cannot drop it.
"""

from collections.abc import Mapping

from core.sources.manifest import NOT_DECLARED

#: The card needs a change note, for each table that uses an input under the licence.
CHANGE_NOTE = "change_note"
#: The card prints the disclaimer, the value of this duty, whenever an input under the licence
#: is on it.
DISCLAIMER = "disclaimer"
KNOWN_DUTIES = (CHANGE_NOTE, DISCLAIMER)

CC_BY_4_NAME = "Creative Commons Attribution 4.0 International (CC BY 4.0)"
EUROSTAT_NAME = (
    "Reuse of Eurostat statistical data authorised with acknowledgement of the source "
    "(Commission Decision 2011/833/EU)"
)
EUROSTAT_DISCLAIMER = (
    "The changes that this project made to these data are the sole responsibility of this "
    "project; Eurostat bears no responsibility for them."
)

#: The duties of each licence name of the manifest, as written in its entries. An empty record
#: says that the licence asks nothing of the card: it is a recorded value, and a licence with
#: no row stops the publish. A record maps a duty of `KNOWN_DUTIES` to its value: `True` for
#: `CHANGE_NOTE`, the text for `DISCLAIMER`. The ODbL licence of `rbde-2015-check` has no
#: row, because no table loads that file: its share-alike term would conflict with the
#: Licence Ouverte 2.0 of the published datasets (`docs/methods.md`). The name of an input
#: that its producer gives no licence for is `NOT_DECLARED`.
DUTIES: Mapping[str, Mapping[str, str | bool]] = {
    CC_BY_4_NAME: {CHANGE_NOTE: True},
    EUROSTAT_NAME: {CHANGE_NOTE: True, DISCLAIMER: EUROSTAT_DISCLAIMER},
    "Licence Ouverte (Etalab)": {},
    "Licence Ouverte / Open Licence": {},
    "Licence Ouverte v2.0 (Etalab)": {},
    NOT_DECLARED: {},
}
