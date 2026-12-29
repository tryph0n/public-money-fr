"""The page of general government: its deficit and its debt, in national accounts.

The mart is `general_government` (`projects.public_finance.general_government`): one producer for
each value, from 1978. A chart holds one accounting world, here national accounts, general
government, ESA 2010 (`docs/tests_common_rules.md`). The State and the ODAC are the two parts of
central government (`S1311`), so their charts never hold `S1311`, and the stack of the sub-sectors
holds `S1311`, `S1313` and `S1314` only.

The helpers from `mark` to `end_label` name no page and no sector, so that they can move
unchanged into `web/charts.py`.
"""

from collections.abc import Callable
from typing import Any

import altair as alt
import pandas as pd

from core.publish.card import DOCS_URL
from core.publish.mart import Mart
from web.chart_look import Concept
from web.charts import chart, five_years, label, look, threshold
from web.marts import NOT_PUBLISHED, none_if_missing
from web.model import (
    Block,
    Chart,
    Cite,
    Code,
    Column,
    Content,
    Download,
    Fact,
    KeyFigure,
    KeyPoint,
    Link,
    MartRef,
    Marts,
    MethodPage,
    Page,
    Paragraph,
    Reading,
    Row,
    Section,
    Strong,
    Table,
)
from web.pages.rules.wording import COMMISSION, INSEE, points
from web.readings import balance_reading, by_year, reading
from web.typography import MINUS_SIGN, number, signed

MART = MartRef(
    "finance",
    "general_government",
    ("year", "indicator", "sector", "unit", "value", "is_forecast", "source_id"),
)
GENERAL = "S13"
CENTRAL = "Administrations centrales"
SUB_SECTORS = {
    "S1311": CENTRAL,
    "S1313": "Administrations locales",
    "S1314": "Administrations de sécurité sociale",
}
WORLD = "comptabilité nationale, administrations publiques, SEC 2010"
FILE = "administrations-publiques"
"""The name of the file of the page, which holds the values of its charts."""
WORLDS_URL = f"{DOCS_URL}tests_common_rules.html#accounting-worlds"
MAASTRICHT_DEFICIT = 3.0
MAASTRICHT_DEBT = 60.0
CREDIT_LYONNAIS_YEAR = 1995
CREDIT_LYONNAIS_LABEL = f"{CREDIT_LYONNAIS_YEAR} :\nCrédit lyonnais"
PUBLISHED_YEAR = 2025
EPFR_DEBT_FRANCS = 186.0
FRANCS_PER_EURO = 6.55957
HEIGHT = 320
SHOWN_DECIMALS = 1
INSEE_PROVISIONAL_URL = "https://www.insee.fr/fr/statistiques/2381402"
INSEE_MAY_URL = "https://www.insee.fr/fr/statistiques/8997691"
INSEE_DEFINITIONS_URL = "https://www.insee.fr/fr/statistiques/4277800"
BACK_CAST_URL = (
    "https://www.insee.fr/fr/metadonnees/source/fichier/fichemethodo17_B2020_retropolation.pdf"
)
AMECO_URL = (
    "https://economy-finance.ec.europa.eu/economic-research-and-databases/"
    "economic-databases/ameco-database_en"
)
LAW_URL = "https://www.legifrance.gouv.fr/jorf/id/JORFTEXT000000556124"
EPFR_ODAC_URL = "https://www.insee.fr/fr/statistiques/fichier/version-html/1563409/Dette_2013T4.pdf"
EPFR_DEBT_URL = "https://www.insee.fr/fr/metadonnees/source/fichier/cmptes_natio_sect_instit.pdf"

INTRO = Paragraph(
    "Cette page compte l’ensemble des administrations publiques selon la comptabilité "
    "nationale : le système européen de comptes (SEC 2010) fixe ses définitions dans l’Union "
    "européenne. Elle ne mêle jamais ses chiffres à ceux du budget de l’État, qui sont d’un autre "
    "monde comptable : voir les ",
    Link("règles communes des trois tests", WORLDS_URL),
    ".",
)


