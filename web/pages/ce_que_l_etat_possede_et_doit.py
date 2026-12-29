"""Page « Patrimoine et dettes de l’État »: four series, each in its own chart and its own world.

The balance sheet is general accounting of the State, at 31 December; the interest is budget
accounting of the State, by year; the negotiable debt and the market rate are in no accounting world
and are monthly (`docs/tests_common_rules.md`, « Three accounting worlds, never in one chart »). So
there is one chart, one table and one download for each mart, and no chart holds two of them.
"""

from typing import Any, NamedTuple

import altair as alt
import pandas as pd

from web.amounts import billions, by_sign, in_md, md
from web.charts import chart, fill, five_years, label, look, zero_line
from web.marts import NOT_PUBLISHED
from web.model import (
    Block,
    Chart,
    Cite,
    Column,
    Content,
    Download,
    Fact,
    JsOnly,
    KeyFigure,
    KeyPoint,
    Link,
    MartRef,
    Marts,
    MethodPage,
    Page,
    PageLink,
    Paragraph,
    Row,
    Section,
    Table,
)
from web.pages import administrations_publiques
from web.pages.rules.wording import INSEE
from web.readings import BOTTOM, Amount, by_year, reading
from web.state_budget import CREDITS_SOURCES, WORLD
from web.typography import MONTHS, number

BALANCE = MartRef(
    "finance", "state_balance_totals", ("year", "section", "line_label", "amount_eur")
)
DEBT = MartRef("finance", "state_negotiable_debt", ("year", "month", "amount_eur"))
INTEREST = MartRef("finance", "state_debt_interest", ("year", "amount_eur"))
RATE = MartRef("finance", "long_term_rate_monthly", ("year", "month", "rate_pct"))

BILLION = 1e9
BAR: dict[str, Any] = fill("spending")

SENATE_REPORT = Link(
    "commission des finances du Sénat",
    "https://www.senat.fr/rap/l25-736-213/l25-736-213_mono.html",
)
BUDGET_DOCUMENT = Link(
    "projet annuel de performances 2027, Engagements financiers de l’État, page 40",
    "https://www.assemblee-nationale.fr/dyn/contenu/visualisation/1128231/file/"
    "PAP%202027%20-%20Engagements%20financiers%20de%20l%27Etat.pdf",
)
EUROSTAT_RATE = Link(
    "critère de Maastricht, Eurostat",
    "https://ec.europa.eu/eurostat/databrowser/view/irt_lt_mcby_m/default/table",
)
INTRO = Paragraph(
    "La page donne quatre séries, chacune dans son graphique, parce qu’elles ne se mesurent pas "
    "de la même façon. Le bilan vient de la comptabilité générale de l’État : ce qu’il possède "
    "(l’actif) et ce qu’il doit (le passif) au 31 décembre, quelle que soit la date de paiement ; "
    "la situation nette est l’actif moins le passif. La charge de la dette vient de la "
    "comptabilité budgétaire de l’État : ce que le budget exécuté compte dans l’année. La dette "
    "négociable et le taux de marché ne viennent ni de l’une ni de l’autre, et ils sont mensuels. "
    "Une série d’une comptabilité ne sert pas à vérifier une série d’une autre. Les séries ne "
    "commencent pas la même année : le bilan en 2006, la dette négociable en janvier 2009, la "
    "charge de la dette en 2010 (premier fichier d’exécution par programme que ce site reprend), "
    "et le taux de marché est gardé depuis janvier 2006, début du bilan."
)
TAX_POWER = Paragraph(
    "Le droit de prélever l’impôt n’est pas un actif du bilan. Une situation nette négative ne se "
    "lit donc pas comme celle d’une entreprise dont les fonds propres seraient négatifs : l’État "
    "garde la ressource que sont ses recettes futures, que le bilan ne compte pas."
)
TABLE_NOTE = Paragraph(
    "Le tableau donne le dernier mois de chaque année",
    JsOnly(" ; le fichier CSV donne tous les mois"),
    ".",
)
DEBT_WORLD = Paragraph(
    "La dette négociable est la somme des titres que l’État a émis et n’a pas remboursés, au "
    "dernier jour de chaque mois (série de l’Agence France Trésor, reprise par l’Insee). Pour les "
    "titres indexés sur l’inflation, elle comprend la hausse du capital déjà acquise à cette date "
    "(",
    BUDGET_DOCUMENT,
    "). Cette série ne vient ni de la comptabilité générale ni de la comptabilité budgétaire. Les "
    "mêmes titres sont aussi dans le passif du bilan, comptés avec d’autres règles : les deux "
    "montants ne s’ajoutent pas. La dette négociable n’est pas non plus la dette publique de "
    "l’ensemble des administrations publiques, que montre la page « ",
    PageLink(administrations_publiques.PAGE.title, administrations_publiques.PAGE.path),
    " » : la page ne les compare pas.",
)
INTEREST_DEFINITIONS = Paragraph(
    "La charge de la dette est le programme 117 « Charge de la dette et trésorerie de l’État » du "
    "budget de l’État. Un programme regroupe les crédits d’une action de l’État, et plusieurs "
    "programmes forment une mission, ici « Engagements financiers de l’État ». La page compte "
    "les crédits de paiement (ce que l’État peut payer dans l’année) qui ont été exécutés, "
    "c’est-à-dire dépensés."
)
INTEREST_PROVISION = Paragraph(
    "Le montant de chaque année ne compte pas que des intérêts payés : il contient aussi une "
    "provision pour la hausse, avec l’inflation, du capital à rembourser des titres indexés, qui "
    "n’est pas décaissée dans l’année (6,9 Md€ en 2024 et 4,9 Md€ en 2025, selon la ",
    SENATE_REPORT,
    ").",
)
INTEREST_NOTE = Paragraph(
    "La ligne « Charges de la dette de l’Etat » des textes de loi contient aussi la dette de SNCF "
    "Réseau (programme 355 : 817,1 millions d’euros dépensés en 2024), que ce graphique ne montre "
    "pas."
)
RATE_NOTE = Paragraph(
    "Le taux de marché à long terme est le prix d’un nouvel emprunt de l’État à long terme (",
    EUROSTAT_RATE,
    "). Ce n’est pas le taux que l’État paie sur l’ensemble de sa dette : celle-ci a été émise "
    "pendant de nombreuses années, à d’autres taux.",
)


