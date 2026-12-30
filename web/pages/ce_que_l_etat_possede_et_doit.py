"""Page « Patrimoine et dettes de l’État »: four series, each in its own chart and its own world.

The balance sheet is general accounting of the State, at 31 December; the interest is budget
accounting of the State, by year; the negotiable debt and the market rate are in no accounting world
and are monthly (`docs/tests_common_rules.md`, « Three accounting worlds, never in one chart »). So
there is one download for each mart, and no chart holds two of them. The balance sheet has two
charts (what the State owes and owns, then its net position) that share one table and one file.

No series has a break: each one counts the same thing in its first and its last year (one producer
and one definition; the sources list no change of perimeter).
"""

from collections.abc import Iterable
from dataclasses import replace
from typing import NamedTuple

import pandas as pd

from web.amounts import billions, by_sign, in_md, md
from web.chart_forms import Series, gap_bars, month_line, year_bars, year_lines
from web.chart_look import Concept
from web.charts import chart
from web.marts import NOT_PUBLISHED
from web.model import (
    BeforeComparing,
    Block,
    Caveat,
    Chart,
    Column,
    Content,
    Download,
    Fold,
    JsOnly,
    Link,
    MartRef,
    Marts,
    MethodPage,
    Page,
    PageLink,
    Paragraph,
    Row,
    Section,
    Summary,
    Table,
)
from web.pages import administrations_publiques
from web.pages.rules.wording import INSEE
from web.readings import BOTTOM, Amount, by_year, reading
from web.small_chart import small_lines
from web.state_budget import CREDITS_SOURCES, WORLD
from web.typography import MONTHS, list_of, number

BALANCE = MartRef(
    "finance", "state_balance_totals", ("year", "section", "line_label", "amount_eur")
)
DEBT = MartRef("finance", "state_negotiable_debt", ("year", "month", "amount_eur"))
INTEREST = MartRef("finance", "state_debt_interest", ("year", "amount_eur"))
RATE = MartRef("finance", "long_term_rate_monthly", ("year", "month", "rate_pct"))