def limits(rows: pd.DataFrame) -> Paragraph:
    """Say where the figures come from, how far to trust the early and the last years."""
    earlier = series(rows, "net_lending", GENERAL, "eur").set_index("year")["value"]
    against = (
        f", contre {number(-earlier[PUBLISHED_YEAR], 1)} ici"
        if PUBLISHED_YEAR in earlier.index
        else ""
    )
    return Paragraph(
        "Les chiffres viennent de l’Insee, sauf le solde de l’ensemble des administrations "
        "publiques et les années de prévision, qui viennent de la Commission européenne (",
        Link("AMECO", AMECO_URL),
        "). Selon l’Insee, au 28 août 2026, ",
        Link(
            "les chiffres de 2025 sont provisoires et ceux de 2024 semi-définitifs",
            INSEE_PROVISIONAL_URL,
        ),
        " : un chiffre publié plus tôt peut différer, par exemple ",
        Link("152,5 milliards d’euros", INSEE_MAY_URL),
        f" pour le déficit de {PUBLISHED_YEAR} en mai 2026{against}. Les années avant 2019 sont "
        "calculées par l’Insee en base 2020 par rétropolation, une méthode qui prolonge vers le "
        "passé les séries de la nouvelle base (",
        Link("fiche méthodologique n° 17", BACK_CAST_URL),
        "). Les séries commencent en 1978 : de 1959 à 1977, dans le fichier de l’Insee sur le "
        "déficit, l’État et les organismes divers d’administration centrale (ODAC), "
        "additionnés, ne donnent pas le total des administrations centrales.",
    )


def series(rows: pd.DataFrame, indicator: str, sector: str, unit: str) -> pd.DataFrame:
    """Return the years of one series of the mart: `year`, `value` and `forecast`.

    The value is in billions of euros for the unit `eur`, in points of GDP for `pct_gdp`.

    Raises:
        ValueError: If two rows give one year, because a chart would then draw two producers.
    """
    kept = rows[(rows["indicator"] == indicator) & (rows["sector"] == sector)]
    kept = kept[kept["unit"] == unit]
    if kept["year"].duplicated().any():
        raise ValueError(f"general_government gives several rows of {indicator} {sector} {unit}")
    scale = 1e-9 if unit == "eur" else 1.0
    return pd.DataFrame(
        {
            "year": kept["year"].astype(int),
            "value": kept["value"].astype(float) * scale,
            "forecast": kept["is_forecast"].astype(bool),
        }
    ).sort_values("year", ignore_index=True)


def shown(values: Any) -> Any:
    """Round to the decimals that the tables show, for each count and each comparison of a text."""
    return (
        values.round(SHOWN_DECIMALS)
        if isinstance(values, pd.Series)
        else round(values, SHOWN_DECIMALS)
    )


def mark(properties: dict[str, str]) -> dict[str, Any]:
    """Return the look of a mark as keyword arguments that Altair's stubs accept."""
    return dict(properties)


def encodings(frame: pd.DataFrame, title: str, floor: float | None = None) -> tuple[alt.X, alt.Y]:
    """Return the axes of a line chart: five years that hold both ends, and a value axis.

    With `floor`, no tick is under it; the padding of 28 px stays below.
    """
    years = five_years(int(frame["year"].min()), int(frame["year"].max()))
    return (
        alt.X(
            "year:Q",
            title="Année",
            axis=alt.Axis(format="d", labelAngle=0, values=years),
            scale=alt.Scale(zero=False),
        ),
        alt.Y(
            "value:Q",
            title=title,
            axis=alt.Axis(format=",.0f"),
            scale=alt.Scale(padding=28, domainMin=floor)
            if floor is not None
            else alt.Scale(padding=28),
        ),
    )


