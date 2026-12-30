"""What the licence of an input asks of the dataset card and of a reuser, once for each licence.

The card reads the duties here and names no licence in its own code, so a licence with a new
duty gets a row in `DUTIES` and no change in `core/publish/card.py`. A duty belongs to the
licence name, not to a manifest entry: a second input under the same licence gets it with no
new record, and an entry cannot drop it.

`REUSER_ASKS` says what each licence asks of a person who takes an input, for the page "Licences
and attributions" (`core/publish/licences_page.py`).
"""

from collections.abc import Mapping
from dataclasses import dataclass

from core.sources.manifest import NOT_DECLARED

#: The card needs a change note, for each table that uses an input under the licence.
CHANGE_NOTE = "change_note"
#: The card prints the disclaimer, the value of this duty, whenever an input under the licence
#: is on it.
DISCLAIMER = "disclaimer"
KNOWN_DUTIES = (CHANGE_NOTE, DISCLAIMER)

#: The Licence Ouverte 2.0 of the tables, and the text of the licence.
LICENCE_URL = "https://github.com/etalab/licence-ouverte/blob/master/LO.md"
#: The text of the Licence Ouverte of 2011 (version 1.0), on the site of Etalab.
ETALAB_V1_URL = "https://www.etalab.gouv.fr/wp-content/uploads/2014/05/Licence_Ouverte.pdf"
CC_BY_4 = "CC BY 4.0"
CC_BY_4_URL = "https://creativecommons.org/licenses/by/4.0/"
CC_BY_4_NAME = "Creative Commons Attribution 4.0 International (CC BY 4.0)"
EUROSTAT_NAME = (
    "Reuse of Eurostat statistical data authorised with acknowledgement of the source "
    "(Commission Decision 2011/833/EU)"
)
EUROSTAT_URL = "https://ec.europa.eu/eurostat/web/main/help/copyright-notice"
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

ODBL_NAME = "Open Data Commons Open Database License (ODbL)"
ODBL_URL = "https://opendatacommons.org/licenses/odbl/1-0/"


@dataclass(frozen=True)
class ReuserAsk:
    """What a licence asks of a person who takes an input itself."""

    #: What the reuser does, in a few sentences, as the licence text says it.
    asks: str
    #: The section of the licence text that says it.
    where: str
    #: The page of the licence text, or None when no single page holds it and the basis of each
    #: source names its text.
    url: str | None


#: The two versions of the Licence Ouverte ask the same of a reuser.
_LICENCE_OUVERTE_ASKS = (
    "Name the source, at least its producer, and the date of the last update of the information "
    "that you reuse; a link to the information can do this if it makes the source clear. The "
    "credit must not make your reuse look official or suggest that the producer or another "
    "public body approves you or your reuse, and the reuse must not mislead others on the "
    "content of the information, its source or the date of its update. You may copy, adapt and "
    "sell it."
)
_LICENCE_OUVERTE_1 = ReuserAsk(
    _LICENCE_OUVERTE_ASKS,
    'Licence Ouverte 1.0, sections "La réutilisation de l’Information diffusée sous cette '
    'licence" and "Responsabilité"',
    ETALAB_V1_URL,
)

#: What each licence name of the manifest asks of a reuser, with the section of its text. It
#: is a statement about the licence itself, so the page "Licences and attributions" can say it
#: to a reader, while `DUTIES` says what the dataset card must print. A licence name of the
#: manifest with no row stops the build of that page. The text of each licence was read at its
#: URL on 29 December 2026, and so were the legal notices of the National Assembly and of
#: the Senate (their addresses are in the text of `NOT_DECLARED`). The two names with no
#: version are those of the first Licence Ouverte on the portals that declare them.
REUSER_ASKS: Mapping[str, ReuserAsk] = {
    CC_BY_4_NAME: ReuserAsk(
        "If you share it, changed or not: keep the name of the producer, the notices that the "
        "input gives (copyright, licence, disclaimer of warranties) and the link to the "
        "material; say that it is under CC BY 4.0, with a link to the licence; say if you "
        "changed it, and keep the mention of earlier changes, such as those of this project.",
        "CC BY 4.0, section 3(a)(1)",
        "https://creativecommons.org/licenses/by/4.0/legalcode.en#s3a",
    ),
    EUROSTAT_NAME: ReuserAsk(
        "Acknowledge the source, in the form that Eurostat gives: "
        '"Source: [DOI of the dataset], [access date]", or for a customised version of a dataset '
        '"Source: [datacode link of the dataset], [access date]". If you changed the data, say so '
        "clearly to the end user and add a disclaimer that Eurostat bears no responsibility for "
        "the changes.",
        'Eurostat copyright notice, sections "General principles", "Exceptions" and "How to cite '
        'Eurostat products"',
        EUROSTAT_URL,
    ),
    "Licence Ouverte (Etalab)": _LICENCE_OUVERTE_1,
    "Licence Ouverte / Open Licence": _LICENCE_OUVERTE_1,
    "Licence Ouverte v2.0 (Etalab)": ReuserAsk(
        _LICENCE_OUVERTE_ASKS,
        'Licence Ouverte 2.0, sections "Réutilisation de l’« Information » sous cette licence" '
        'and "Responsabilité"',
        LICENCE_URL,
    ),
    ODBL_NAME: ReuserAsk(
        "If you share in public this database, or one made from it: do so only under the ODbL or "
        "a licence that 4.4 allows, keep the copyright and licence notices, and give the licence "
        "or its address with it (4.2). If you use in public a database made from it, or a work "
        "produced from that database: put the database under the ODbL, a later version or a "
        "compatible licence (4.4), and offer the whole of it, or a file of your changes or of the "
        "method that made them, in a machine-readable form (4.6). If you use in public a work "
        "produced from the data, add a notice that its content comes from this database, "
        "available under the ODbL (4.3). Use inside an organisation does not "
        "ask to put your database under the ODbL (4.5).",
        "ODbL 1.0, sections 4.2 to 4.6",
        ODBL_URL,
    ),
    NOT_DECLARED: ReuserAsk(
        "Name the source and the date of its last update, and do not alter the information or "
        "distort its meaning. This is enough for a row of this repository: it holds figures read "
        "from the document, not a copy of it. A copy of a document of the National Assembly or "
        "of the Senate also follows the legal notice of that site, at "
        "https://www.assemblee-nationale.fr/dyn/info-site for the National Assembly and at "
        "https://www.senat.fr/mentions-legales.html for the Senate: free distribution, no "
        "change to the document, and the source. The National Assembly also asks the name of "
        "the author and a link to the original, and allows no commercial or advertising use. "
        "The Senate also asks a link where one applies, and the useful details, such as the "
        "title and the names of the senators.",
        "Code des relations entre le public et l’administration, articles L321-1 and L322-1, "
        "the Licence Ouverte 2.0 of the Journal officiel, or the legal notice of the producer, "
        "as each basis below says",
        None,
    ),
}
