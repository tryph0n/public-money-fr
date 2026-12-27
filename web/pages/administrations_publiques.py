"""The page of general government: its deficit and its debt, in national accounts.

The mart is `general_government` (`projects.public_finance.general_government`): one producer for
each value, from 1978. A chart holds one accounting world, here national accounts, general
government, ESA 2010 (`docs/tests_common_rules.md`). The State and the ODAC are the two parts of
central government (`S1311`), so their charts never hold `S1311`, and the stack of the sub-sectors
holds `S1311`, `S1313` and `S1314` only.
"""

from typing import Any

import altair as alt
import pandas as pd

from core.publish.card import DOCS_URL
from core.publish.mart import Mart
from web.chart_look import Concept
from web.charts import chart, label, look, threshold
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
    Inline,
    KeyFigure,
    KeyPoint,
    Link,
    MartRef,
    Marts,
    MethodPage,
    Page,
    PageLink,
    Paragraph,
    Question,
    Row,
    Section,
    Strong,
    Table,
)
from web.pages import budget_execute, budget_vote, ce_que_l_etat_possede_et_doit
from web.typography import MINUS_SIGN, number

MART = MartRef(
    "finance",
    "general_government",
    ("year", "indicator", "sector", "unit", "value", "is_forecast", "source_id"),
)
GENERAL = "S13"
SUB_SECTORS = {
    "S1311": "Administrations centrales",
    "S1313": "Administrations locales",
    "S1314": "Sécurité sociale",
}
WORLD = "comptabilité nationale, administrations publiques, SEC 2010"
WORLDS_URL = f"{DOCS_URL}tests_common_rules.html#accounting-worlds"
MAASTRICHT_DEFICIT = 3.0
MAASTRICHT_DEBT = 60.0
ODAC_DEBT_YEAR = 1995
HEIGHT = 320