def line_layers(frame: pd.DataFrame, concept: Concept, x: alt.X, y: alt.Y) -> list[alt.Chart]:
    """Draw the outturn years in a solid line and the forecast years apart, in a dashed line.

    The dashed line starts at the last outturn year, so that it joins the solid one.
    """
    outturn = frame[~frame["forecast"]]
    layers = [
        alt.Chart(outturn[["year", "value"]]).mark_line(**mark(look(concept))).encode(x=x, y=y)
    ]
    forecast = frame[frame["forecast"]]
    if not forecast.empty:
        joined = pd.concat([outturn.tail(1), forecast])[["year", "value"]]
        layers.append(
            alt.Chart(joined).mark_line(**mark(look(concept, "forecast"))).encode(x=x, y=y)
        )
    return layers


def threshold_layers(level: float, text: str, first: int, x: alt.X, y: alt.Y) -> list[alt.Chart]:
    """Draw a threshold as a rule, named under it at its left end."""
    rows = pd.DataFrame({"year": [first], "value": [level], "text": [text]})
    return [
        alt.Chart(rows).mark_rule(**mark(threshold())).encode(y=y),
        alt.Chart(rows)
        .mark_text(align="left", baseline="top", dy=12)
        .encode(x=x, y=y, text="text:N"),
    ]


def zero_rule(y: alt.Y) -> alt.Chart:
    """Draw the zero line in ink at 50 %, which a line in full ink or the grid is not."""
    zero: alt.Chart = alt.Chart(pd.DataFrame({"value": [0]})).mark_rule(opacity=0.5).encode(y=y)
    return zero


def year_marker(year: int, text: str, x: alt.X) -> list[alt.Chart]:
    """Mark a year of the chart with a rule in ink and its text at the top, to the right."""
    rows = pd.DataFrame({"year": [year], "text": [text]})
    return [
        alt.Chart(rows).mark_rule().encode(x=x),
        alt.Chart(rows)
        .mark_text(align="left", baseline="top", dx=4, lineBreak="\n")
        .encode(x=x, y=alt.value(0), text="text:N"),
    ]


def end_label(
    frame: pd.DataFrame,
    text: str,
    x: alt.X,
    y: alt.Y,
    style: dict[str, str] | None = None,
    below: bool = False,
) -> alt.Chart:
    """Name a line at its last year, above the line or, with `below`, under it."""
    last = frame.tail(1).assign(text=text)[["year", "value", "text"]]
    text_chart = alt.Chart(last).mark_text(
        align="right",
        baseline="top" if below else "bottom",
        dy=8 if below else -8,
        **mark(style or {}),
    )
    labelled: alt.Chart = text_chart.encode(x=x, y=y, text="text:N")
    return labelled


def cell(value: object) -> float | None:
    missing = none_if_missing(value)
    return None if missing is None else float(missing)


def wide_rows(columns: dict[str, pd.DataFrame], with_nature: bool) -> tuple[Row, ...]:
    """Return one row for each year, the newest first, with one value for each series.

    A table of more than 40 rows scrolls in a box that opens on its first rows, which are then the
    latest years. A gap is `None`.
    """
    values = pd.concat({name: f.set_index("year")["value"] for name, f in columns.items()}, axis=1)
    flags = pd.concat([f.set_index("year")["forecast"] for f in columns.values()], axis=1)
    forecast = flags.fillna(False).astype(bool).any(axis=1)
    return tuple(
        Row(
            str(year),
            (
                *(cell(values.loc[year, name]) for name in columns),
                *(("Prévision" if forecast[year] else "Constaté",) if with_nature else ()),
            ),
        )
        for year in sorted(values.index, reverse=True)
    )


def forecast_sentence(frame: pd.DataFrame) -> str:
    """Say which years are forecasts, when the series has any."""
    years = frame[frame["forecast"]]["year"]
    if years.empty:
        return ""
    return (
        f" Les années {years.min()} à {years.max()} sont des prévisions de la Commission "
        "européenne, tracées en tirets : ce ne sont pas des constats."
    )