def known_billions(value: float) -> float:
    """Return an amount of euros that the mart gives, in billions (`billions` also takes None)."""
    in_billions = billions(value)
    assert in_billions is not None
    return in_billions


def month_name(year: int, month: int) -> str:
    return f"{MONTHS[month - 1]} {year}"


class BalanceYear(NamedTuple):
    """The three totals of the balance sheet of one year, in euros."""

    year: int
    assets: float
    liabilities: float
    net_position: float


class YearValue(NamedTuple):
    year: int
    value: float


class MonthValue(NamedTuple):
    year: int
    month: int
    value: float

    @property
    def name(self) -> str:
        return month_name(self.year, self.month)


def balance_years(rows: pd.DataFrame) -> list[BalanceYear]:
    """Return the totals of each year, from the rows of `state_balance_totals`."""
    amounts: dict[int, dict[str, float]] = {}
    for year, section, amount in zip(
        rows["year"], rows["section"], rows["amount_eur"], strict=True
    ):
        amounts.setdefault(int(year), {})[str(section)] = float(amount)
    return [
        BalanceYear(year, found["assets"], found["liabilities"], found["net_position"])
        for year, found in sorted(amounts.items())
    ]


def year_values(rows: pd.DataFrame) -> list[YearValue]:
    """Return the rows of `state_debt_interest` by year, in euros."""
    pairs = zip(rows["year"], rows["amount_eur"], strict=True)
    return sorted(YearValue(int(year), float(amount)) for year, amount in pairs)


def month_values(rows: pd.DataFrame, column: str) -> list[MonthValue]:
    """Return a monthly series, sorted by month."""
    triples = zip(rows["year"], rows["month"], rows[column], strict=True)
    return sorted(MonthValue(int(year), int(month), float(value)) for year, month, value in triples)


def last_month_of_each_year(months: list[MonthValue]) -> list[MonthValue]:
    """Return the last month of each year of a monthly series, which the tables show."""
    last: dict[int, MonthValue] = {}
    for item in months:
        last[item.year] = item
    return list(last.values())


