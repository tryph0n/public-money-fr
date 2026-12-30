"""The text of each dataset on its card: name, summary, default table, query, glossary, statements.

The Hub search indexes the text of a card, and the card template asks first for a quick summary
of the dataset, so each dataset has one text here. A dataset gets its text with its first
tables: `security` and `election` have none until then, and a test over the
registered builders fails when the dataset of a builder has no text, no display name, or a
default table that its builders do not write.
"""

from dataclasses import dataclass, replace
from pathlib import Path

from core.publish.errors import PublishStop
from core.publish.versions import (
    FIRST_VERSION,
    VERSIONS_DIR,
    Entry,
    VersionsError,
    load_entries,
    versions_path,
)


class VersionsFileError(PublishStop):
    """The file of versions of a dataset cannot be read, or a dataset with tables has none."""


@dataclass(frozen=True)
class Statement:
    """An extra statement of a dataset card, for example about personal data."""

    heading: str
    text: str


@dataclass(frozen=True)
class GlossaryEntry:
    """A term of the glossary of a dataset card and its meaning."""

    term: str
    meaning: str


@dataclass(frozen=True)
class ExampleQuery:
    """A DuckDB query that the section Use the data of a card shows."""

    #: The query, from `SELECT`, that reads the default table as `lines`. It holds no path: the
    #: card prints it after a `WITH lines AS (...)` clause that names the path once. No year, no
    #: count and no result figure, because a refresh that adds a year would make them false: so
    #: no digit in the query, and none in the note outside its links.
    sql: str
    #: One sentence of Markdown, printed under the query, that says why it filters and groups as
    #: it does.
    note: str


@dataclass(frozen=True)
class DatasetText:
    """What the card says about a dataset, apart from its tables and its inputs."""

    #: Two to four sentences, or an opening and one line for each table (and, if the lines of the
    #: tables do not name them, for each producer), that say what the tables hold, the unit and the
    #: producers. No year range and no count, because a build that adds a year would make them
    #: false; the Inputs table of the card gives the years.
    summary: str
    #: Each statement is printed under its own heading, after the sections Licence and Use the
    #: data.
    statements: tuple[Statement, ...] = ()
    #: Name for readers, in English, that is not the slug. It must not suggest an official
    #: publication, because the Licence Ouverte 2.0 forbids a credit that gives the reuse an
    #: official character. The card prints it as `pretty_name` and as its title.
    display_name: str = ""
    #: The table that the Hub viewer shows first, marked default in the YAML of the card; one
    #: of the tables of the dataset.
    default_table: str = ""
    #: Terms that the notes and the inputs of the card use, printed under `## Glossary`; none
    #: gives no heading.
    glossary: tuple[GlossaryEntry, ...] = ()
    #: A line that ends the glossary, for example a link to the page that defines the terms in
    #: full. Markdown, printed as given.
    glossary_footer: str = ""
    #: The DuckDB query of the section Use the data, on the default table. None gives a plain
    #: read of the first rows of the default table, so a dataset needs no new card code.
    example_query: ExampleQuery | None = None
    #: The versions of the dataset, oldest first; none for a dataset with no table. The card gives
    #: the last one and lists them all. `with_versions` fills it from
    #: `core/publish/versions/<dataset>.json` when the card is built, not when this module loads.
    versions: tuple[Entry, ...] = ()

    @property
    def version(self) -> str | None:
        """The version of the dataset, the one of its last entry; None when it has none."""
        return self.versions[-1].version if self.versions else None


def with_versions(text: DatasetText, dataset: str, folder: Path = VERSIONS_DIR) -> DatasetText:
    """Return the text with the versions that the file of the dataset holds.

    Args:
        text: The text of the dataset.
        dataset: The dataset name.
        folder: The folder of the files of versions; the one of the repository by default.

    Returns:
        A copy of `text` whose `versions` are the entries of the file, oldest first.

    Raises:
        VersionsFileError: If the file cannot be read, or holds no version: the publish always
            has tables, so a dataset with no version is an error here. The message names the
            file.
    """
    try:
        versions = load_entries(dataset, folder)
    except VersionsError as error:
        raise VersionsFileError(str(error)) from error
    if not versions:
        raise VersionsFileError(
            f"dataset {dataset} has tables and no version; run "
            f"`uv run python -m core version {dataset}` to write version {FIRST_VERSION} in "
            f"{versions_path(dataset, folder)}"
        )
    return replace(text, versions=versions)


