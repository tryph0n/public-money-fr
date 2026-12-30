"""The page of general government: its debt and its deficit, in national accounts.

The mart is `general_government` (`projects.public_finance.general_government`): one producer for
each value, from 1978. A chart holds one accounting world, here national accounts, general
government, ESA 2010 (`docs/tests_common_rules.md`). The State and the ODAC are the two parts of
central government (`S1311`), so their charts never hold `S1311`, and the three charts of the
sub-sectors hold `S1311`, `S1313` and `S1314` only.

No series declares a break. The measured years of a series come from one producer, in one
definition (the Insee for the debt and the sub-sectors, the European Commission for the balance of
general government); the forecast years follow on in the same definition and are drawn apart. The
year of the Crédit lyonnais is a mark, because the debt that it adds is a fact of that year, not
another way of counting.
"""

from collections.abc import Callable
from functools import partial
from typing import Any

import pandas as pd

from core.publish.card import DOCS_URL
from core.publish.mart import Mart
from web.amounts import by_sign
from web.chart_forms import Reference, Series, YearMark, gap_bars, year_lines
from web.chart_look import Concept
from web.charts import chart, forecasts
from web.marts import NOT_PUBLISHED, none_if_missing
from web.model import (
    BeforeComparing,
    Caveat,
    Chart,
    Code,
    Column,
    Content,
    Download,
    Fold,
    Link,
    MartRef,
    Marts,
    MethodPage,
    Page,
    Paragraph,
    Reading,
    Row,
    Section,
    Summary,
    Table,
)
from web.pages.rules.wording import COMMISSION, CREDIT_LYONNAIS, INSEE, points
from web.readings import BOTH, balance_reading, by_year, reading
from web.small_chart import small_lines
from web.typography import MINUS_SIGN, number, period, signed, year_list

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
SUB_SECTOR_CHARTS = {
    "S1311": "solde-administrations-centrales",
    "S1313": "solde-administrations-locales",
    "S1314": "solde-securite-sociale",
}
WORLD = "comptabilité nationale, administrations publiques, SEC 2010"
FILE = "administrations-publiques"
"""The name of the file of the page, which holds the values of its charts."""
WORLDS_URL = f"{DOCS_URL}tests_common_rules.html#accounting-worlds"
MAASTRICHT_DEFICIT = 3.0
MAASTRICHT_DEBT = 60.0
PROVISIONAL_YEAR = 2025
"""The last year that the Insee gives as provisional (its note of 28 August 2026).

A later measured year is newer than the note, so it is provisional too.
"""
EPFR_DEBT_FRANCS = 186.0
FRANCS_PER_EURO = 6.55957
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