def balance_chart(years: list[BalanceYear]) -> Chart:
    names = {"assets": "Actif", "liabilities": "Passif", "net_position": "Situation nette"}
    long = pd.DataFrame(
        [
            {"year": item.year, "section": section, "series": name, "amount": billions(amount)}
            for item in years
            for (section, name), amount in zip(
                names.items(), (item.assets, item.liabilities, item.net_position), strict=True
            )
        ]
    )
    first, last = years[0].year, years[-1].year
    base = alt.Chart(long, width="container").encode(
        x=alt.X(
            "year:Q",
            title="Fin de l’année",
            axis=alt.Axis(format="d", values=five_years(first, last)),
            scale=alt.Scale(domain=[first, last]),
        ),
        y=alt.Y(
            "amount:Q",
            title="Milliards d’euros",
            axis=alt.Axis(format=",.0f"),
            scale=alt.Scale(padding=28),
        ),
    )

    def series(section: str, line: dict[str, Any], text: dict[str, Any]) -> Any:
        own = base.transform_filter(alt.datum.section == section)
        end = own.transform_filter(alt.datum.year == last)
        names_at_end = end.mark_text(**{"align": "right", "baseline": "bottom", "dy": -8, **text})
        return own.mark_line(**line) + names_at_end.encode(text="series:N")

    layers = (
        series("assets", {}, {})
        + series("liabilities", look("debt"), label())
        + series(
            "net_position",
            look("balance"),
            {**label(), "baseline": "top", "dy": 8},
        )
        + zero_line()
    ).properties(height=380)
    table = Table(
        "Fin de l’année",
        (Column("Actif (Md€)", 1), Column("Passif (Md€)", 1), Column("Situation nette (Md€)", 1)),
        tuple(
            Row(
                str(item.year),
                (billions(item.assets), billions(item.liabilities), billions(item.net_position)),
            )
            for item in years
        ),
    )
    return chart(
        "bilan",
        "Bilan de l’État au 31 décembre : actif, passif et situation nette",
        layers,
        table=table,
        system="comptabilité générale de l’État",
        sources=("DGFiP (compte général de l’État)",),
        readings=(
            reading(
                [(f"fin {item.year}", item.net_position) for item in years],
                in_md,
                subject="situation nette",
                extremes=BOTTOM,
                meaning=by_sign(
                    "un passif plus grand que l’actif",
                    "un actif plus grand que le passif",
                    "un actif égal au passif",
                ),
            ),
        ),
        file="bilan",
    )


def monthly_chart(
    months: list[MonthValue],
    *,
    name: str,
    title: str,
    axis_title: str,
    axis_format: str,
    style: dict[str, Any],
    column: Column,
    scale: float,
    system: str,
    source: str,
    date: str,
    amount: Amount,
    zero: bool = False,
) -> Chart:
    drawn = pd.DataFrame(
        [
            {
                "date": pd.Timestamp(year=item.year, month=item.month, day=1),
                "amount": item.value / scale,
            }
            for item in months
        ]
    )
    line = (
        alt.Chart(drawn, width="container")
        .mark_line(**style)
        .encode(
            x=alt.X("date:T", title="Mois", axis=alt.Axis(format="%Y")),
            y=alt.Y("amount:Q", title=axis_title, axis=alt.Axis(format=axis_format)),
        )
        .properties(height=340)
    )
    if zero:
        line = line + zero_line()
    table = Table(
        "Dernier mois de l’année",
        (column,),
        tuple(Row(item.name, (item.value / scale,)) for item in last_month_of_each_year(months)),
    )
    return chart(
        name,
        title,
        line,
        table=table,
        system=system,
        sources=(source,),
        readings=(reading([(f"{date} {item.name}", item.value) for item in months], amount),),
        file=name,
    )


def debt_chart(months: list[MonthValue]) -> Chart:
    return monthly_chart(
        months,
        name="dette-negociable",
        title="Dette négociable de l’État à la fin de chaque mois",
        axis_title="Milliards d’euros",
        axis_format=",.0f",
        style={},
        column=Column("Dette négociable (Md€)", 1),
        scale=BILLION,
        system="série de l’Agence France Trésor",
        source=INSEE,
        date="fin",
        amount=in_md,
    )


def rate_chart(months: list[MonthValue]) -> Chart:
    return monthly_chart(
        months,
        name="taux-long-terme",
        title="Taux de marché à long terme de la France, chaque mois",
        axis_title="Pour cent par an",
        axis_format=",.1f",
        style={},
        column=Column("Taux de marché à long terme (%)", 2),
        scale=1.0,
        system="série d’Eurostat",
        source="Eurostat",
        date="en",
        amount=lambda rate: f"{number(rate, 2)} %",
        zero=True,
    )