MODEL_URL = "https://public-money-fr.readthedocs.io/en/latest/state_budget_model.html"

#: The terms of the State budget and of the national accounts that the notes of both datasets use.
BUDGET_TERMS = (
    GlossaryEntry(
        "mission",
        "a set of programmes that serve one public policy, for example Sécurités; "
        "Parliament votes the credits of the general budget by mission",
    ),
    GlossaryEntry(
        "programme",
        "a part of a mission, which groups the credits of one ministry for one action or "
        "a consistent set of actions, for example programme 176, Police nationale",
    ),
    GlossaryEntry(
        "AE", "autorisations d'engagement: the ceiling of the legal commitments of the year"
    ),
    GlossaryEntry("CP", "crédits de paiement: the ceiling of the payments of the year"),
    GlossaryEntry(
        "LFI",
        "loi de finances initiale (initial finance law): the finance law of the year, as "
        "Parliament voted it",
    ),
    GlossaryEntry(
        "LFR",
        "loi de finances rectificative (amending finance law): a finance law voted "
        "during the year that changes the LFI: its credits, its revenue estimates or "
        "both",
    ),
    GlossaryEntry(
        "LFG",
        "loi de finances de fin de gestion (end-of-year management finance law): the "
        "amending finance law voted at the end of the year (since 2023) to adjust its "
        "credits; the revenue file of 2024 gives the LFR and the LFG together in the "
        "column LFR/LFG",
    ),
    GlossaryEntry(
        "PLF",
        "projet de loi de finances (finance bill): the bill as the government tabled it",
    ),
    GlossaryEntry(
        "RAP",
        "rapport annuel de performances (annual performance report): the report that "
        "gives, for each programme, the credits and the staff executed in the year",
    ),
    GlossaryEntry(
        "ETPT",
        "équivalent temps plein travaillé (full-time equivalent worked): the unit of the "
        "values of the staff tables, a job counted by its share of full-time work and of "
        "the year worked; it is not an amount in euros",
    ),
    GlossaryEntry("T2", "title 2 of the credits: staff costs"),
    GlossaryEntry(
        "title group",
        "column title_group: T2, title 2 (staff costs); other, titles 1 and 3 to 7; "
        "unsplit, the file gives no title for the amount",
    ),
    GlossaryEntry("BG", "budget général (general budget)"),
    GlossaryEntry("BA", "budgets annexes (annex budgets, programmes 6xx)"),
    GlossaryEntry(
        "CAS",
        "comptes d'affectation spéciale (special allocation accounts, programmes 7xx)",
    ),
    GlossaryEntry(
        "CCF", "comptes de concours financiers (financial loan accounts, programmes 8xx)"
    ),
    GlossaryEntry(
        "general government",
        "administrations publiques: the State, the other bodies of central government, "
        "local government and the social security funds",
    ),
)

#: The summary of the dataset `core`: its opening, then one line for each of its tables.
CORE_SUMMARY = (
    "Tables of the budget of the French State: what the finance laws voted, what the State spent "
    "and collected, its staff and its accounts, and the public finance series and targets of "
    "France that the budget is read against. The budget lines and the other tables of the State "
    "are amounts in euros; the staff table gives jobs in full-time equivalent worked (ETPT), not "
    "euros; macro_fr and fiscal_commitments give the unit of each row in the column unit. Each "
    "table has its line below.",
    "Table state_budget_lines: for each year, programme and title group, the credits at each "
    "stage of the budget, from the finance bill to the execution.",
    "Table nomenclature: for each year, the names of the programmes and of the missions, the "
    "groups of programmes by which Parliament votes the credits.",
    "Table state_revenue_lines: for each year, the revenue lines of the State at each stage, from "
    "the vote to the collection.",
    "Table state_employment: for each year and programme, the staff of the State at each stage, "
    "from the finance bill to the execution.",
    "Table legislative_texts: for each year, the balance, spending, revenue and tax lines of the "
    "initial finance law, of the last amending law and of the execution.",
    "Table state_monthly: for each month, the balance of the State, its spending by nature and "
    "its revenue by tax; each amount is a total from January, so December is the total of the "
    "year.",
    "Table state_balance_sheet: for each year, the balance sheet and the income statement of the "
    "State.",
    "Table macro_fr: the GDP of France and its real growth; the deficit, the primary balance, the "
    "interest and the debt of general government; the deficit and the debt of its parts; and, "
    "month by month, the negotiable debt of the State and the long-term interest rate.",
    "Table fiscal_commitments: the deficit, the debt and the growth of real GDP that the "
    "stability programmes, the medium-term plan, its progress reports and the programming laws "
    "planned for each target year; the growth of net primary expenditure, as the plan and its "
    "reports planned it and as the Council of the European Union recommended it; and the balance "
    "that initial finance laws voted for their year. The rows that come from the file of the "
    "European Commission can also give years before the date of a programme; these values are not "
    "targets.",
)