NOT_THE_BUDGET = (
    Paragraph(
        "Non. Cette page compte l’ensemble des administrations publiques selon la comptabilité "
        "nationale : le système européen de comptes (SEC 2010) fixe ses définitions dans l’Union "
        "européenne. Elle ne mêle jamais ses chiffres à ceux du budget de l’État, qui sont d’un "
        "autre monde comptable : voir les ",
        Link("règles communes des trois tests", WORLDS_URL),
        ".",
    ),
    Paragraph(
        "Le solde et la dette de l’État que la page montre sont ceux de la comptabilité "
        "nationale : son solde n’est pas le solde budgétaire, et sa dette n’est pas la dette "
        "négociable."
    ),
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
    """Round to the decimals that the tables show, for each comparison of a text."""
    return (
        values.round(SHOWN_DECIMALS)
        if isinstance(values, pd.Series)
        else round(values, SHOWN_DECIMALS)
    )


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


def drawn_values(frame: pd.DataFrame, *, forecast: bool = False) -> list[tuple[int, float]]:
    """Return the measured years of a series and their values, or its forecast ones."""
    kept = frame[frame["forecast"] == forecast]
    return list(zip(kept["year"], kept["value"], strict=True))


def forecast_year_list(*frames: pd.DataFrame) -> list[int]:
    """Return the forecast years of the series, or none when they have none."""
    return sorted({int(year) for frame in frames for year in frame[frame["forecast"]]["year"]})


def chart_note(frame: pd.DataFrame, look: str, threshold: float) -> str:
    """Return the line under a chart that says whose threshold it draws, and its forecast years."""
    limit = (
        "Le trait pointillé est le seuil du traité de Maastricht : "
        f"{number(threshold, 0)} points de PIB."
    )
    years = forecast_year_list(frame)
    if not years:
        return limit
    return f"{limit} En {look} : prévisions de la Commission européenne, {year_list(years)}."


def measured(
    frame: pd.DataFrame,
    read: Callable[..., Reading] = reading,
    subject: str = "",
    after: str = "",
) -> Reading:
    """Return the reading of a series in points of GDP: its measured years, never a forecast.

    Args:
        frame: The years of the series, from `series`.
        read: What makes the reading: `reading`, or `balance_reading` for a balance.
        subject: The series that the sentence speaks of, when the chart draws several.
        after: What the reader must know of the measured years, as a whole sentence.
    """
    known, forecast = frame[~frame["forecast"]], frame[frame["forecast"]]["year"]
    later = "" if forecast.empty else f"Des prévisions ensuite, jusqu’en {forecast.max()}."
    return read(
        by_year(zip(known["year"], known["value"], strict=True)),
        lambda value: points(value, SHOWN_DECIMALS),
        subject=subject,
        after=" ".join(filter(None, (after, later))),
    )


def below_threshold(frame: pd.DataFrame) -> str:
    """Return the count of the measured years whose balance, as shown, is under the threshold."""
    known = frame[~frame["forecast"]]
    if known.empty:
        return ""
    count = int((shown(known["value"]) < -MAASTRICHT_DEFICIT).sum())
    return (
        f"Le solde public est plus bas que {number(-MAASTRICHT_DEFICIT, 0)} points de PIB dans "
        f"{count} des {len(known)} années constatées de {known['year'].min()} à "
        f"{known['year'].max()}."
    )


def debt_chart(rows: pd.DataFrame) -> tuple[Chart, pd.DataFrame]:
    """Return the chart of the public debt in points of GDP, and the series that it draws."""
    pct = series(rows, "gross_debt", GENERAL, "pct_gdp")
    eur = series(rows, "gross_debt", GENERAL, "eur")
    net = series(rows, "net_debt", GENERAL, "eur")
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
        year_lines(
            Series(drawn_values(pct), "debt", forecast=drawn_values(pct, forecast=True)),
            unit="Points de PIB",
            references=(Reference(MAASTRICHT_DEBT, "Seuil : 60"),),
            marks=(CREDIT_LYONNAIS,),
        ),
        table=table,
        system=WORLD,
        sources=(INSEE, COMMISSION),
        readings=(measured(pct, partial(reading, extremes=BOTH)),),
        note=chart_note(pct, "tirets", MAASTRICHT_DEBT),
        file=FILE,
    )
    return drawn, pct


def deficit_chart(rows: pd.DataFrame) -> tuple[Chart, pd.DataFrame]:
    """Return the chart of the public balance in points of GDP, and the series that it draws."""
    pct = series(rows, "net_lending", GENERAL, "pct_gdp")
    eur = series(rows, "net_lending", GENERAL, "eur")
    later = drawn_values(pct, forecast=True)
    table = Table(
        "Année",
        (Column("Solde (points de PIB)", 1), Column("Solde (Md€)", 1), Column("Nature")),
        wide_rows({"pct": pct, "eur": eur}, with_nature=True),
    )
    drawn = chart(
        "solde-public",
        "Solde public de chaque année, négatif pour un déficit",
        gap_bars(
            drawn_values(pct),
            "balance",
            unit="Points de PIB",
            forecast=later,
            references=(Reference(-MAASTRICHT_DEFICIT, f"Seuil : {MINUS_SIGN}3"),),
        ),
        table=table,
        system=WORLD,
        sources=(COMMISSION,),
        readings=(measured(pct, balance_reading, after=below_threshold(pct)),),
        key=forecasts("balance") if later else (),
        note=chart_note(pct, "contour", -MAASTRICHT_DEFICIT),
        file=FILE,
    )
    return drawn, pct


