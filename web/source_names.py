"""How the French site names the producers and the licences of the manifest, and its English titles.

The manifest is in English, as the dataset cards are. The block « Sources et méthode » is read by
people who know nothing of the project, so it writes the official French name of each body, and the
site that gives the file when it is not the body's own. A person who adds a source to the manifest
with a producer or a licence that is not here stops the build (`web.sources`), and the test of this
module names the entry to add.
"""

from dataclasses import dataclass

from core.publish.card import CC_BY_4_URL, LICENCE_URL

MINISTRY = "ministère de l’Économie, des Finances et de l’Industrie"
DB = "Direction du budget (ministères économiques et financiers)"
ECFIN = "Commission européenne, direction générale des affaires économiques et financières"
INSEE = "Institut national de la statistique et des études économiques (Insee)"
BDM = f"{INSEE}, Banque de données macro-économiques (BDM, SDMX)"

PRODUCERS: dict[str, str] = {
    "Cour des comptes, through data.gouv.fr": "Cour des comptes, sur data.gouv.fr",
    "DGFiP, through data.economie.gouv.fr": (
        "Direction générale des Finances publiques (DGFiP), sur data.economie.gouv.fr"
    ),
    "Direction du budget (Ministères économiques et financiers), on data.gouv.fr only": (
        f"{DB}, sur data.gouv.fr uniquement"
    ),
    "Direction du budget (Ministères économiques et financiers), through budget.gouv.fr": (
        f"{DB}, sur budget.gouv.fr"
    ),
    "Direction du budget (Ministères économiques et financiers), through data.economie.gouv.fr": (
        f"{DB}, sur data.economie.gouv.fr"
    ),
    "European Commission, DG Economic and Financial Affairs": f"{ECFIN} (DG ECFIN)",
    "European Commission, DG Economic and Financial Affairs (AMECO), read from the Commission": (
        f"{ECFIN} (DG ECFIN), base AMECO"
    ),
    "Eurostat (European Commission)": "Eurostat (Commission européenne)",
    "French Parliament (Assemblée nationale)": "Assemblée nationale",
    "French Parliament (Assemblée nationale), bill tabled by the French government": (
        "Assemblée nationale, projet de loi déposé par le Gouvernement"
    ),
    "French Parliament (Sénat)": "Sénat",
    "French government (Ministry of the Economy, Finance and Industry), copy hosted by "
    "vie-publique.fr": f"Gouvernement français ({MINISTRY}), copie hébergée sur vie-publique.fr",
    "French government, published by the Direction du budget on the Forum de la performance": (
        "Gouvernement français, publié par la Direction du budget sur le Forum de la performance"
    ),
    "French government, published by the Direction générale du Trésor": (
        "Gouvernement français, publié par la Direction générale du Trésor"
    ),
    "French government, published by the European Commission": (
        "Gouvernement français, publié par la Commission européenne"
    ),
    "French government, published by the Ministry of the Economy, Finance and Industry "
    "(finances.gouv.fr site)": (
        f"Gouvernement français, publié par le {MINISTRY} (site finances.gouv.fr)"
    ),
    "French government, published on budget.gouv.fr": (
        "Gouvernement français, publié sur budget.gouv.fr"
    ),
    "Insee, Banque de données macro-économiques (BDM SDMX)": BDM,
    "Insee, Banque de données macro-économiques (BDM SDMX), series of the Agence France Trésor": (
        f"{BDM}, séries de l’Agence France Trésor"
    ),
    "Insee, comptes nationaux annuels (base 2020)": (
        f"{INSEE}, comptes nationaux annuels (base 2020)"
    ),
    "Ministères économiques et financiers, on data.gouv.fr only": (
        "Ministères économiques et financiers, sur data.gouv.fr uniquement"
    ),
}
"""The producer of the manifest, and the French name that the block shows for it."""

NO_LICENCE_LABEL = "Licence non déclarée par le producteur"
"""What the block says of a source whose producer states no licence."""


@dataclass(frozen=True)
class LicenceName:
    """How the block names one licence of the manifest.

    Attributes:
        label: The name that the reader sees.
        url: The page of the licence, the same for each source under it.
        english: Whether the name is the English name of the licence, which the page marks.
    """

    label: str
    url: str
    english: bool = False


ETALAB_V1_URL = "https://www.etalab.gouv.fr/wp-content/uploads/2014/05/Licence_Ouverte.pdf"
"""The text of the Licence Ouverte of 2011, in French and English, on the site of Etalab."""

LICENCES: dict[str, LicenceName] = {
    "Creative Commons Attribution 4.0 International (CC BY 4.0)": LicenceName(
        "Creative Commons Attribution 4.0 International (CC BY 4.0)", CC_BY_4_URL, english=True
    ),
    "Licence Ouverte v2.0 (Etalab)": LicenceName("Licence Ouverte v2.0 (Etalab)", LICENCE_URL),
    "Licence Ouverte (Etalab)": LicenceName("Licence Ouverte (Etalab)", ETALAB_V1_URL),
    "Licence Ouverte / Open Licence": LicenceName("Licence Ouverte / Open Licence", ETALAB_V1_URL),
    "Open Data Commons Open Database License (ODbL)": LicenceName(
        "Open Data Commons Open Database License (ODbL)",
        "https://opendatacommons.org/licenses/odbl/1-0/",
        english=True,
    ),
    "Reuse of Eurostat statistical data authorised with acknowledgement of the source "
    "(Commission Decision 2011/833/EU)": LicenceName(
        "Réutilisation des données statistiques d’Eurostat autorisée avec mention de la source "
        "(décision 2011/833/UE de la Commission)",
        "https://ec.europa.eu/eurostat/web/main/help/copyright-notice",
    ),
}
"""The licence of the manifest by its name, and how the block names it."""

ENGLISH_TITLES = frozenset(
    {
        "ameco-gdp",
        "ameco-gross-debt",
        "ameco-net-lending",
        "eurostat-long-term-rate",
        "scp-database",
    }
)
"""The ids of the sources whose title in the manifest is wholly English, which the page marks."""