def measured(
    frame: pd.DataFrame, read: Callable[..., Reading] = reading, subject: str = ""
) -> Reading:
    """Return the reading of a series in points of GDP: its measured years, never a forecast.

    Args:
        frame: The years of the series, from `series`.
        read: What makes the reading: `reading`, or `balance_reading` for a balance.
        subject: The series that the sentence speaks of, when the chart draws several.
    """
    known, forecast = frame[~frame["forecast"]], frame[frame["forecast"]]["year"]
    return read(
        by_year(zip(known["year"], known["value"], strict=True)),
        lambda value: points(value, SHOWN_DECIMALS),
        subject=subject,
        after="" if forecast.empty else f"Des prévisions ensuite, jusqu’en {forecast.max()}.",
    )


def deficit_chart(rows: pd.DataFrame) -> tuple[Chart, tuple[Block, ...], pd.DataFrame]:
    pct = series(rows, "net_lending", GENERAL, "pct_gdp")
    eur = series(rows, "net_lending", GENERAL, "eur")
    x, y = encodings(pct, "Solde, en points de PIB")
    layers = [
        *line_layers(pct, "balance", x, y),
        *threshold_layers(-MAASTRICHT_DEFICIT, f"Seuil : {MINUS_SIGN}3", pct["year"].min(), x, y),
        zero_rule(y),
    ]
    table = Table(
        "Année",
        (Column("Solde (points de PIB)", 1), Column("Solde (Md€)", 1), Column("Nature")),
        wide_rows({"pct": pct, "eur": eur}, with_nature=True),
    )
    drawn = chart(
        "solde-public",
        "Solde public de chaque année, négatif pour un déficit",
        alt.layer(*layers).properties(width="container", height=HEIGHT),
        table=table,
        system=WORLD,
        sources=(COMMISSION,),
        readings=(measured(pct, balance_reading),),
        file=FILE,
    )
    note = Paragraph(
        Strong("Comptabilité nationale."),
        " Le solde public est négatif quand l’ensemble des administrations publiques dépense "
        "plus qu’il ne reçoit : c’est un déficit. La ligne pointillée est le seuil du traité de "
        f"Maastricht ({MINUS_SIGN}3 points de PIB), le trait plein le zéro.{forecast_sentence(pct)}"
        " La série est celle de la Commission européenne (",
        Code("ameco-net-lending"),
        "), qui donne aussi les années de prévision ; l’Insee publie aussi le solde "
        "des années constatées, et la page garde celui d’AMECO pour que la série n’ait qu’un "
        "producteur.",
    )
    return drawn, (note, drawn), pct