def sub_sector_charts(rows: pd.DataFrame) -> tuple[tuple[Chart, ...], Table]:
    """Return one chart for each sub-sector, on one scale, and the table that they share.

    The three sub-sectors add up to general government, whose column leads the table.
    """
    total = series(rows, "net_lending", GENERAL, "pct_gdp")
    frames = {sector: series(rows, "net_lending", sector, "pct_gdp") for sector in SUB_SECTORS}
    every = [value for frame in frames.values() for value in frame["value"]]
    ends = (min(0.0, *every), max(0.0, *every))
    kept = set().union(*(set(frame["year"]) for frame in frames.values()))
    total = total[total["year"].isin(kept)]
    names = {sector: SUB_SECTORS[sector] for sector in frames}
    table = Table(
        "Année",
        (
            Column("Ensemble des administrations publiques (points de PIB)", 1),
            *(Column(f"{name} (points de PIB)", 1) for name in names.values()),
        ),
        wide_rows({"total": total, **{names[s]: frame for s, frame in frames.items()}}, False),
        caption=(
            "Solde public de l’ensemble des administrations publiques et de ses trois "
            "sous-secteurs, en points de PIB, négatif pour un déficit "
            f"({WORLD})"
        ),
    )
    drawn = []
    for sector, frame in frames.items():
        later = drawn_values(frame, forecast=True)
        drawn.append(
            chart(
                SUB_SECTOR_CHARTS[sector],
                f"Solde public des {names[sector].lower()}",
                gap_bars(
                    drawn_values(frame),
                    "balance",
                    unit="Points de PIB",
                    forecast=later,
                    ends=ends,
                ),
                table=table,
                system=WORLD,
                sources=(INSEE,),
                readings=(measured(frame, balance_reading),),
                key=forecasts("balance") if later else (),
                file=FILE,
            )
        )
    return tuple(drawn), table


def state_odac_charts(rows: pd.DataFrame) -> tuple[Chart, Chart]:
    """Split central government into the State and the ODAC: the balance, then the debt.

    The two charts hold `state` and `odac` only, never `S1311`, their sum. The State is drawn in
    the colour of the concept, the ODAC in the comparison grey.
    """
    specs: list[tuple[str, Concept, str, str, tuple[YearMark, ...]]] = [
        ("net_lending", "balance", "etat-et-odac-solde", "Solde de l’État et des ODAC", ()),
        (
            "gross_debt",
            "debt",
            "etat-et-odac-dette",
            "Dette de l’État et des ODAC au sens de Maastricht",
            (CREDIT_LYONNAIS,),
        ),
    ]
    drawn = []
    for indicator, concept, name, title, marks in specs:
        state = series(rows, indicator, "state", "eur")
        odac = series(rows, indicator, "odac", "eur")
        table = Table(
            "Année",
            (Column("État (Md€)", 1), Column("ODAC (Md€)", 1)),
            wide_rows({"state": state, "odac": odac}, with_nature=False),
        )
        drawn.append(
            chart(
                name,
                title,
                year_lines(
                    (
                        Series(drawn_values(state), concept, "État"),
                        Series(drawn_values(odac), "comparison", "ODAC"),
                    ),
                    unit="Milliards d’euros",
                    marks=marks,
                ),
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
            )
        )
    balance, debt = drawn
    return balance, debt