def interest_chart(years: list[YearValue]) -> Chart:
    drawn = pd.DataFrame([{"year": item.year, "amount": billions(item.value)} for item in years])
    bars = (
        alt.Chart(drawn, width="container")
        .mark_bar(**BAR)
        .encode(
            x=alt.X(
                "year:O",
                title="Année",
                axis=alt.Axis(labelAngle=0, values=five_years(years[0].year, years[-1].year)),
            ),
            y=alt.Y("amount:Q", title="Milliards d’euros", axis=alt.Axis(format=",.0f")),
        )
        .properties(height=320)
    )
    table = Table(
        "Année",
        (Column("Charge de la dette (Md€)", 1),),
        tuple(Row(str(item.year), (billions(item.value),)) for item in years),
    )
    return chart(
        "charge-de-la-dette",
        "Charge de la dette de l’État dans le budget exécuté : crédits de paiement du programme "
        "117",
        bars,
        table=table,
        system=WORLD,
        sources=CREDITS_SOURCES,
        readings=(reading(by_year((item.year, item.value) for item in years), in_md),),
        file="charge-de-la-dette",
    )


def balance_point(years: list[BalanceYear], drawn: Chart) -> KeyPoint:
    last = years[-1]
    return KeyPoint(
        f"Fin {last.year}, l’État possède {md(last.assets)} Md€ et doit "
        f"{md(last.liabilities)} Md€ : sa situation nette est de "
        f"{md(last.net_position)} Md€ (comptabilité générale de l’État, ",
        Cite(drawn),
        ").",
    )


def debt_point(months: list[MonthValue], drawn: Chart) -> KeyPoint | None:
    decembers = {item.year: item.value for item in months if item.month == 12}
    if not decembers:
        return None
    year = max(decembers)
    if year - 1 not in decembers:
        return None
    change = decembers[year] - decembers[year - 1]
    way = "augmenté" if change > 0 else "diminué"
    return KeyPoint(
        f"En {year}, la dette négociable de l’État a {way} de {md(abs(change))} Md€ (",
        Cite(drawn),
        ").",
    )


def interest_point(years: list[YearValue], drawn: Chart) -> KeyPoint:
    low = min(years, key=lambda item: item.value)
    high = max(years, key=lambda item: item.value)
    last = years[-1]
    return KeyPoint(
        "La charge de la dette dans le budget exécuté (programme 117) est de "
        f"{md(last.value)} Md€ en {last.year}. Depuis {years[0].year}, le plus bas est "
        f"{md(low.value)} Md€ en {low.year} et le plus haut {md(high.value)} Md€ "
        f"en {high.year} (",
        Cite(drawn),
        ").",
    )


def rate_point(months: list[MonthValue], drawn: Chart) -> KeyPoint:
    top = max(months, key=lambda item: item.value)
    return KeyPoint(
        "Le taux de marché à long terme, le prix d’un nouvel emprunt, a atteint "
        f"{number(top.value, 2)} % en {top.name}, le plus haut depuis {months[0].name} (",
        Cite(drawn),
        ").",
    )


def key_figures(
    balance: list[BalanceYear] | None,
    debt: list[MonthValue] | None,
    interest: list[YearValue] | None,
    rate: list[MonthValue] | None,
) -> tuple[KeyFigure, ...]:
    figures: list[KeyFigure] = []
    if balance:
        last = balance[-1]
        figures.append(
            KeyFigure(
                known_billions(last.net_position),
                1,
                "Md€",
                Paragraph(
                    "La situation nette de l’État, ce qu’il possède moins ce qu’il doit, fin "
                    f"{last.year} (comptabilité générale)."
                ),
            )
        )
    if debt:
        figures.append(
            KeyFigure(
                known_billions(debt[-1].value),
                1,
                "Md€",
                Paragraph(f"La dette négociable de l’État, fin {debt[-1].name}."),
            )
        )
    if interest:
        figures.append(
            KeyFigure(
                known_billions(interest[-1].value),
                1,
                "Md€",
                Paragraph(
                    "La charge de la dette de l’État dans le budget exécuté de "
                    f"{interest[-1].year} (programme 117, comptabilité budgétaire de l’État)."
                ),
            )
        )
    if rate:
        figures.append(
            KeyFigure(
                rate[-1].value,
                2,
                "%",
                Paragraph(f"Le taux de marché à long terme de la France en {rate[-1].name}."),
            )
        )
    return tuple(figures)


def facts(
    balance: list[BalanceYear] | None,
    debt: list[MonthValue] | None,
    interest: list[YearValue] | None,
    rate: list[MonthValue] | None,
) -> tuple[Fact, ...]:
    found: list[Fact] = []
    if balance:
        found.append(Fact("Bilan de l’État", f"{balance[0].year} à {balance[-1].year}"))
    if interest:
        found.append(Fact("Charge de la dette", f"{interest[0].year} à {interest[-1].year}"))
    if debt:
        found.append(Fact("Dette négociable", f"{debt[0].name} à {debt[-1].name}"))
    if rate:
        found.append(Fact("Taux de marché", f"{rate[0].name} à {rate[-1].name}"))
    return tuple(found)