def debt_chart(rows: pd.DataFrame) -> tuple[Chart, tuple[Block, ...], pd.DataFrame]:
    pct = series(rows, "gross_debt", GENERAL, "pct_gdp")
    eur = series(rows, "gross_debt", GENERAL, "eur")
    net = series(rows, "net_debt", GENERAL, "eur")
    first, last = int(pct["year"].min()), int(pct["year"].max())
    x, y = encodings(pct, "Dette, en points de PIB", floor=0)
    layers = [
        *line_layers(pct, "debt", x, y),
        *threshold_layers(MAASTRICHT_DEBT, "Seuil : 60", first, x, y),
    ]
    if first <= CREDIT_LYONNAIS_YEAR <= last:
        layers.extend(year_marker(CREDIT_LYONNAIS_YEAR, CREDIT_LYONNAIS_LABEL, x))
    table = Table(
        "Année",
        (
            Column("Dette (points de PIB)", 1),
            Column("Dette (Md€)", 1),
            Column("Dette nette (Md€)", 1),
            Column("Nature"),
        ),
        wide_rows({"pct": pct, "eur": eur, "net": net}, with_nature=True),
    )
    drawn = chart(
        "dette-publique",
        "Dette publique au sens de Maastricht",
        alt.layer(*layers).properties(width="container", height=HEIGHT),
        table=table,
        system=WORLD,
        sources=(INSEE, COMMISSION),
        readings=(measured(pct),),
        file=FILE,
    )
    note = Paragraph(
        Strong("Comptabilité nationale."),
        " La dette publique est la dette de l’ensemble des administrations publiques au "
        "31 décembre, au sens du traité de Maastricht, dont le seuil est la ligne pointillée "
        f"(60 points de PIB).{forecast_sentence(pct)} Le trait vertical de {CREDIT_LYONNAIS_YEAR} "
        "marque le sauvetage du Crédit lyonnais, expliqué plus bas avec la dette des ODAC. Pour "
        "chaque année que l’Insee donne, la série est la sienne (",
        Code("insee-debt-sector"),
        ") ; pour les années suivantes, c’est celle de la Commission européenne (",
        Code("ameco-gross-debt"),
        "). De 1978 à 1994, AMECO donne d’autres montants en euros que l’Insee. La dette nette, "
        "que le tableau donne en milliards d’euros depuis 1995, est la dette brute ",
        Link(
            "moins les dépôts, les crédits et les titres de créance négociables que les "
            "administrations publiques détiennent sur les autres secteurs",
            INSEE_DEFINITIONS_URL,
        ),
        " (",
        Code("insee-net-debt"),
        ").",
    )
    return drawn, (note, drawn), pct


def sub_sector_chart(rows: pd.DataFrame) -> tuple[Block, ...]:
    """Stack the deficit of the three sub-sectors, which add up to general government."""
    total = series(rows, "net_lending", GENERAL, "pct_gdp")
    frames = {
        name: series(rows, "net_lending", sector, "pct_gdp") for sector, name in SUB_SECTORS.items()
    }
    long = pd.concat([f.assign(sector=name) for name, f in frames.items()])[
        ["year", "sector", "value"]
    ]
    total = total[total["year"].isin(long["year"])]
    first, last = int(long["year"].min()), int(long["year"].max())
    x = alt.X(
        "year:O",
        title="Année",
        axis=alt.Axis(format="d", labelAngle=0, values=five_years(first, last)),
    )
    y = alt.Y(
        "value:Q",
        title="Solde, en points de PIB",
        axis=alt.Axis(format=",.0f"),
        scale=alt.Scale(padding=28),
    )
    bars = (
        alt.Chart(long)
        .mark_bar()
        .encode(
            x=x,
            y=y,
            color=alt.Color(
                "sector:N",
                title="Sous-secteur",
                scale=alt.Scale(domain=list(SUB_SECTORS.values())),
                legend=alt.Legend(orient="top", columns=1, labelLimit=240),
            ),
        )
    )
    table = Table(
        "Année",
        (
            Column("Ensemble des administrations publiques (points de PIB)", 1),
            *(Column(f"{name} (points de PIB)", 1) for name in SUB_SECTORS.values()),
        ),
        wide_rows({"total": total, **frames}, with_nature=False),
    )
    drawn = chart(
        "solde-par-sous-secteur",
        "Solde public des trois sous-secteurs",
        alt.layer(bars, zero_rule(y)).properties(width="container", height=HEIGHT),
        table=table,
        system=WORLD,
        sources=(INSEE, COMMISSION),
        readings=(measured(frames[CENTRAL], balance_reading, subject=CENTRAL.lower()),),
        file=FILE,
        fixed_text=True,
    )
    wide = long.pivot(index="year", columns="sector", values="value")
    surplus_years = int((shown(wide) > 0).any(axis=1).sum())
    return (
        Paragraph(
            Strong("Comptabilité nationale."),
            " Les administrations centrales (l’État et les organismes divers d’administration "
            "centrale), les administrations locales et les administrations de sécurité sociale "
            "s’additionnent pour donner l’ensemble des administrations publiques, à l’arrondi "
            "près, et la première colonne du tableau donne cet ensemble. Un sous-secteur en "
            f"excédent remonte la barre : dans {surplus_years} des {len(wide)} années, le bas de "
            "la barre n’est pas le total. Sources : l’Insee (",
            Code("insee-deficit-sector"),
            ") pour les trois sous-secteurs et la Commission européenne (",
            Code("ameco-net-lending"),
            ") pour l’ensemble.",
        ),
        drawn,
    )