def provisional_year(rows: pd.DataFrame, last: int | None) -> Paragraph:
    """Say that the last measured year is provisional, and what an earlier publication gave.

    The note of the Insee is about `PROVISIONAL_YEAR`. A later year is named before it.

    Args:
        rows: The rows of the mart.
        last: The last measured year of the page, or None when it has none.
    """
    earlier = series(rows, "net_lending", GENERAL, "eur").set_index("year")["value"]
    against = (
        f", contre {number(-earlier[PROVISIONAL_YEAR], 1)} ici"
        if PROVISIONAL_YEAR in earlier.index
        else ""
    )
    newer = (
        f"Les chiffres de {last}, les derniers publiés, peuvent changer. "
        if last is not None and last > PROVISIONAL_YEAR
        else ""
    )
    return Paragraph(
        f"Non. {newer}Selon l’Insee, au 28 août 2026, ",
        Link(
            f"les chiffres de {PROVISIONAL_YEAR} sont provisoires et ceux de "
            f"{PROVISIONAL_YEAR - 1} semi-définitifs",
            INSEE_PROVISIONAL_URL,
        ),
        " : un chiffre publié plus tôt peut différer, par exemple ",
        Link("152,5 milliards d’euros", INSEE_MAY_URL),
        f" pour le déficit de {PROVISIONAL_YEAR} en mai 2026{against}.",
    )


def forecast_caveat(debt: pd.DataFrame, deficit: pd.DataFrame) -> Paragraph:
    """Say that a forecast year is not a result, and how each chart draws it."""
    return Paragraph(
        f"Non. {period(forecast_year_list(debt, deficit))}, les chiffres sont des prévisions de la "
        "Commission européenne : la dette les trace en tirets et le solde en contour, et ce ne "
        "sont pas des constats."
    )


def caveats(rows: pd.DataFrame, debt: pd.DataFrame, deficit: pd.DataFrame) -> BeforeComparing:
    """Return the block « Avant de comparer »: the budget, the last year, the forecasts."""
    last = max(
        (int(year) for frame in (debt, deficit) for year in frame[~frame["forecast"]]["year"]),
        default=None,
    )
    asked = [
        Caveat("Ces chiffres sont-ils ceux du budget de l’État ?", NOT_THE_BUDGET),
        Caveat("Le dernier chiffre mesuré est-il définitif ?", (provisional_year(rows, last),)),
    ]
    if forecast_year_list(debt, deficit):
        asked.append(
            Caveat("Une prévision est-elle un résultat ?", (forecast_caveat(debt, deficit),))
        )
    return BeforeComparing(tuple(asked))


def sources_fold(rows: pd.DataFrame) -> Fold:
    """Return the fold on who publishes each series, and where the source changes."""
    return Fold(
        "D’où viennent les séries, et où la source change pour les prévisions.",
        (
            Paragraph(
                "Les chiffres viennent de l’Insee, sauf le solde de l’ensemble des "
                "administrations publiques et les années de prévision, qui viennent de la "
                "Commission européenne (",
                Link("AMECO", AMECO_URL),
                "). Pour le solde, la série est celle de la Commission européenne (",
                Code("ameco-net-lending"),
                ") : l’Insee publie aussi le solde des années constatées, et la page garde celui "
                "d’AMECO pour que la série n’ait qu’un producteur.",
            ),
            Paragraph(
                "La dette publique est la dette de l’ensemble des administrations publiques au "
                "31 décembre, au sens du traité de Maastricht. Chaque année que l’Insee donne "
                "vient de sa série (",
                Code("insee-debt-sector"),
                ") ; pour les années suivantes, c’est celle de la Commission européenne (",
                Code("ameco-gross-debt"),
                "). De 1978 à 1994, AMECO donne d’autres montants en euros que l’Insee. La dette "
                "nette, que le tableau donne en milliards d’euros depuis 1995, est la dette "
                "brute ",
                Link(
                    "moins les dépôts, les crédits et les titres de créance négociables que les "
                    "administrations publiques détiennent sur les autres secteurs",
                    INSEE_DEFINITIONS_URL,
                ),
                " (",
                Code("insee-net-debt"),
                ").",
            ),
            Paragraph(
                "Les années avant 2019 sont calculées par l’Insee en base 2020 par rétropolation, "
                "une méthode qui prolonge vers le passé les séries de la nouvelle base (",
                Link("fiche méthodologique n° 17", BACK_CAST_URL),
                "). Les séries commencent en 1978 : de 1959 à 1977, dans le fichier de l’Insee sur "
                "le déficit, l’État et les organismes divers d’administration centrale (ODAC), "
                "additionnés, ne donnent pas le total des administrations centrales.",
            ),
        ),
    )