def balance_file(rows: pd.DataFrame) -> pd.DataFrame:
    """Return the file of the balance sheet: the rows of the mart, in euros."""
    kept = rows[["year", "section", "line_label", "amount_eur"]]
    kept = kept.astype({"year": "int64", "amount_eur": "float64"})
    return kept.sort_values(["year", "section"]).reset_index(drop=True)


def month_file(rows: pd.DataFrame, column: str) -> pd.DataFrame:
    kept = rows[["year", "month", column]].astype({"year": "int64", "month": "int64"})
    return kept.astype({column: "float64"}).sort_values(["year", "month"]).reset_index(drop=True)


def year_file(rows: pd.DataFrame) -> pd.DataFrame:
    kept = rows[["year", "amount_eur"]].astype({"year": "int64", "amount_eur": "float64"})
    return kept.sort_values("year").reset_index(drop=True)


def content(marts: Marts) -> Content:
    """Return the page: a section for each mart; the lead and the files, published marts only."""
    balance_mart, debt_mart, interest_mart, rate_mart = (
        marts[ref] for ref in (BALANCE, DEBT, INTEREST, RATE)
    )
    balance = balance_years(balance_mart.rows) if balance_mart else None
    debt = month_values(debt_mart.rows, "amount_eur") if debt_mart else None
    interest = year_values(interest_mart.rows) if interest_mart else None
    rate = month_values(rate_mart.rows, "rate_pct") if rate_mart else None
    drawn_balance = balance_chart(balance) if balance else None
    drawn_debt = debt_chart(debt) if debt else None
    drawn_interest = interest_chart(interest) if interest else None
    drawn_rate = rate_chart(rate) if rate else None

    points = (
        balance_point(balance, drawn_balance) if balance and drawn_balance else None,
        debt_point(debt, drawn_debt) if debt and drawn_debt else None,
        interest_point(interest, drawn_interest) if interest and drawn_interest else None,
        rate_point(rate, drawn_rate) if rate and drawn_rate else None,
    )

    def shown(drawn: Chart | None, *notes: Paragraph) -> tuple[Block, ...]:
        return (drawn, *notes) if drawn is not None else (NOT_PUBLISHED,)

    downloads = []
    if balance_mart:
        title = "Totaux du bilan de l’État de chaque année"
        downloads.append(Download("bilan", title, balance_file(balance_mart.rows), (BALANCE,)))
    if debt_mart:
        title = "Dette négociable de l’État de chaque mois"
        rows = month_file(debt_mart.rows, "amount_eur")
        downloads.append(Download("dette-negociable", title, rows, (DEBT,)))
    if interest_mart:
        title = "Charge de la dette (programme 117) de chaque année"
        rows = year_file(interest_mart.rows)
        downloads.append(Download("charge-de-la-dette", title, rows, (INTEREST,)))
    if rate_mart:
        title = "Taux de marché à long terme de chaque mois"
        rows = month_file(rate_mart.rows, "rate_pct")
        downloads.append(Download("taux-long-terme", title, rows, (RATE,)))
    return Content(
        key_figures=key_figures(balance, debt, interest, rate),
        key_points=tuple(point for point in points if point is not None),
        facts=facts(balance, debt, interest, rate),
        blocks=(INTRO,),
        sections=(
            Section("Le bilan de l’État", (*shown(drawn_balance), TAX_POWER)),
            Section("La dette négociable de l’État", (*shown(drawn_debt, TABLE_NOTE), DEBT_WORLD)),
            Section(
                "La charge de la dette dans le budget de l’État",
                (
                    *shown(drawn_interest, INTEREST_PROVISION, INTEREST_NOTE),
                    INTEREST_DEFINITIONS,
                ),
            ),
            Section("Le taux de marché à long terme", (*shown(drawn_rate, TABLE_NOTE), RATE_NOTE)),
        ),
        downloads=tuple(downloads),
    )


PAGE = Page(
    path="ce-que-l-etat-possede-et-doit.html",
    title="Patrimoine et dettes de l’État",
    heading="Que possède l’État, et combien doit-il ?",
    folder="debt",
    content=content,
    marts=(BALANCE, DEBT, INTEREST, RATE),
    method=MethodPage.COMMON_RULES,
)