def credit_lyonnais_note(odac_debt: pd.DataFrame, odac_balance: pd.DataFrame) -> Paragraph | None:
    """Give the two amounts of 1995 side by side, or nothing when the mart lacks that year."""
    debt = odac_debt.set_index("year")["value"]
    balance = odac_balance.set_index("year")["value"]
    year = CREDIT_LYONNAIS_YEAR
    if year - 1 not in debt.index or year not in debt.index or year not in balance.index:
        return None
    before, after, result = debt[year - 1], debt[year], balance[year]
    kind = "un déficit" if shown(result) < 0 else "un excédent"
    epfr = EPFR_DEBT_FRANCS / FRANCS_PER_EURO
    return Paragraph(
        f"En {year}, la dette des ODAC passe de {number(before, 1)} à {number(after, 1)} "
        f"milliards d’euros, soit {number(after - before, 1)} de plus, pour "
        f"{kind} des ODAC de {number(abs(result), 1)} milliards d’euros cette année-là. La ",
        Link("loi n° 95-1251 du 28 novembre 1995", LAW_URL),
        " a créé l’Établissement public de financement et de restructuration (EPFR) pour le "
        "sauvetage du Crédit lyonnais, et l’Insee ",
        Link("classe l’EPFR parmi les ODAC", EPFR_ODAC_URL),
        ". L’Insee donne par ailleurs la dette de l’EPFR et du Consortium de réalisation (CDR), "
        "les deux structures de défaisance du Crédit lyonnais (elles reprennent des actifs "
        "douteux) : ",
        Link(
            f"{number(EPFR_DEBT_FRANCS, 0)} milliards de francs fin {year}, soit "
            f"{number(epfr, 1)} milliards d’euros",
            EPFR_DEBT_URL,
        ),
        f" (Économie et Statistique n° 321-322, 1999 ; {number(FRANCS_PER_EURO, 5)} francs pour "
        "un euro). L’Insee ajoute cette dette à la dette publique dès 1995. Les deux montants ne "
        "s’additionnent pas et ne se soustraient pas : l’un est la hausse de la "
        "dette des ODAC dans la base 2020 de ce graphique, l’autre la dette de ces deux "
        "structures dans les comptes de la base 1995.",
    )