#: The producers of the inputs of `core` and the sites that the files come from.
CORE_PRODUCERS = (
    "the Direction du budget and the Direction générale des finances publiques (Ministères "
    "économiques et financiers), for the budget, the staff and the accounts of the State: "
    "data.economie.gouv.fr, data.gouv.fr and, for workbooks downloaded by hand, budget.gouv.fr;",
    "the European Commission, for the AMECO series (ec.europa.eu) and the file of the older "
    "stability programmes (economy-finance.ec.europa.eu, downloaded by hand);",
    "Insee, for the deficit and the debt of general government and of its parts (www.insee.fr, "
    "downloaded by hand), its net debt and the negotiable debt of the State, a series of the "
    "Agence France Trésor that Insee redistributes (bdm.insee.fr);",
    "Eurostat, for the long-term interest rate (ec.europa.eu);",
    "the French government, for the programmes, the plan and its reports that are typed by hand "
    "(budget.gouv.fr, commission.europa.eu, ec.europa.eu, and copies of the site of the "
    "Direction générale du Trésor on web.archive.org);",
    "the French Parliament, for the programming laws and the finance laws (senat.fr and "
    "assemblee-nationale.fr).",
)

#: The summary of the dataset `finance`: its opening, then one line for each of
#: its tables, in the order of the tables. A new table adds its own line here and nothing else.
FINANCE_SUMMARY = (
    "Tables of French public finance, in euros unless a line says otherwise: the "
    "budget and the series that it is read against. Each table has its line below.",
    "Table budget_growth_forecasts: for each budget year, the growth of real GDP, in per cent, "
    "that the finance bill (PLF) of the year relied on, as the government filed it (given in the "
    "economic, social and financial report annexed to the bill or, for a year whose report was "
    "not found, in the bill itself), the growth that happened, and the gap, which is the "
    "realised growth minus the forecast, in points of growth; the forecasts are typed by hand "
    "from the reports or the bills of the French government (copies read from web.archive.org, "
    "vie-publique.fr and assemblee-nationale.fr), the realised growth is the series real_growth "
    "of the table macro_fr of the dataset core (AMECO, European Commission) in its latest "
    "release, and a year with no forecast or no realised growth has no row.",
    "Table legislative_totals_check: for each year and each text (initial finance law, last "
    "amending law, execution), each total that the table legislative_texts of the dataset core "
    "gives for the levies on revenue, the net spending of the general budget and the tax revenue, "
    "and, where the source gives its lines, the sum of those lines, with a mark on a difference "
    "of more than a euro; the source gives no lines for the last amending law; the totals are "
    "kept as published, in the budget accounting of the State.",
    "Table revenue_vote_execution: for each year and each revenue line of the initial finance "
    "law (the net revenue, the tax revenue, each tax line, the non-tax revenue, the fonds de "
    "concours and the levies on revenue), the voted amount, the executed amount, and their gap in "
    "euros and in per cent of the voted amount; a line has no gap, with a reason, when its voted "
    "amount is not a forecast or when it belongs to a total that does not equal its lines "
    "(from the table legislative_texts of the dataset core, in the budget accounting of the "
    "State).",
    "Table revenue_sections_vote_execution: for each year with both stages, the sections and the "
    "category totals of the revenue of the State, voted against collected net of the refunds and "
    "tax reliefs of the State, with their gap (none, with a reason, for the refunds of State "
    "taxes, the tax total and the parts of the fonds de concours); the lines of the table "
    "state_revenue_lines of the "
    "dataset core, in the budget accounting of the State.",
    "Table budget_balance_years: for each year, the budget balance of the State (Solde "
    "budgétaire) voted in the initial finance law and executed, as the Direction générale des "
    "finances publiques publishes them, in euros, negative for a deficit, and their gap, which "
    "this project computes.",
    "Table budget_balance_months: for each month, the budget balance of the State as a total "
    "from January and as the flow of the month, in euros, from the monthly budget situations of "
    "the Direction générale des finances publiques (table state_monthly of the dataset core).",
    "Table state_budget_three_way: for each year, what the State had (net revenue minus the "
    "levies on revenue, plus the fonds de concours, in the execution), the net spending of the "
    "initial finance law and the net spending of the execution, in euros of each year, in the "
    "budget accounting of the State (budget général); a total that differs from the sum of its "
    "lines by more than a euro keeps its published value, with a mark and the sum of its lines "
    "(from the table legislative_texts of the dataset core).",
    "Table budget_flows: for each executed year, the flows of the budget général of the State, in "
    "euros, from each inflow (the taxes, the non-tax revenue, the fonds de concours, the deficit "
    "and the balances above zero of the special accounts and of the annex budgets) to the budget "
    "général, and from it to each mission family, to the levies on revenue and to the balances "
    "below zero; the refunds of State taxes are on neither side and the refunds of local taxes "
    "are spending in every year, so the taxes of the older years, when the source takes the "
    "refunds of local taxes off its revenue, are higher than in revenue_vote_execution by those "
    "refunds; "
    "a year that does not balance within the tolerance of the method, or that lacks a line, has "
    "a single row with no flow and the reason (from the tables legislative_texts, "
    "state_budget_lines and nomenclature of the dataset core, in the budget accounting of the "
    "State).",
    "Tables spending_voted_executed and spending_voted_executed_programme: for each year, budget "
    "part and programme (the first also for each title group), the payment credits that the "
    "initial finance law voted and those that the State executed, in euros, with their gap in "
    "euros and in per cent of the voted amount, or the reason of a missing gap and, for the "
    "latest years only, the steps from the vote to the credits opened (from the tables "
    "state_budget_lines and nomenclature of the dataset core, in the budget accounting of the "
    "State).",
    "Table staff_voted_executed: for each year, budget part and programme, the staff that the "
    "initial finance law voted and the staff that the State used, in full-time equivalents worked "
    "(ETPT) and not in euros, with their gap, which stands only in the years where the files give "
    "both figures (from the tables state_employment and nomenclature of the dataset core).",
    "Table general_government: for each year, indicator, sector, unit and source, the deficit "
    "(net lending, negative for a net borrowing) and the Maastricht debt of general government, "
    "of its sub-sectors (central government, local government, social security funds) and of "
    "the State and the ODAC, the parts of central government, in euros and in per cent of GDP, "
    "and the net debt of general government in euros; these are national accounts, not the "
    "budget accounting of the State; each value keeps the series of a single producer: the "
    "deficit of general government is the AMECO series (it also gives the forecast years, "
    "marked in is_forecast), its debt is the Insee series and, for the later years that Insee "
    "does not give yet, the AMECO series, and the rest is Insee (from the table macro_fr of the "
    "dataset core).",
    "Table debt_arithmetic: for each year of general government that has all its inputs, the "
    "primary balance that would have kept the debt ratio at its level of the year before "
    "(from the apparent rate of the debt and the growth of GDP at current prices), the actual "
    "primary balance, both in per cent of GDP, their gap and the part of the change of the debt "
    "ratio that the gap does not explain, both in points of GDP, with the rate and the growth as "
    "fractions; the interest, the primary balance and the GDP are the AMECO series, the debt is "
    "the Insee series; these are national accounts, not the budget accounting of the State "
    "(from the table macro_fr of the dataset core).",
    "Table commitment_deviations: for each year, the balance and the debt of general government "
    "that the State planned, in per cent of GDP, against the balance that the finance law voted "
    "and against the outturn, with each gap in points of GDP; the plan is the latest stability "
    "programme, programming law, medium-term plan or progress report on that plan dated before "
    "October of the year before, and the row names it with its date; a comparison that cannot be "
    "made keeps the plan and gives the reason; the growth of net primary expenditure has its plan "
    "only (from the tables fiscal_commitments and macro_fr of the dataset core, in the national "
    "accounts and not in the budget accounting of the State).",
    "Table highlights: the gaps of the tables above that fixed rules select, a row for each: a "
    "programme far from its voted amount several years running, revenue far from its voted "
    "forecast, a year on which the plan of the State, the arithmetic of the debt and the growth "
    "forecast disagree, a published total that differs from the sum of its lines, and a programme "
    "that spent money with no credits in the voted budget; each row gives the rule, the years, "
    "the figures that triggered the rule and the ids of their source files, and a figure that "
    "the rule does not use is missing. It is not a list of the largest gaps, and it gives no cause "
    "(the figures of the plan, of the debt and of the growth forecast are in the national "
    "accounts, and the amounts in euros in the budget accounting of the State).",
    "Table state_balance_totals: the totals of the balance sheet of the State at the end "
    "of each year, in euros (assets, liabilities and net position), taken from the lines of "
    "the table state_balance_sheet of the dataset core, in the general accounting of the State "
    "(Direction générale des finances publiques).",
    "Table state_negotiable_debt: the negotiable debt of the State, in euros, at the end of each "
    "month; for the securities indexed to inflation it includes the rise of the capital accrued "
    "so far (a series of the Agence France Trésor that Insee redistributes).",
    "Table state_debt_interest: the debt charge of the State in each budget year, in euros: "
    "the payment credits executed on the programme Charge de la dette et trésorerie de "
    "l'État, summed from the budget lines of the table state_budget_lines of the dataset "
    "core, in the budget accounting of the State.",
    "Table long_term_rate_monthly: the long-term interest rate of France at each month, in "
    "per cent a year, the market rate of the criterion of the Maastricht treaty (Eurostat).",
)