BILLION = 1e9
GENERAL_ACCOUNTING = "comptabilité générale de l’État"
BALANCE_FILE = "bilan"
"""The name of the download that holds the values of the two charts of the balance sheet."""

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
CERTIFICATION_2006 = Link(
    "Cour des comptes, certification des comptes de l’État de 2006, paragraphe I.5",
    "https://www.vie-publique.fr/files/rapport/pdf/074000373.pdf",
)
DEBT_BULLETIN = Link(
    "bulletin de septembre 2026, page 3",
    "https://www.aft.gouv.fr/files/medias-aft/7_Publications/7.2_BM/"
    "436_Bulletin%20mensuel%20septembre%202026.pdf#page=3",
)
FIRST_BALANCE = (
    " Le bilan de 2006 est le premier qui suit les règles comptables des entreprises, adaptées à "
    "l’État (",
    CERTIFICATION_2006,
    ") : les bilans d’avant suivent d’autres règles et ne s’y comparent pas directement.",
)
"""The first year of the series is also the first one of its rules, so its opening is no break."""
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
DEBT_DEFINITION = Paragraph(
    "La dette négociable est la somme des titres que l’État a émis et n’a pas remboursés, au "
    "dernier jour de chaque mois (série de l’Agence France Trésor, reprise par l’Insee). Pour les "
    "titres indexés sur l’inflation, elle comprend la hausse du capital déjà acquise à cette date "
    "(",
    BUDGET_DOCUMENT,
    "). Cette série ne vient ni de la comptabilité générale ni de la comptabilité budgétaire.",
)
DEBT_BULLETINS_NOTE = Paragraph(
    "Pendant une partie des années 2024, 2025 et 2026, cette série dépasse d’environ 20 milliards "
    "d’euros le total que l’Agence France Trésor donne dans ses bulletins mensuels (par exemple à "
    "la fin d’août 2026 : ",
    DEBT_BULLETIN,
    "). Les deux montants sont égaux à la fin de 2024, à la fin de janvier et de décembre 2025, et "
    "à la fin de septembre et d’octobre 2026.",
)
"""The months compared are in the traps of the source `insee-state-debt`. No document that was read
gives the cause, so the note gives none."""
DEBT_NOT_PUBLIC = Paragraph(
    "Non. La dette négociable est la dette en titres de l’État seul. La dette publique est celle "
    "de l’ensemble des administrations publiques, que montre la page « ",
    PageLink(administrations_publiques.PAGE.title, administrations_publiques.PAGE.path),
    " » : la page ne les compare pas. Les mêmes titres sont aussi dans le passif du bilan, comptés "
    "avec d’autres règles : les deux montants ne s’ajoutent pas.",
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


def balance_table(years: list[BalanceYear]) -> Table:
    """Return the three totals of each year, the newest year first, for the two charts."""
    return Table(
        "Fin de l’année",
        (Column("Actif (Md€)", 1), Column("Passif (Md€)", 1), Column("Situation nette (Md€)", 1)),
        tuple(
            Row(
                str(item.year),
                (billions(item.assets), billions(item.liabilities), billions(item.net_position)),
            )
            for item in reversed(years)
        ),
        caption=(
            f"Totaux du bilan de l’État au 31 décembre, de {years[0].year} à {years[-1].year}, "
            f"en milliards d’euros ({GENERAL_ACCOUNTING})"
        ),
    )


def balance_series(years: list[BalanceYear]) -> tuple[Series, Series]:
    """Return what the State owes (the thick line) and what it owns (the thin one)."""
    return (
        Series([(item.year, billions(item.liabilities)) for item in years], "debt", "Passif"),
        Series([(item.year, billions(item.assets)) for item in years], "comparison", "Actif"),
    )


def owes_and_owns_chart(years: list[BalanceYear], table: Table) -> Chart:
    last = years[-1]
    return chart(
        "bilan",
        "Ce que l’État doit (passif) et possède (actif) au 31 décembre",
        year_lines(balance_series(years), unit="Milliards d’euros"),
        table=table,
        system=GENERAL_ACCOUNTING,
        sources=("DGFiP (compte général de l’État)",),
        readings=(
            reading(
                [(f"fin {item.year}", item.liabilities) for item in years],
                in_md,
                subject="passif",
                after=f"Fin {last.year}, l’actif est de {in_md(last.assets)}.",
            ),
        ),
        file=BALANCE_FILE,
    )


def net_position_chart(years: list[BalanceYear], table: Table) -> Chart:
    return chart(
        "situation-nette",
        "Situation nette de l’État au 31 décembre : l’actif moins le passif",
        gap_bars(
            [(item.year, billions(item.net_position)) for item in years],
            "balance",
            unit="Milliards d’euros",
        ),
        table=table,
        system=GENERAL_ACCOUNTING,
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
        file=BALANCE_FILE,
    )


def monthly_chart(
    months: list[MonthValue],
    *,
    name: str,
    title: str,
    unit: str,
    concept: Concept,
    column: Column,
    scale: float,
    system: str,
    source: str,
    date: str,
    amount: Amount,
) -> Chart:
    drawn = month_line(
        [(item.year, item.month, item.value / scale) for item in months],
        concept,
        unit=unit,
        decimals=column.decimals or 0,
    )
    table = Table(
        "Dernier mois de l’année",
        (column,),
        tuple(
            Row(item.name, (item.value / scale,))
            for item in reversed(last_month_of_each_year(months))
        ),
    )
    return chart(
        name,
        title,
        drawn,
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
        unit="Milliards d’euros",
        concept="debt",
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
        unit="Pour cent par an",
        concept="rate",
        column=Column("Taux de marché à long terme (%)", 2),
        scale=1.0,
        system="série d’Eurostat",
        source="Eurostat",
        date="en",
        amount=lambda rate: f"{number(rate, 2)} %",
    )


def interest_chart(years: list[YearValue]) -> Chart:
    table = Table(
        "Année",
        (Column("Charge de la dette (Md€)", 1),),
        tuple(Row(str(item.year), (billions(item.value),)) for item in reversed(years)),
    )
    return chart(
        "charge-de-la-dette",
        "Charge de la dette de l’État dans le budget exécuté : crédits de paiement du programme "
        "117",
        year_bars(
            [(item.year, billions(item.value)) for item in years],
            "spending",
            unit="Milliards d’euros",
        ),
        table=table,
        system=WORLD,
        sources=CREDITS_SOURCES,
        readings=(reading(by_year((item.year, item.value) for item in years), in_md),),
        file="charge-de-la-dette",
    )


def summary(years: list[BalanceYear], drawn: Chart) -> Summary:
    """Return the answer of the page and its drawing: what the State owns and owes.

    The folder has no room to explain « passif » and « actif », so its drawing uses plain words.
    """
    last = years[-1]
    owes, owns = balance_series(years)
    return Summary(
        f"Fin {last.year}, l’État possède {md(last.assets)} Md€ et doit {md(last.liabilities)} "
        f"Md€ : ces montants viennent de son bilan ({GENERAL_ACCOUNTING}), non du budget.",
        (
            small_lines(
                (replace(owes, name="ce que l’État doit"), replace(owns, name="ce qu’il possède")),
                "Ce que l’État doit et possède",
                unit="Md€",
                system=GENERAL_ACCOUNTING,
                last=f"{md(last.liabilities)} Md€ dus fin {last.year}",
            ),
        ),
        exhibits=(drawn,),
    )


def starts(
    balance: list[BalanceYear] | None,
    debt: list[MonthValue] | None,
    interest: list[YearValue] | None,
    rate: list[MonthValue] | None,
) -> Paragraph | None:
    """Say where each series starts on the page: they do not start in the same year."""
    found = []
    if balance:
        found.append(f"le bilan en {balance[0].year}")
    if debt:
        found.append(f"la dette négociable en {debt[0].name}")
    if interest:
        found.append(
            f"la charge de la dette en {interest[0].year} (premier fichier d’exécution par "
            "programme que ce site reprend)"
        )
    if rate:
        found.append(
            f"le taux de marché en {rate[0].name} (la source commence en 1980 ; le site le garde "
            "depuis le début du bilan)"
        )
    if not found:
        return None
    return Paragraph(
        "La page donne quatre séries, chacune dans son graphique, parce qu’elles ne se mesurent "
        "pas de la même façon. Le bilan vient de la comptabilité générale de l’État : ce qu’il "
        "possède (l’actif) et ce qu’il doit (le passif) au 31 décembre, quelle que soit la date de "
        "paiement ; la situation nette est l’actif moins le passif. La charge de la dette vient de "
        "la comptabilité budgétaire de l’État : ce que le budget exécuté compte dans l’année. La "
        "dette négociable et le taux de marché ne viennent ni de l’une ni de l’autre, et ils sont "
        "mensuels. Une série d’une comptabilité ne sert pas à vérifier une série d’une autre. Les "
        f"séries ne commencent pas la même année sur cette page : {list_of(found)}.",
        *(FIRST_BALANCE if balance else ()),
    )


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


def shown(drawn: Iterable[Chart | None], *notes: Paragraph) -> tuple[Block, ...]:
    """Return the charts of a section and its notes, or the message when it has no chart."""
    charts = tuple(each for each in drawn if each is not None)
    return (*charts, *notes) if charts else (NOT_PUBLISHED,)


def caveats(balance: bool, debt: bool, rate: bool) -> tuple[BeforeComparing, ...]:
    """Return the block « Avant de comparer », with the questions of the charts that are drawn."""
    asked = (
        (
            balance,
            "Une situation nette négative se lit-elle comme celle d’une entreprise ?",
            TAX_POWER,
        ),
        (debt, "La dette négociable est-elle la dette publique ?", DEBT_NOT_PUBLIC),
        (rate, "Le taux de marché est-il le taux que l’État paie sur sa dette ?", RATE_NOTE),
    )
    found = tuple(Caveat(question, (answer,)) for drawn, question, answer in asked if drawn)
    return (BeforeComparing(found),) if found else ()


def folds(
    table: Table | None, starting: Paragraph | None, debt: bool, interest: bool
) -> tuple[Fold, ...]:
    """Return the folds: the table of the balance sheet, then the definitions."""
    found = []
    if table is not None:
        found.append(
            Fold("Les totaux du bilan de chaque année : actif, passif et situation nette", (table,))
        )
    if starting is not None:
        found.append(
            Fold("Ce que compte chaque série, et depuis quand elle est montrée", (starting,))
        )
    if debt:
        found.append(Fold("Ce que compte la dette négociable", (DEBT_DEFINITION,)))
    if interest:
        found.append(
            Fold(
                "Ce que compte la charge de la dette, et ce qu’elle laisse de côté",
                (INTEREST_DEFINITIONS, INTEREST_NOTE),
            )
        )
    return tuple(found)


def content(marts: Marts) -> Content:
    """Return the page: a section for each mart; the lead and the files, published marts only."""
    balance_mart, debt_mart, interest_mart, rate_mart = (
        marts[ref] for ref in (BALANCE, DEBT, INTEREST, RATE)
    )
    balance = balance_years(balance_mart.rows) if balance_mart else None
    debt = month_values(debt_mart.rows, "amount_eur") if debt_mart else None
    interest = year_values(interest_mart.rows) if interest_mart else None
    rate = month_values(rate_mart.rows, "rate_pct") if rate_mart else None
    table = balance_table(balance) if balance else None
    owes = owes_and_owns_chart(balance, table) if balance and table else None
    net = net_position_chart(balance, table) if balance and table else None
    drawn_debt = debt_chart(debt) if debt else None
    drawn_interest = interest_chart(interest) if interest else None
    drawn_rate = rate_chart(rate) if rate else None

    downloads = []
    if balance_mart:
        title = "Totaux du bilan de l’État de chaque année"
        downloads.append(Download(BALANCE_FILE, title, balance_file(balance_mart.rows), (BALANCE,)))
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
        sections=(
            Section("Le bilan de l’État", shown((owes, net))),
            Section(
                "La dette négociable de l’État",
                shown((drawn_debt,), DEBT_BULLETINS_NOTE, TABLE_NOTE),
            ),
            Section(
                "La charge de la dette dans le budget de l’État",
                shown((drawn_interest,), INTEREST_PROVISION),
            ),
            Section("Le taux de marché à long terme", shown((drawn_rate,), TABLE_NOTE)),
        ),
        closing=(
            *caveats(bool(balance), bool(debt), bool(rate)),
            *folds(table, starts(balance, debt, interest, rate), bool(debt), bool(interest)),
        ),
        downloads=tuple(downloads),
        summary=summary(balance, owes) if balance and owes else None,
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