def state_odac_charts(rows: pd.DataFrame) -> tuple[Block, ...]:
    """Split central government into the State and the ODAC, for the deficit and for the debt.

    The two charts hold `state` and `odac` only, never `S1311`, their sum.
    """
    charts: dict[str, Chart] = {}
    frames: dict[str, dict[str, pd.DataFrame]] = {}
    specs: list[tuple[str, Concept, str, str, str]] = [
        (
            "net_lending",
            "balance",
            "etat-et-odac-solde",
            "Solde de l’État et des ODAC",
            "Solde, en milliards d’euros",
        ),
        (
            "gross_debt",
            "debt",
            "etat-et-odac-dette",
            "Dette de l’État et des ODAC au sens de Maastricht",
            "Dette, en milliards d’euros",
        ),
    ]
    for indicator, concept, name, title, y_title in specs:
        state = series(rows, indicator, "state", "eur")
        odac = series(rows, indicator, "odac", "eur")
        frames[indicator] = {"state": state, "odac": odac}
        x, y = encodings(state, y_title, floor=0 if indicator == "gross_debt" else None)
        layers: list[alt.Chart] = [
            alt.Chart(state[["year", "value"]]).mark_line(**mark(look(concept))).encode(x=x, y=y),
            alt.Chart(odac[["year", "value"]]).mark_line().encode(x=x, y=y),
            end_label(state, "État", x, y, label()),
            end_label(odac, "ODAC", x, y, below=indicator == "net_lending"),
        ]
        if indicator == "net_lending":
            layers.append(zero_rule(y))
        elif int(state["year"].min()) <= CREDIT_LYONNAIS_YEAR <= int(state["year"].max()):
            layers.extend(year_marker(CREDIT_LYONNAIS_YEAR, CREDIT_LYONNAIS_LABEL, x))
        table = Table(
            "Année",
            (Column("État (Md€)", 1), Column("ODAC (Md€)", 1)),
            wide_rows({"state": state, "odac": odac}, with_nature=False),
        )
        charts[indicator] = chart(
            name,
            title,
            alt.layer(*layers).properties(width="container", height=HEIGHT),
            table=table,
            system=WORLD,
            sources=(INSEE,),
            readings=(
                (balance_reading if indicator == "net_lending" else reading)(
                    by_year(zip(state["year"], state["value"], strict=True)),
                    lambda value: f"{number(value, SHOWN_DECIMALS)} Md€",
                    subject="État",
                ),
            ),
            file=FILE,
            fixed_text=indicator == "gross_debt",
        )
    central = series(rows, "net_lending", "S1311", "eur").set_index("year")["value"].to_dict()
    return (
        state_odac_note(frames["net_lending"], central),
        charts["net_lending"],
        *(
            note
            for note in (
                credit_lyonnais_note(frames["gross_debt"]["odac"], frames["net_lending"]["odac"]),
            )
            if note is not None
        ),
        charts["gross_debt"],
    )


def state_odac_note(frames: dict[str, pd.DataFrame], central: dict[Any, Any]) -> Paragraph:
    """Explain the State and the ODAC, with the year of the largest surplus of the ODAC."""
    state = frames["state"].set_index("year")["value"].to_dict()
    odac = frames["odac"].set_index("year")["value"].to_dict()
    example: tuple[str, ...] = ()
    year = max(odac, key=lambda each: odac[each], default=None)
    if year is not None and shown(odac[year]) > 0 and year in central:
        example = (
            f" Le déficit de l’État peut être plus grand que celui des administrations centrales, "
            f"parce que les ODAC peuvent être en excédent : en {year}, l’État est à "
            f"{signed(state[year])}, les administrations centrales à {signed(central[year])} et "
            f"les ODAC à {signed(odac[year])} milliards d’euros.",
        )
    return Paragraph(
        Strong("Comptabilité nationale."),
        " Les administrations centrales se partagent entre l’État et les ",
        Link(
            "organismes divers d’administration centrale (ODAC) : des organismes à compétence "
            "spécialisée au niveau national, contrôlés et financés majoritairement par l’État",
            INSEE_DEFINITIONS_URL,
        ),
        ". Ces chiffres sont ceux de l’État en comptabilité nationale : son solde n’est pas le "
        "solde budgétaire, et sa dette n’est pas la dette négociable.",
        *example,
        " Source : l’Insee (",
        Code("insee-deficit-sector"),
        " et ",
        Code("insee-debt-sector"),
        ").",
    )


def last_outturn(frame: pd.DataFrame) -> pd.Series:
    return frame[~frame["forecast"]].iloc[-1]


def key_figures(deficit: pd.DataFrame, debt: pd.DataFrame) -> tuple[KeyFigure, ...]:
    outturn_deficit, outturn_debt = last_outturn(deficit), last_outturn(debt)
    figures = [
        KeyFigure(
            outturn_debt["value"],
            1,
            "% du PIB",
            Paragraph(
                "La dette publique (ensemble des administrations publiques) atteint ce niveau "
                f"en {int(outturn_debt['year'])}."
            ),
        )
    ]
    if shown(outturn_deficit["value"]) < 0:
        figures.insert(
            0,
            KeyFigure(
                -outturn_deficit["value"],
                1,
                "% du PIB",
                Paragraph(
                    "Le déficit public (solde public de l’ensemble des administrations "
                    f"publiques) atteint ce niveau en {int(outturn_deficit['year'])}."
                ),
            ),
        )
    return tuple(figures)