NO_PERSONAL_DATA = Statement(
    "Personal and sensitive information",
    "The tables hold no personal data: their columns hold codes, dates, labels (of missions, "
    "programmes, revenue lines, accounting lines and documents), ids of source files, amounts, "
    "counts of jobs and macro-economic values, and no column names or describes a person.",
)


def _bullets(lines: tuple[str, ...]) -> str:
    """Return the lines as a Markdown list."""
    return "\n".join(f"- {line}" for line in lines)


DATASET_TEXTS: dict[str, DatasetText] = {
    "core": DatasetText(
        summary=(
            f"{CORE_SUMMARY[0]}\n\n{_bullets(CORE_SUMMARY[1:])}\n\n"
            f"The producers are:\n\n{_bullets(CORE_PRODUCERS)}"
        ),
        statements=(NO_PERSONAL_DATA,),
        display_name="Public Money FR: French State budget tables (core)",
        default_table="state_budget_lines",
        glossary=(
            *BUDGET_TERMS,
            GlossaryEntry(
                "PLR",
                "projet de loi de règlement (settlement bill): the bill that states the "
                "budget as it was executed in a year; for the accounts of 2023 and later, the "
                "bill is named projet de loi relatif aux résultats de la gestion et portant "
                "approbation des comptes de l'année (PLRG)",
            ),
            GlossaryEntry(
                "ETP",
                "équivalent temps plein (full-time equivalent): the name that some files of the "
                "producers give to the jobs of a finance law; the staff table gives them in "
                "ETPT, and the change note of each input that uses this name says why",
            ),
            GlossaryEntry(
                "ceiling of authorised jobs",
                "plafond des autorisations d'emplois: the number of jobs in ETPT that the "
                "finance law lets the State use in the year; the sum of the voted stage of the "
                "staff table is this ceiling, and the table splits it by programme",
            ),
        ),
        glossary_footer=(
            f"The page [State budget model]({MODEL_URL}) defines the columns and their values "
            "in full."
        ),
        example_query=ExampleQuery(
            sql=(
                "SELECT stage, sum(amount_eur) AS total_eur\n"
                "FROM lines\n"
                "WHERE credit_type = 'CP' AND budget_part = 'BG'"
                " AND year = (SELECT max(year) FROM lines)\n"
                "GROUP BY stage\n"
                "ORDER BY stage;"
            ),
            note=(
                "The query keeps one credit type and one budget part and groups by stage, "
                "because commitment credits (AE) and payment credits (CP) are two rows, the four "
                "budget parts are kept apart, and the stages overlap (`voted` is the bill plus "
                "the amendments, and `opened` holds `voted`), so a sum across them counts the "
                "same credits more than once. The section "
                f"[Grain and columns]({MODEL_URL}#grain-and-columns) of the State budget model "
                "gives the rules."
            ),
        ),
    ),
    "finance": DatasetText(
        summary=f"{FINANCE_SUMMARY[0]}\n\n{_bullets(FINANCE_SUMMARY[1:])}",
        statements=(NO_PERSONAL_DATA,),
        display_name="Public Money FR: French public finance tables (finance)",
        default_table="budget_growth_forecasts",
        glossary=(
            *BUDGET_TERMS,
            GlossaryEntry(
                "levies on revenue",
                "prélèvements sur recettes: the part of the revenue of the State that it hands "
                "over to the local authorities and to the European Union; they are positive in "
                "revenue_vote_execution and negative in revenue_sections_vote_execution, as "
                "published",
            ),
            GlossaryEntry(
                "fonds de concours",
                "money paid to the State for a use set in advance, and gifts and legacies; the "
                "line of the tables also holds the attributions de produits, the payments for "
                "services that the State provides; the net revenue does not count them",
            ),
            GlossaryEntry(
                "budget balance",
                "solde budgétaire: the balance of the budget of the State as the Direction "
                "générale des finances publiques publishes it, negative for a deficit; it is not "
                "the net revenue minus the net spending of the general budget",
            ),
            GlossaryEntry(
                "net position",
                "situation nette: the assets of the State minus its liabilities on the balance "
                "sheet; it is negative when the State owes more than it holds",
            ),
            GlossaryEntry(
                "negotiable debt",
                "dette négociable: the securities that the State issued and has not repaid; for "
                "the securities indexed to inflation, the amount includes the rise of the capital "
                "accrued so far (the budget documents call this amount valeur actualisée); the "
                "balance sheet counts the same securities with other rules, so the debt series "
                "and the liabilities do not add up",
            ),
            GlossaryEntry(
                "programme 117",
                "Charge de la dette et trésorerie de l'État: the programme of the budget that "
                "holds the interest on the debt and a provision for the indexation of the "
                "securities indexed to inflation; the column amount_eur of state_debt_interest "
                "holds its executed payment credits",
            ),
            GlossaryEntry(
                "long-term rate",
                "taux d'intérêt à long terme: the yield, on the secondary market, of the bonds of "
                "the State with about ten years left to run (Maastricht criterion, Eurostat); "
                "it shows the price of a new loan, not the rate paid on the whole debt, which "
                "was issued over many years",
            ),
            GlossaryEntry(
                "RESF",
                "rapport économique, social et financier: the report annexed to the finance "
                "bill, which gives the economic forecast that the bill relies on",
            ),
            GlossaryEntry(
                "growth gap",
                "column growth_gap: the realised growth of the year minus the forecast of its "
                "bill, in points of growth; a negative value means that the growth was lower than "
                "the forecast",
            ),
            GlossaryEntry(
                "ODAC",
                "organismes divers d'administration centrale: the public bodies that Insee "
                "classes in central government next to the State; the State and the ODAC are the "
                "parts of central government, so a sum never holds them with it",
            ),
        ),
        example_query=ExampleQuery(
            sql=(
                "SELECT year, forecast_growth, realised_growth, growth_gap\n"
                "FROM lines\n"
                "ORDER BY year;"
            ),
            note=(
                "The query lists, for each budget year, the growth of real GDP that its bill "
                "forecast and the realised growth, both in per cent, and their gap in points of "
                "growth."
            ),
        ),
    ),
}
