"""Builder of `general_government`: the deficit and the debt of general government, by sub-sector.

The table is national accounts, not budget accounting: general government (`S13`) is the State, its
agencies, the local authorities and the social security funds, with the definitions of the
European Union (ESA 2010). It holds, from 1978, for each year, indicator, sector, unit and source:

- the deficit (`net_lending`, negative for a net borrowing) and the Maastricht debt (`gross_debt`)
  of general government and of its three sub-sectors central government (`S1311`), local
  government (`S1313`) and social security funds (`S1314`), in euros and in per cent of GDP;
- the same two indicators for the State (`state`) and the organismes divers d'administration
  centrale (`odac`), the two parts of central government, which never add to `S1311` in a sum;
- the net debt of general government (`net_debt`), in euros only, from 1995.

Where two producers give one value, the table keeps one of them, because the two differ after a
revision and before 1995 in the debt (`docs/methods.md`): the deficit of general government is the
AMECO series (it also gives the forecast years, and equals the Insee deficit within 0.002 billion
euros in each closed year); the debt of general government is the Insee series for each year that
Insee holds, in one base, and the AMECO series only for the later years. The sub-sectors, the State,
the ODAC and the net debt are Insee series. The table reads `macro_fr` of the same build
(`Builder.reads`), not the files again. A missing value is a missing row, never zero.
"""

from collections.abc import Mapping
from pathlib import Path

import pandas as pd
import pandera.pandas as pa

from core.sources.manifest import Source
from core.tables.build import Builder, TableRef
from core.tables.macro_fr_ameco import GROSS_DEBT_ID, NET_LENDING_ID
from core.tables.macro_fr_insee import NET_DEBT_ID
from core.tables.macro_fr_insee_sectors import DEBT_ID, DEFICIT_ID, FIRST_YEAR_STATE_ODAC
from core.tables.schemas import SECTORS, UNITS
from projects.public_finance.mart_limits import five_more_years

TABLE = "general_government"
DATASET = "finance"
MACRO = TableRef("core", "macro_fr")
#: The first year: the debt by sub-sector and the split of central government into the State and
#: the ODAC start there in Insee base 2020, so each indicator of the table has the same start.
FIRST_YEAR = FIRST_YEAR_STATE_ODAC
GENERAL = "S13"
INDICATORS = ("net_lending", "gross_debt", "net_debt")
SOURCE_IDS = (NET_LENDING_ID, GROSS_DEBT_ID, DEFICIT_ID, DEBT_ID, NET_DEBT_ID)
COLUMNS = ("year", "indicator", "sector", "unit", "value", "is_forecast", "source_id")

CHANGES = {
    NET_LENDING_ID: "Kept for the whole of general government (S13) only, from 1978; the "
    "forecast years are kept as forecasts.",
    GROSS_DEBT_ID: "Kept for general government (S13) in the years after the last year that "
    "Insee gives: the forecast years, and an outturn year that Insee does not give yet.",
    DEFICIT_ID: "Kept for the sub-sectors S1311, S1313, S1314, the State and the ODAC, from 1978.",
    DEBT_ID: "Kept for general government and its sub-sectors, from 1978.",
    NET_DEBT_ID: "Kept for general government, in euros, from 1995.",
}
#: What the builder changes in the data of each source, for the card (`Builder.changes`).

SCHEMA = pa.DataFrameSchema(
    {
        "year": pa.Column("int16", description="Year."),
        "indicator": pa.Column(
            "string",
            pa.Check.isin(list(INDICATORS)),
            description="net_lending (deficit, negative for a net borrowing), gross_debt "
            "(Maastricht debt, at 31 December) or net_debt (net debt, in euros only).",
        ),
        "sector": pa.Column(
            "string",
            pa.Check.isin(list(SECTORS)),
            description="S13 general government; S1311, S1313 and S1314 its sub-sectors, which add "
            "up to it; state and odac, the two parts of S1311, which add up to S1311 and are never "
            "summed with it.",
        ),
        "unit": pa.Column(
            "string",
            pa.Check.isin(list(UNITS)),
            description="eur (euros, not billions) or pct_gdp (per cent of GDP).",
        ),
        "value": pa.Column("float64", description="Value, in the unit of the `unit` column."),
        "is_forecast": pa.Column(
            "bool", description="True for a forecast year of AMECO (a year after the last outcome)."
        ),
        "source_id": pa.Column(
            "string",
            description="Manifest id of the series of the row: ameco-net-lending, "
            "ameco-gross-debt, insee-deficit-sector, insee-debt-sector or insee-net-debt.",
        ),
    },
    strict=True,
    name=TABLE,
)
KEY = ("year", "indicator", "sector", "unit", "source_id")


def general_government(macro: pd.DataFrame) -> pd.DataFrame:
    """Choose the rows of the table in `macro_fr`, one producer for each value.

    Args:
        macro: The frame of `macro_fr`.

    Returns:
        The rows of `general_government`, sorted by the key. A year before `FIRST_YEAR` has no row.
        The AMECO debt keeps the units and the years that follow the last year of the Insee debt
        of the same unit, so a year inside the Insee years that Insee lacks gives no row.
    """
    yearly = macro[macro["month"].isna() & (macro["year"] >= FIRST_YEAR)]
    by_source = {source_id: yearly[yearly["source_id"] == source_id] for source_id in SOURCE_IDS}
    deficit_ameco = by_source[NET_LENDING_ID]
    deficit_ameco = deficit_ameco[
        (deficit_ameco["indicator"] == "net_lending") & (deficit_ameco["sector"] == GENERAL)
    ]
    debt_insee = by_source[DEBT_ID]
    debt_ameco = by_source[GROSS_DEBT_ID]
    debt_ameco = debt_ameco[
        (debt_ameco["indicator"] == "gross_debt") & (debt_ameco["sector"] == GENERAL)
    ]
    last_insee = debt_insee[debt_insee["sector"] == GENERAL].groupby("unit")["year"].max()
    later = debt_ameco["year"] > debt_ameco["unit"].map(last_insee).fillna(FIRST_YEAR - 1)
    deficit_insee = by_source[DEFICIT_ID]
    sub_sectors = deficit_insee[deficit_insee["sector"] != GENERAL]
    net_debt = by_source[NET_DEBT_ID]
    chosen = pd.concat(
        [
            deficit_ameco,
            sub_sectors,
            debt_insee,
            debt_ameco[later],
            net_debt[(net_debt["indicator"] == "net_debt") & (net_debt["sector"] == GENERAL)],
        ]
    )
    chosen = chosen[list(COLUMNS)].astype(
        {"year": "int16", "indicator": "string", "sector": "string", "unit": "string"}
    )
    return chosen.sort_values(list(KEY)).reset_index(drop=True)


def assemble(
    files: Mapping[str, list[Path]],
    sources: Mapping[str, Source],
    tables: Mapping[TableRef, pd.DataFrame],
) -> pd.DataFrame:
    """Make the rows of `general_government` from `macro_fr` (see `general_government`)."""
    return general_government(tables[MACRO])


def builders() -> list[Builder]:
    """Return the builder of `general_government` (entry point of the package)."""
    return [
        Builder(
            TABLE,
            DATASET,
            (),
            assemble,
            schema=SCHEMA,
            key=KEY,
            max_rows=five_more_years(1195, per_year=25),
            reads=(MACRO,),
            uses_sources={MACRO: SOURCE_IDS},
            changes=CHANGES,
        ),
    ]