def sub_sector_fold(table: Table) -> Fold:
    """Return the fold with the table of the three sub-sectors and the sum of its columns."""
    return Fold(
        "Le tableau des trois sous-secteurs, avec le total de l’ensemble des administrations "
        "publiques.",
        (
            Paragraph(
                "Les administrations centrales (l’État et les organismes divers d’administration "
                "centrale), les administrations locales et les administrations de sécurité "
                "sociale s’additionnent pour donner l’ensemble des administrations publiques, à "
                "l’arrondi près, et la première colonne du tableau donne cet ensemble. Sources : "
                "l’Insee (",
                Code("insee-deficit-sector"),
                ") pour les trois sous-secteurs et la Commission européenne (",
                Code("ameco-net-lending"),
                ") pour l’ensemble.",
            ),
            table,
        ),
    )


def state_odac_fold(rows: pd.DataFrame) -> Fold:
    """Explain the State and the ODAC, with the year of the largest surplus of the ODAC."""
    balance = {
        sector: series(rows, "net_lending", sector, "eur").set_index("year")["value"].to_dict()
        for sector in ("state", "odac", "S1311")
    }
    odac = balance["odac"]
    year = max(odac, key=lambda each: odac[each], default=None)
    example: tuple[str, ...] = ()
    if year is not None and shown(odac[year]) > 0 and year in balance["S1311"]:
        example = (
            f" Le déficit de l’État peut être plus grand que celui des administrations centrales, "
            f"parce que les ODAC peuvent être en excédent : en {year}, l’État est à "
            f"{signed(balance['state'][year])}, les administrations centrales à "
            f"{signed(balance['S1311'][year])} et les ODAC à {signed(odac[year])} milliards "
            "d’euros.",
        )
    return Fold(
        "Ce que sont les ODAC, et pourquoi le déficit de l’État peut dépasser celui des "
        "administrations centrales.",
        (
            Paragraph(
                "Les administrations centrales se partagent entre l’État et les ",
                Link(
                    "organismes divers d’administration centrale (ODAC) : des organismes à "
                    "compétence spécialisée au niveau national, contrôlés et financés "
                    "majoritairement par l’État",
                    INSEE_DEFINITIONS_URL,
                ),
                f".{''.join(example)} Source : l’Insee (",
                Code("insee-deficit-sector"),
                " et ",
                Code("insee-debt-sector"),
                ").",
            ),
        ),
    )


def credit_lyonnais_fold(rows: pd.DataFrame) -> Fold | None:
    """Return the fold on the 1995 rescue, or nothing when the mart lacks the year."""
    debt = series(rows, "gross_debt", "odac", "eur").set_index("year")["value"]
    balance = series(rows, "net_lending", "odac", "eur").set_index("year")["value"]
    year = CREDIT_LYONNAIS.year
    if year - 1 not in debt.index or year not in debt.index or year not in balance.index:
        return None
    before, after, result = debt[year - 1], debt[year], balance[year]
    kind = "un déficit" if shown(result) < 0 else "un excédent"
    epfr = EPFR_DEBT_FRANCS / FRANCS_PER_EURO
    return Fold(
        f"Le sauvetage du Crédit lyonnais en {year}, qui marque les deux graphiques de dette.",
        (
            Paragraph(
                f"En {year}, la dette des ODAC passe de {number(before, 1)} à {number(after, 1)} "
                f"milliards d’euros, soit {number(after - before, 1)} de plus, pour "
                f"{kind} des ODAC de {number(abs(result), 1)} milliards d’euros cette année-là. "
                "La ",
                Link("loi n° 95-1251 du 28 novembre 1995", LAW_URL),
                " a créé l’Établissement public de financement et de restructuration (EPFR) pour "
                "le sauvetage du Crédit lyonnais, et l’Insee ",
                Link("classe l’EPFR parmi les ODAC", EPFR_ODAC_URL),
                ". L’Insee donne par ailleurs la dette de l’EPFR et du Consortium de réalisation "
                "(CDR), les deux structures de défaisance du Crédit lyonnais (elles reprennent "
                "des actifs douteux) : ",
                Link(
                    f"{number(EPFR_DEBT_FRANCS, 0)} milliards de francs fin {year}, soit "
                    f"{number(epfr, 1)} milliards d’euros",
                    EPFR_DEBT_URL,
                ),
                f" (Économie et Statistique n° 321-322, 1999 ; {number(FRANCS_PER_EURO, 5)} "
                "francs pour un euro). L’Insee ajoute cette dette à la dette publique dès 1995. "
                "Les deux montants ne s’additionnent pas et ne se soustraient pas : l’un est la "
                "hausse de la dette des ODAC dans la base 2020 de ce graphique, l’autre la dette "
                "de ces deux structures dans les comptes de la base 1995.",
            ),
        ),
    )