QUESTION = Question(
    "Les administrations publiques (l’État, les collectivités locales et la Sécurité sociale) "
    "dépensent-elles plus qu’elles ne reçoivent, et combien doivent-elles ?"
)
WORLDS_SENTENCE: tuple[Inline, ...] = (
    " Les trois mondes comptables ne se mêlent jamais dans un graphique : voir les ",
    Link("règles communes des trois tests", WORLDS_URL),
    ".",
)
EARLY_YEARS = (
    "Les années avant 2019 sont calculées par Insee en base 2020 par rétropolation (fiche "
    "méthodologique n° 17 d’Insee), et Insee ne documente les révisions de la base 2020 du "
    "déficit et de la dette que depuis 1995 : les années 1978 à 1994 se lisent avec cette limite."
)
SAME_LIMIT = (
    "Avant 1995, les années sont rétropolées par Insee en base 2020 : c’est la limite des années "
    "1978 à 1994 dite plus haut."
)
ODAC_1995 = (
    f"En {ODAC_DEBT_YEAR}, la dette des ODAC passe de 36,6 à 68,1 milliards d’euros, dont 26,5 "
    "milliards d’euros sans déficit correspondant (un ajustement stock-flux). L’essentiel est la "
    "dette de l’Établissement public de financement et de restructuration (EPFR), créé par la loi "
    "n° 95-1251 du 28 novembre 1995 pour le sauvetage du Crédit lyonnais, qu’Insee classe parmi "
    "les ODAC : c’est un événement réel, pas un changement de définition."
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


def mark(properties: dict[str, str]) -> dict[str, Any]:
    """Return the look of a mark as keyword arguments that Altair's stubs accept."""
    return dict(properties)


def axis_years(first: int, last: int) -> list[int]:
    """Return five years that hold both ends: when two labels touch, Vega drops every other one."""
    step = (last - first) / 4
    return [first + round(step * place) for place in range(4)] + [last]


def encodings(frame: pd.DataFrame, title: str) -> tuple[alt.X, alt.Y]:
    years = axis_years(int(frame["year"].min()), int(frame["year"].max()))
    return (
        alt.X(
            "year:Q",
            title="Année",
            axis=alt.Axis(format="d", values=years),
            scale=alt.Scale(zero=False),
        ),
        alt.Y("value:Q", title=title, axis=alt.Axis(format=",.0f")),
    )


def line_layers(frame: pd.DataFrame, concept: Concept, x: alt.X, y: alt.Y) -> list[alt.Chart]:
    """Draw the constaté years in a solid line and the forecast years apart, in a dashed line.

    The dashed line starts at the last constaté year, so that it joins the solid one.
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


def threshold_layers(level: float, text: str, last: int, x: alt.X, y: alt.Y) -> list[alt.Chart]:
    """Draw a threshold as a rule, named under it at the right end where the series is far off."""
    rows = pd.DataFrame({"year": [last], "value": [level], "text": [text]})
    return [
        alt.Chart(rows).mark_rule(**mark(threshold())).encode(y=y),
        alt.Chart(rows)
        .mark_text(align="right", baseline="top", dy=3)
        .encode(x=x, y=y, text="text:N"),
    ]


def year_marker(year: int, x: alt.X) -> list[alt.Chart]:
    """Mark a year with a plain rule in ink and its label at the top of the chart."""
    rows = pd.DataFrame({"year": [year], "text": [str(year)]})
    return [
        alt.Chart(rows).mark_rule().encode(x=x),
        alt.Chart(rows)
        .mark_text(align="left", baseline="top", dx=4)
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
        dy=6 if below else -6,
        **mark(style or {}),
    )
    labelled: alt.Chart = text_chart.encode(x=x, y=y, text="text:N")
    return labelled


def cell(value: object) -> float | None:
    missing = none_if_missing(value)
    return None if missing is None else float(missing)


def wide_rows(columns: dict[str, pd.DataFrame], with_nature: bool) -> tuple[Row, ...]:
    """Return one row for each year with one value for each series, a gap being `None`."""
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
        for year in values.index
    )


def forecast_sentence(frame: pd.DataFrame) -> tuple[Inline, ...]:
    """Say which years are forecasts, when the series has any."""
    years = frame[frame["forecast"]]["year"]
    if years.empty:
        return ()
    return (
        f" Les années {years.min()} à {years.max()} sont des prévisions de la Commission "
        "européenne, tracées en tirets : ce ne sont pas des constats.",
    )


def deficit_chart(rows: pd.DataFrame) -> tuple[Chart, tuple[Block, ...], pd.DataFrame]:
    pct = series(rows, "net_lending", GENERAL, "pct_gdp")
    eur = series(rows, "net_lending", GENERAL, "eur")
    x, y = encodings(pct, "Solde, en points de PIB")
    layers = [
        *line_layers(pct, "balance", x, y),
        *threshold_layers(
            -MAASTRICHT_DEFICIT,
            f"Maastricht : {MINUS_SIGN}3",
            int(pct["year"].max()),
            x,
            y,
        ),
    ]
    table = Table(
        "Année",
        (Column("Solde (points de PIB)", 1), Column("Solde (Md€)", 1), Column("Nature")),
        wide_rows({"pct": pct, "eur": eur}, with_nature=True),
    )
    drawn = chart(
        "solde-public",
        f"Solde public de chaque année ({WORLD})",
        alt.layer(*layers).properties(width="container", height=HEIGHT),
        table=table,
    )
    blocks = (
        drawn,
        Paragraph(
            Strong("Comptabilité nationale."),
            " Le solde public est négatif quand l’ensemble des administrations publiques "
            "dépense plus qu’il ne reçoit : c’est un déficit. La ligne pointillée est le seuil du "
            "traité de Maastricht (−3 points de PIB). La série est celle de la "
            "Commission européenne (",
            Code("ameco-net-lending"),
            "), seule série qui donne aussi les années de prévision ; Insee publie le même solde "
            "pour les années constatées, et la page garde celle-ci pour que la série n’ait qu’un "
            "producteur.",
            *forecast_sentence(pct),
            *WORLDS_SENTENCE,
        ),
        Paragraph(EARLY_YEARS),
    )
    return drawn, blocks, pct


def debt_chart(rows: pd.DataFrame) -> tuple[Chart, tuple[Block, ...], pd.DataFrame]:
    pct = series(rows, "gross_debt", GENERAL, "pct_gdp")
    eur = series(rows, "gross_debt", GENERAL, "eur")
    net = series(rows, "net_debt", GENERAL, "eur")
    x, y = encodings(pct, "Dette, en points de PIB")
    layers = [
        *line_layers(pct, "debt", x, y),
        *threshold_layers(
            MAASTRICHT_DEBT,
            "Maastricht : 60",
            int(pct["year"].max()),
            x,
            y,
        ),
        *year_marker(ODAC_DEBT_YEAR, x),
    ]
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
        f"Dette publique au sens de Maastricht ({WORLD})",
        alt.layer(*layers).properties(width="container", height=HEIGHT),
        table=table,
    )
    blocks = (
        drawn,
        Paragraph(
            Strong("Comptabilité nationale."),
            " La dette publique est la dette de l’ensemble des administrations publiques au "
            "31 décembre, au sens du traité de Maastricht, dont le seuil est la ligne pointillée "
            "(60 points de PIB). Pour chaque année que le fichier d’Insee donne, la série est "
            "celle d’Insee (",
            Code("insee-debt-sector"),
            ") ; pour les années suivantes, c’est celle de la Commission européenne (",
            Code("ameco-gross-debt"),
            "). Avant 1995, la dette d’AMECO est supérieure de 6,1 à 18,5 milliards d’euros à "
            "celle d’Insee, parce qu’elle n’est pas dans la même base : la page ne garde "
            "qu’Insee. La dette nette (en milliards d’euros seulement, depuis 1995) est celle "
            "d’Insee (",
            Code("insee-net-debt"),
            ").",
            *forecast_sentence(pct),
            *WORLDS_SENTENCE,
        ),
        Paragraph(f"Repère de {ODAC_DEBT_YEAR} : ", ODAC_1995, " ", EARLY_YEARS),
    )
    return drawn, blocks, pct


def sub_sector_chart(rows: pd.DataFrame) -> tuple[Block, ...]:
    """Stack the deficit of the three sub-sectors, which add up to general government."""
    frames = {
        name: series(rows, "net_lending", sector, "pct_gdp") for sector, name in SUB_SECTORS.items()
    }
    long = pd.concat([f.assign(sector=name) for name, f in frames.items()])[
        ["year", "sector", "value"]
    ]
    years = axis_years(int(long["year"].min()), int(long["year"].max()))
    bars = (
        alt.Chart(long)
        .mark_bar()
        .encode(
            x=alt.X("year:O", title="Année", axis=alt.Axis(format="d", values=years)),
            y=alt.Y("value:Q", title="Solde, en points de PIB", axis=alt.Axis(format=",.0f")),
            color=alt.Color(
                "sector:N",
                title="Sous-secteur",
                scale=alt.Scale(domain=list(SUB_SECTORS.values())),
                legend=alt.Legend(orient="top", labelLimit=240),
            ),
        )
        .properties(width="container", height=HEIGHT)
    )
    table = Table(
        "Année",
        tuple(Column(f"{name} (points de PIB)", 1) for name in SUB_SECTORS.values()),
        wide_rows(frames, with_nature=False),
    )
    drawn = chart(
        "solde-par-sous-secteur",
        f"Solde public des trois sous-secteurs ({WORLD})",
        bars,
        table=table,
    )
    return (
        drawn,
        Paragraph(
            Strong("Comptabilité nationale."),
            " Les administrations centrales (l’État et les organismes divers d’administration "
            "centrale), les administrations locales et la Sécurité sociale s’additionnent pour "
            "donner l’ensemble des administrations publiques, à l’arrondi près. Source : Insee (",
            Code("insee-deficit-sector"),
            "). ",
            SAME_LIMIT,
            *WORLDS_SENTENCE,
        ),
    )


def state_odac_charts(rows: pd.DataFrame) -> tuple[Block, ...]:
    """Split central government into the State and the ODAC, for the deficit and for the debt.

    The two charts hold `state` and `odac` only, never `S1311`, their sum.
    """
    blocks: list[Block] = []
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
        x, y = encodings(state, y_title)
        layers: list[alt.Chart] = [
            alt.Chart(state[["year", "value"]]).mark_line(**mark(look(concept))).encode(x=x, y=y),
            alt.Chart(odac[["year", "value"]]).mark_line().encode(x=x, y=y),
            end_label(state, "État", x, y, label(concept)),
            end_label(odac, "ODAC", x, y, below=indicator == "net_lending"),
        ]
        if indicator == "gross_debt":
            layers.extend(year_marker(ODAC_DEBT_YEAR, x))
        table = Table(
            "Année",
            (Column("État (Md€)", 1), Column("ODAC (Md€)", 1)),
            wide_rows({"state": state, "odac": odac}, with_nature=False),
        )
        blocks.append(
            chart(
                name,
                f"{title} ({WORLD})",
                alt.layer(*layers).properties(width="container", height=HEIGHT),
                table=table,
            )
        )
    return tuple(blocks)


def state_odac_notes(first: int) -> tuple[Block, ...]:
    return (
        Paragraph(
            Strong("Comptabilité nationale."),
            " C’est l’État en comptabilité nationale, qui n’est ni le solde budgétaire de l’État "
            "des pages « ",
            PageLink(budget_vote.PAGE.title, budget_vote.PAGE.path),
            " » et « ",
            PageLink(budget_execute.PAGE.title, budget_execute.PAGE.path),
            " », ni la dette négociable de la page « ",
            PageLink(
                ce_que_l_etat_possede_et_doit.PAGE.title, ce_que_l_etat_possede_et_doit.PAGE.path
            ),
            " ». Le déficit de l’État peut être plus grand que celui des administrations "
            "centrales, parce que les ODAC peuvent être en excédent : en 2020, l’État est à "
            f"{MINUS_SIGN}177,0, les administrations centrales à {MINUS_SIGN}154,9 et les ODAC à "
            f"+22,1 milliards d’euros. La séparation commence en {first} : avant, les lignes "
            "d’Insee de l’État et des ODAC ne s’additionnent pas aux administrations "
            "centrales. Source : Insee (",
            Code("insee-deficit-sector"),
            " et ",
            Code("insee-debt-sector"),
            "). ",
            SAME_LIMIT,
            *WORLDS_SENTENCE,
        ),
        Paragraph(f"Repère de {ODAC_DEBT_YEAR} sur le graphique de la dette : ", ODAC_1995),
    )


def key_figures(deficit: pd.DataFrame, debt: pd.DataFrame) -> tuple[KeyFigure, ...]:
    outturn_deficit = deficit[~deficit["forecast"]].iloc[-1]
    outturn_debt = debt[~debt["forecast"]].iloc[-1]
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
    if outturn_deficit["value"] < 0:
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
    over = int((outturn["value"] < -MAASTRICHT_DEFICIT).sum())
    closed = debt[~debt["forecast"]]
    first_year, last_year = int(closed["year"].iloc[0]), int(closed["year"].iloc[-1])
    return (
        KeyPoint(
            f"Le solde public est plus bas que {MINUS_SIGN}3 points de PIB dans {over} des "
            f"{len(outturn)} années constatées de {int(outturn['year'].iloc[0])} à "
            f"{int(outturn['year'].iloc[-1])} : ",
            Cite(deficit_drawn),
            ".",
        ),
        KeyPoint(
            f"La dette publique passe de {number(closed['value'].iloc[0], 1)} % du PIB en "
            f"{first_year} à {number(closed['value'].iloc[-1], 1)} % en {last_year} : ",
            Cite(debt_drawn),
            ".",
        ),
    )


def page_content(mart: Mart) -> Content:
    rows = mart.rows
    deficit_drawn, deficit_blocks, deficit = deficit_chart(rows)
    debt_drawn, debt_blocks, debt = debt_chart(rows)
    first = int(deficit["year"].min())
    facts = [Fact("Première année", str(first))]
    facts.append(
        Fact("Dernière année constatée", str(int(deficit[~deficit["forecast"]]["year"].max())))
    )
    if deficit["forecast"].any():
        forecasts = deficit[deficit["forecast"]]["year"]
        facts.append(Fact("Années de prévision", f"{forecasts.min()} à {forecasts.max()}"))
    return Content(
        question=QUESTION,
        key_figures=key_figures(deficit, debt),
        key_points=key_points(deficit, debt, deficit_drawn, debt_drawn),
        facts=tuple(facts),
        blocks=(
            Paragraph(
                "Cette page compte l’ensemble des administrations publiques, avec les "
                "définitions de l’Union européenne : c’est la comptabilité nationale. Elle ne "
                "mêle jamais ses chiffres à ceux du budget de l’État, qui sont d’un autre monde "
                "comptable."
            ),
        ),
        sections=(
            Section("Le solde public", deficit_blocks),
            Section("La dette publique", debt_blocks),
            Section("Les trois sous-secteurs", sub_sector_chart(rows)),
            Section(
                "L’État et les organismes divers d’administration centrale",
                (*state_odac_charts(rows), *state_odac_notes(first)),
            ),
        ),
        downloads=(
            Download(
                "administrations-publiques",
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
        return Content(question=QUESTION, blocks=(NOT_PUBLISHED,))
    return page_content(mart)


PAGE = Page(
    path="administrations-publiques.html",
    title="Administrations publiques",
    content=content,
    marts=(MART,),
    method=MethodPage.COMMON_RULES,
)