def key_points(
    deficit: pd.DataFrame, debt: pd.DataFrame, deficit_drawn: Chart, debt_drawn: Chart
) -> tuple[KeyPoint, ...]:
    outturn = deficit[~deficit["forecast"]]
    over = int((shown(outturn["value"]) < -MAASTRICHT_DEFICIT).sum())
    closed = debt[~debt["forecast"]].reset_index(drop=True)
    ranked = closed.sort_values("value", ignore_index=True)
    lowest, highest, last = ranked.iloc[0], ranked.iloc[-1], closed.iloc[-1]

    def level(row: pd.Series) -> str:
        return f"{number(row['value'], 1)} % du PIB en {int(row['year'])}"

    if int(highest["year"]) == int(last["year"]):
        debt_text = (
            f"La dette publique est la plus basse à {level(lowest)} et la plus haute à "
            f"{number(highest['value'], 1)} % du PIB en {int(highest['year'])}, dernière année "
            "constatée : "
        )
    else:
        debt_text = (
            f"La dette publique est la plus basse à {level(lowest)}, la plus haute à "
            f"{level(highest)} et, pour la dernière année constatée, à {level(last)} : "
        )
    return (
        KeyPoint(
            f"Le solde public est plus bas que {MINUS_SIGN}3 points de PIB dans {over} des "
            f"{len(outturn)} années constatées de {int(outturn['year'].iloc[0])} à "
            f"{int(outturn['year'].iloc[-1])} : ",
            Cite(deficit_drawn),
            ".",
        ),
        KeyPoint(
            debt_text,
            Cite(debt_drawn),
            ".",
        ),
    )


def page_content(mart: Mart) -> Content:
    rows = mart.rows
    deficit_drawn, deficit_blocks, deficit = deficit_chart(rows)
    debt_drawn, debt_blocks, debt = debt_chart(rows)
    facts = [
        Fact("Première année", str(int(deficit["year"].min()))),
        Fact("Dernière année constatée", str(int(last_outturn(deficit)["year"]))),
    ]
    if deficit["forecast"].any():
        forecasts = deficit[deficit["forecast"]]["year"]
        facts.append(Fact("Années de prévision", f"{forecasts.min()} à {forecasts.max()}"))
    return Content(
        key_figures=key_figures(deficit, debt),
        key_points=key_points(deficit, debt, deficit_drawn, debt_drawn),
        facts=tuple(facts),
        blocks=(INTRO, limits(rows)),
        sections=(
            Section("Le solde public", deficit_blocks),
            Section("La dette publique", debt_blocks),
            Section("Les trois sous-secteurs", sub_sector_chart(rows)),
            Section(
                "L’État et les organismes divers d’administration centrale",
                state_odac_charts(rows),
            ),
        ),
        downloads=(
            Download(
                FILE,
                "Solde et dette de chaque année, par secteur",
                rows[list(MART.columns)].sort_values(
                    ["indicator", "sector", "unit", "year"], ignore_index=True
                ),
                (MART,),
            ),
        ),
    )


def content(marts: Marts) -> Content:
    mart = marts[MART]
    if mart is None:
        return Content(blocks=(NOT_PUBLISHED,))
    return page_content(mart)


PAGE = Page(
    path="administrations-publiques.html",
    title="Toutes les administrations publiques",
    heading="Et avec les collectivités locales et la Sécurité sociale ?",
    folder="public",
    content=content,
    marts=(MART,),
    method=MethodPage.COMMON_RULES,
)