def summary(deficit: pd.DataFrame, debt: pd.DataFrame, drawn: Chart) -> Summary | None:
    """Return the answer of the page and its drawing: the last measured balance and debt."""
    known_deficit, known_debt = deficit[~deficit["forecast"]], debt[~debt["forecast"]]
    if known_deficit.empty or known_debt.empty:
        return None
    balance, level = known_deficit.iloc[-1], known_debt.iloc[-1]
    balance_year, debt_year = int(balance["year"]), int(level["year"])
    value = float(balance["value"])
    name = by_sign("le déficit public", "l’excédent public", "le solde public")(shown(value))
    amount = "nul" if shown(value) == 0 else f"de {number(abs(value), 1)} % du PIB"
    share = f"{number(level['value'], 1)} % du PIB"
    debt_text = (
        f" et la dette publique de {share}"
        if balance_year == debt_year
        else f" ; en {debt_year}, la dette publique est de {share}"
    )
    provisional = (
        ", chiffres provisoires" if max(balance_year, debt_year) >= PROVISIONAL_YEAR else ""
    )
    return Summary(
        f"En {balance_year}, {name} (ensemble des administrations publiques) est {amount}"
        f"{debt_text}{provisional}. Ces chiffres viennent de la comptabilité nationale : ils ne "
        "s’ajoutent pas à ceux du budget de l’État.",
        (
            small_lines(
                Series(drawn_values(debt), "debt", forecast=drawn_values(debt, forecast=True)),
                "Dette publique",
                unit="% du PIB",
                system=WORLD,
                last=f"{share} en {debt_year}",
            ),
        ),
        exhibits=(drawn,),
    )


def page_content(mart: Mart) -> Content:
    rows = mart.rows
    debt_drawn, debt = debt_chart(rows)
    deficit_drawn, deficit = deficit_chart(rows)
    sub_sectors, sub_sector_table = sub_sector_charts(rows)
    state_balance, state_debt = state_odac_charts(rows)
    lyonnais = credit_lyonnais_fold(rows)
    return Content(
        sections=(
            Section("La dette publique", (debt_drawn,)),
            Section("Le solde public", (deficit_drawn,)),
            Section(
                "Les trois sous-secteurs",
                (*sub_sectors, sub_sector_fold(sub_sector_table)),
            ),
            Section(
                "L’État et les organismes divers d’administration centrale",
                (
                    state_balance,
                    state_debt,
                    state_odac_fold(rows),
                    *((lyonnais,) if lyonnais is not None else ()),
                ),
            ),
        ),
        closing=(caveats(rows, debt, deficit), sources_fold(rows)),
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
        summary=summary(deficit, debt, debt_drawn),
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
    description=(
        "La dette et le solde de toutes les administrations publiques, et pas seulement de l’État."
    ),
    content=content,
    marts=(MART,),
    method=MethodPage.COMMON_RULES,
)
