"""The page « Dépenses »: what Parliament voted and what the State spent.

Design references, taken from the sources of the page and not from a template:

- The first chart is the gap itself, a bar above or below zero for each year, because the question
  of the page is whether the State spends what was voted. The answer in figures is under it, as in
  the notes of the Cour des comptes on the budget outturn, with what the figures leave out.
- The table follows the annexes of the law of settlement (loi relative aux résultats de la
  gestion et portant approbation des comptes): one line for each programme with the voted amount,
  the executed amount and the gap, a total for each mission and one for each part of the budget.
- The chart of the search pairs two bars for each year, the voted one drawn as an outline and the
  executed one filled, as the site draws every voted amount (`web.chart_look`), so that the eye
  compares two bars on one scale.
"""

from collections.abc import Iterable, Iterator
from dataclasses import replace
from decimal import Decimal
from typing import Any, NamedTuple, cast

import pandas as pd

from core.publish.mart import Mart
from web import voted_executed as ve
from web.amounts import amount_text, billions, by_sign, more_or_less
from web.chart_forms import Choice, absent_stages, absent_years, gap_bars, stage_bars
from web.chart_plot import MISSING
from web.charts import Drawing, chart, stages
from web.gap_reconciliation import Reconciliation, reconcile
from web.marts import NOT_PUBLISHED
from web.model import (
    NOT_COMPUTABLE,
    BeforeComparing,
    Block,
    Caveat,
    Chart,
    Cite,
    Column,
    Content,
    Download,
    Filter,
    Fold,
    JsOnly,
    Link,
    MartRef,
    Marts,
    MethodPage,
    Option,
    Page,
    PageLink,
    Paragraph,
    Reading,
    Row,
    Section,
    Select,
    Summary,
    Table,
)
from web.pages import depenses_effectifs
from web.readings import BOTH, by_year, reading
from web.small_chart import small_bars
from web.state_budget import (
    CREDITS_SOURCES,
    FONDS_EXPLAINED,
    GENERAL_BUDGET,
    MISSION_NAMES,
    WORLD,
)
from web.typography import alphabetical, number, period, signed, year_list

PROGRAMMES = MartRef(
    "finance",
    "spending_voted_executed_programme",
    (
        "year",
        "budget_part",
        "programme_code",
        "programme_label",
        "mission_family",
        "voted",
        "executed",
        "gap_eur",
        "gap_pct",
        "no_gap_reason",
        "amending_laws",
        "carried_over",
        "regulatory_moves",
        "funds_attached",
        "asymmetric_fungibility",
        "opened",
        "voted_basis",
        "executed_basis",
    ),
)
TITLE_GROUPS = MartRef(
    "finance",
    "spending_voted_executed",
    ("year", "budget_part", "programme_code", "title_group", "voted", "executed"),
)

NET_TOTALS = MartRef("finance", "state_budget_three_way", ("year", "series", "amount_eur"))
"""The net amounts of the page « Vue d’ensemble », that this page compares its own with."""

PROGRAMMES_FILE = "programmes"
"""The name of the file of the three charts, one row for each programme and year."""
ALL = "tous"
ALL_YEARS = 0

GROUP_NAMES = {
    "T2": "les dépenses de personnel",
    "other": "les autres dépenses",
    "unsplit": "les dépenses non réparties",
}
STAGE_NAMES = {"voted": "budget voté", "executed": "budget dépensé"}
OTHER_STAGE = {"voted": "executed", "executed": "voted"}
LABEL_LIMIT = 60
"""The length at which a programme label is cut in the list, so that a phone shows the list."""
CHART_STAGES = ("Budget voté", "Budget dépensé")
"""The names of the two bars of a year, in the key of the chart and in its sentences."""
TOTALS_UNIT = "Milliards d’euros"
"""The unit of the budget général, whose amounts are of hundreds of billions."""
UNIT = "Millions d’euros"
"""The unit of the charts and of the table of the search. Hundreds of gaps of the table are under
5 million euros, which billions with two decimals round to zero."""
GAP_HEADING = "L’écart par année"
SEARCH_HEADING = "Chercher une mission"
OVERVIEW = PageLink("Vue d’ensemble", "finances-publiques.html")

FUNDS_PAID = Decimal("8309192572.61")
FUNDS_YEAR = 2024
FUNDS_BILL = Link(
    "projet de loi relative aux résultats de la gestion et portant approbation des comptes de "
    "l’année 2024 (texte n°\u00a0718 du Sénat)",
    "https://www.senat.fr/leg/pjl24-718.html",
)
"""What the fonds de concours and the attributions de produits of the general budget paid in
`FUNDS_YEAR`.

`FUNDS_PAID` is the line « Fonds de concours (i) » of article 1er of `FUNDS_BILL`, which the reader
can open. The line holds the attributions de produits too: the Cour des comptes gives its amount
as « Fonds de concours et att. de produits » (« Le budget de l’État en 2024 », table 9). The
« Dépenses brutes hors fonds de concours » of that article, 576 672 389 215,56 euros, plus this
amount are the spending of the page, 584 981 581 788,17 euros."""


def _million(amount: Decimal | None) -> float | None:
    return None if amount is None else float(amount) / 1e6


def _in_millions(amount: Decimal | float) -> str:
    """Return an amount in `UNIT`, the unit of the search: « 578 038,7 M€ ».

    One that this unit rounds to zero keeps its euros, as « 42 000 € ».
    """
    text = number(float(amount) / 1e6, 1)
    return amount_text(Decimal(amount)) if text == number(0, 1) else f"{text} M€"


def _programmes(count: int, one: str, several: str) -> str:
    """Return « 1 programme <one> » or « N programmes <several> », for the verb that follows."""
    return f"{count} programme {one}" if count == 1 else f"{count} programmes {several}"


def _percent(gap: Decimal | None, voted: Decimal | None) -> float | None:
    if gap is None or not voted:
        return None
    return float(gap / abs(voted) * 100)


def short(label: str) -> str:
    """Cut a label that is too long for the list of a phone, at a space."""
    if len(label) <= LABEL_LIMIT:
        return label
    return label[:LABEL_LIMIT].rsplit(" ", 1)[0] + "…"


def _in_order(families: Iterable[str]) -> list[str]:
    """Return the mission families in the alphabetical order of their French names."""
    return sorted(families, key=lambda family: alphabetical(MISSION_NAMES[family]))


def controls(rows: pd.DataFrame, last_year: int) -> tuple[Select, Select, Select]:
    """Return the year, the mission and the programme controls, in the order of a chart.

    The programme list follows the mission: a programme shows with the missions that it has had.
    """
    years = sorted(rows["year"].unique())
    year = Select(
        "annee",
        "Année",
        (Option(ALL_YEARS, "Toutes les années"), *(Option(int(y), str(y)) for y in years)),
        last_year,
    )
    family = Select(
        "mission",
        "Mission",
        (
            Option(ALL, "Toutes les missions"),
            *(
                Option(name, name)
                for name in map(
                    MISSION_NAMES.__getitem__, _in_order(rows["mission_family"].unique())
                )
            ),
        ),
        ALL,
    )
    programme = Select(
        "programme",
        "Programme",
        (
            Option(ALL, "Tous les programmes"),
            *(
                Option(
                    p.programme_code,
                    f"{p.programme_code} {short(p.programme_label)}",
                    tuple(MISSION_NAMES[key] for key in p.families),
                )
                for p in ve.each(ve.programmes(rows))
            ),
        ),
        ALL,
        follows=family,
    )
    return year, family, programme


def _basis_note(row: object) -> str:
    notes = [
        f"{STAGE_NAMES[stage]} {ve.BASIS_NAMES.get(basis, basis)}"
        for stage in ("voted", "executed")
        if (basis := getattr(row, f"{stage}_basis")) not in (None, "budget")
    ]
    return " ; ".join(notes)


def programme_name(row: object) -> str:
    """Return the name of a programme row: label, code, year, and the basis if not the budget."""
    name = f"{row.programme_label} ({row.programme_code}, {row.year})"  # type: ignore[attr-defined]
    basis = _basis_note(row)
    return f"{name}, {basis}" if basis else name


def total_name(total: ve.Total) -> str:
    """Return the name of the total of a budget part, with what it holds and what it lacks."""
    name = f"Total {ve.PART_NAMES[total.part]} ({total.year})"
    if total.refunds:
        name += ", remboursements et dégrèvements d’impôts compris"
    if total.voted is None:
        name += ", sans budget voté"
    if total.executed is None:
        name += ", sans budget dépensé"
    return name


def _row(
    name: str,
    voted: Decimal | None,
    executed: Decimal | None,
    gap: Decimal | None,
    percent: float | None,
    keys: dict[str, str | float],
    *,
    total: bool = False,
) -> Row:
    values = (
        _million(voted),
        _million(executed),
        NOT_COMPUTABLE if gap is None else _million(gap),
        NOT_COMPUTABLE if percent is None else percent,
    )
    return Row(name, values, total=total, keys=keys)


class Line(NamedTuple):
    """One line of the tables of the page: the total of a part, of a mission, or a programme.

    Attributes:
        year: The year.
        family: The key of the mission family; `ALL` for the total of a part.
        total: The total, for a part or a mission.
        row: The programme row of the mart, for a programme.
    """

    year: int
    family: str
    total: ve.Total | None
    row: Any


def lines(rows: pd.DataFrame) -> Iterator[Line]:
    """Yield the lines of each year, newest first: the totals of the parts, then each mission.

    A table of all the years scrolls, and the reader sees its first rows (`docs/develop.md`). The
    missions are in the order of their French names, and the total of a mission comes before
    its programmes.
    """
    totals = {(t.year, t.part): t for t in ve.totals(rows)}
    for year, of_year in reversed(list(rows.groupby("year"))):
        year = cast(int, year)
        for part in ve.PARTS:
            if (found := totals.get((year, part))) is not None:
                yield Line(year, ALL, found, None)
        for family in _in_order(of_year["mission_family"].unique()):
            of_family = of_year[of_year["mission_family"] == family]
            yield Line(year, family, ve.summarise(of_family, year, family), None)
            for r in ve.each(of_family.sort_values("programme_code")):
                yield Line(year, family, None, r)


def line_name(line: Line) -> str:
    """Return the name of a line: the total of a part or of a mission, or a programme."""
    if line.row is not None:
        return programme_name(line.row)
    assert line.total is not None
    if line.family == ALL:
        return total_name(line.total)
    return f"Total {MISSION_NAMES[line.family]} ({line.year})"


def line_keys(line: Line) -> dict[str, str | float]:
    """Return the choices that show a line: its year, mission family and programme."""
    programme = ALL if line.row is None else line.row.programme_code
    family = ALL if line.family == ALL else MISSION_NAMES[line.family]
    return {"annee": line.year, "mission": family, "programme": programme}


def table_rows(rows: pd.DataFrame) -> list[Row]:
    """Return the rows of the table: for each year, the totals of the parts, then the missions."""
    out = []
    for line in lines(rows):
        if line.row is not None:
            r = line.row
            out.append(
                _row(
                    line_name(line),
                    r.voted,
                    r.executed,
                    r.gap_eur,
                    r.gap_pct,
                    line_keys(line),
                )
            )
        else:
            t = line.total
            assert t is not None
            out.append(
                _row(
                    line_name(line),
                    t.voted,
                    t.executed,
                    t.gap,
                    _percent(t.gap, t.voted),
                    line_keys(line),
                    total=True,
                )
            )
    return out


def _named(items: tuple[ve.Listed, ...], stage: str) -> str:
    """Return « Ce sont : … » (« C’est : … » for one programme) with the amount of each."""
    listed = ", ".join(f"{i.label} ({i.code}, {_in_millions(getattr(i, stage))})" for i in items)
    return f"{'C’est' if len(items) == 1 else 'Ce sont'} : {listed}."


def above_the_law_note(amount: Decimal) -> str:
    """Say that the official voted file differs from the finance law by `amount`."""
    return (
        f"Le fichier officiel donne ici {amount_text(abs(amount))} {more_or_less(amount)} que la "
        "loi de finances."
    )


def total_note(total: ve.Total) -> str:
    """Say what a total holds: what a stage lacks, the programmes with one stage only, refunds."""
    notes = ve.part_notes(total, _in_millions)
    if total.executed_only:
        notes.append(
            f"{_programmes(len(total.executed_only), 'a', 'ont')} un budget dépensé et pas de "
            "ligne de budget voté : ce budget dépensé n’est que dans le total dépensé, le total "
            "voté n’en contient rien. "
            f"{_named(total.executed_only, 'executed')}"
        )
    if total.voted_only:
        notes.append(
            f"{_programmes(len(total.voted_only), 'a', 'ont')} un budget voté et pas de ligne de "
            "budget dépensé : ce budget voté n’est que dans le total voté, le total dépensé n’en "
            "contient rien. "
            f"{_named(total.voted_only, 'voted')}"
        )
    if total.voted_zero:
        notes.append(
            f"{_programmes(len(total.voted_zero), 'a', 'ont')} un budget voté nul et un budget "
            f"dépensé au-dessus de zéro. {_named(total.voted_zero, 'executed')}"
        )
    if total.above_the_law is not None:
        notes.append(above_the_law_note(total.above_the_law))
    if total.refunds and total.part in ve.PART_NAMES:
        notes.append(
            "Ce total contient les remboursements et dégrèvements d’impôts (programmes 200 et 201)."
        )
    return " ".join(notes or ve.gap_reasons(total, _in_millions))


def anomaly_note(groups: list[tuple[str, str, Decimal]]) -> str:
    """Say which title groups of a programme have one stage only."""
    parts = [
        f"{GROUP_NAMES[group]} ({_in_millions(amount)}) ont un {STAGE_NAMES[stage]} et pas de "
        f"ligne de {STAGE_NAMES[OTHER_STAGE[stage]]}"
        for group, stage, amount in groups
    ]
    return "Dans ce programme, " + " ; ".join(parts) + "."


def notes_rows(rows: pd.DataFrame, by_title: pd.DataFrame) -> list[Row]:
    """Return the rows of the notes table: the lines of the main table that need a word of care."""
    anomalies = ve.one_sided_groups(by_title, rows)
    out = []
    for line in lines(rows):
        if (r := line.row) is not None:
            sentences = []
            if r.no_gap_reason in ve.NO_VALUE_REASONS:
                sentences.append(ve.NO_VALUE_REASONS[r.no_gap_reason])
            if (r.year, r.programme_code) in ve.ABOVE_THE_LAW:
                sentences.append(above_the_law_note(ve.ABOVE_THE_LAW[r.year, r.programme_code]))
            if r.executed is not None and r.executed < 0:
                sentences.append("Le budget dépensé est négatif dans la source officielle.")
            if found := anomalies.get((r.year, r.budget_part, r.programme_code)):
                sentences.append(anomaly_note(found))
            if basis := _basis_note(r):
                sentences.append(f"Le {basis}.")
            note, voted, executed = " ".join(sentences), r.voted, r.executed
        else:
            assert line.total is not None
            note = total_note(line.total)
            voted, executed = line.total.voted, line.total.executed
        if note:
            out.append(
                Row(
                    line_name(line),
                    (_million(voted), _million(executed), note),
                    total=line.row is None,
                    keys=line_keys(line),
                )
            )
    return out


def download_frame(rows: pd.DataFrame) -> pd.DataFrame:
    """Return the rows of the file: every programme row, with French column names.

    The columns `annee`, `mission` and `programme` are the controls of the page.
    """
    frame = pd.DataFrame(
        {
            "annee": rows["year"],
            "partie": rows["budget_part"],
            "mission": rows["mission_family"].map(MISSION_NAMES),
            "programme": rows["programme_code"],
            "libelle_programme": rows["programme_label"],
            "budget_vote_eur": rows["voted"],
            "budget_execute_eur": rows["executed"],
            "ecart_eur": rows["gap_eur"],
            "ecart_pct": rows["gap_pct"],
            "raison_sans_ecart": rows["no_gap_reason"],
            "base_vote": rows["voted_basis"],
            "base_execute": rows["executed_basis"],
        }
    )
    return frame.astype(object).where(frame.notna(), None)


class ChosenYear(NamedTuple):
    """One year of a choice: what `Chosen.years` holds.

    Attributes:
        year: The year.
        voted: The voted amount in euros, or None where the files give none.
        spent: The executed amount in euros, or None where the files give none.
        gap: The gap that the table of the page gives, or None where it says « non calculable » or
            where the choice has no row.
        reason: Why the gap of a row is not computed, or "".
    """

    year: int
    voted: Decimal | None
    spent: Decimal | None
    gap: Decimal | None
    reason: str = ""


class Chosen(NamedTuple):
    """What the charts draw and read for one choice of a mission and a programme.

    Attributes:
        keys: The choice of the two controls, as `web.model.Reading.keys` takes it.
        subject: What the sentences call the choice.
        years: Every year of the files. A year in which the choice has no row has no amount: the
            charts show it as missing, not as zero.
        regrouped: True for a mission whose programmes are not the same in all its years.
    """

    keys: dict[str, str]
    subject: str
    years: list[ChosenYear]
    regrouped: bool = False


def _of_total(total: ve.Total) -> ChosenYear:
    """Return the year of a total, with the gap and the reason that its row of the table has."""
    reason = "" if total.gap is not None else " ".join(ve.gap_reasons(total, _in_millions))
    return ChosenYear(total.year, total.voted, total.executed, total.gap, reason)


def choices(rows: pd.DataFrame, general: list[ve.Total]) -> Iterator[Chosen]:
    """Yield the general budget, then each mission, each programme and each of their pairs.

    With no mission and no programme chosen, the charts draw the general budget only, the part that
    the first chart gives; a choice adds its rows, whatever their part. A programme that was in one
    mission only is the same whether its mission is chosen or not, so one choice serves the two: the
    page would hold twice as many of them.
    """
    every = sorted(rows["year"].unique())

    def of_mission(kept: pd.DataFrame, family: str) -> list[ChosenYear]:
        found = {int(cast(int, year)): group for year, group in kept.groupby("year")}
        return [
            _of_total(ve.summarise(found[year], year, family))
            if year in found
            else ChosenYear(int(year), None, None, None)
            for year in every
        ]

    def of_programme(kept: pd.DataFrame) -> list[ChosenYear]:
        found = {r.year: r for r in ve.each(kept)}
        return [
            ChosenYear(
                int(year),
                r.voted,
                r.executed,
                r.gap_eur,
                "" if r.gap_eur is not None else ve.NO_VALUE_REASONS.get(r.no_gap_reason, ""),
            )
            if (r := found.get(year)) is not None
            else ChosenYear(int(year), None, None, None)
            for year in every
        ]

    yield Chosen(
        {"mission": ALL, "programme": ALL}, "budget général", [_of_total(t) for t in general]
    )
    for family, of_family in rows.groupby("mission_family"):
        name = MISSION_NAMES[cast(str, family)]
        yield Chosen(
            {"mission": name, "programme": ALL},
            f"mission « {name} »",
            of_mission(of_family, cast(str, family)),
            regrouped=of_family.groupby("year")["programme_code"].agg(frozenset).nunique() > 1,
        )
    of_code = dict(iter(rows.groupby("programme_code")))
    for p in ve.each(ve.programmes(rows)):
        kept = of_code[p.programme_code]
        subject = f"programme {p.programme_code} « {p.programme_label} »"
        own = {"programme": p.programme_code}
        if len(p.families) == 1:
            yield Chosen(own, subject, of_programme(kept))
            continue
        yield Chosen({"mission": ALL, **own}, subject, of_programme(kept))
        for key in p.families:
            name = MISSION_NAMES[key]
            within = kept[kept["mission_family"] == key]
            yield Chosen(
                {"mission": name, **own}, f"{subject}, mission « {name} »", of_programme(within)
            )


def drawing(every: Iterable[Chosen], picked: tuple[Select, Select, Select]) -> Drawing:
    """Return the chart: for each year, the voted and the executed amount of the choice.

    A triangle marks the chosen year over its bars (none for « toutes les années »).
    """
    year, *others = picked
    return stage_bars(
        [
            Choice(one.keys, [(y.year, _million(y.voted), _million(y.spent)) for y in one.years])
            for one in every
        ],
        "spending",
        CHART_STAGES,
        unit=UNIT,
        controls=tuple(others),
        picked=year,
    )


def gap_drawing(every: Iterable[Chosen], picked: tuple[Select, Select]) -> Drawing:
    """Return the chart of the gap of each year of the choice."""
    return gap_bars(
        [Choice(one.keys, [(y.year, _million(y.gap)) for y in one.years]) for one in every],
        "spending",
        unit=UNIT,
        controls=picked,
    )


def general_totals(totals: list[ve.Total]) -> list[ve.Total]:
    """Return the totals of the general budget, from the first year to the last."""
    return sorted((t for t in totals if t.part == "BG"), key=lambda t: t.year)


NEGATIVE_SPENDING = by_sign("un montant négatif dans la source officielle", "", "")
"""Says beside a figure that its minus sign is no error of the page; `notes_rows` names the rows."""
GAP_WORDS = by_sign(
    "un budget dépensé plus petit que le budget voté",
    "un budget dépensé plus grand que le budget voté",
    "un budget dépensé égal au budget voté",
)
"""Says beside the figure of a gap what its sign means."""


REGROUPED = (
    "Cette mission ne réunit pas les mêmes programmes chaque année : une partie de l’évolution "
    "peut venir de programmes qui y entrent ou en sortent."
)


def _choice_reading(
    one: Chosen, values: list[tuple[int, Decimal | None]], what: str, **words: Any
) -> Reading:
    """Return the reading of one series of a choice, up to its last value.

    Args:
        one: The choice.
        values: The years and their amounts in euros.
        what: What the amounts are, after the name of the choice.
        words: The other arguments of `web.readings.reading`.
    """
    last = max((year for year, value in values if value is not None), default=0)
    found = reading(
        by_year((year, value) for year, value in values if year <= last),
        _in_millions,
        subject=f"{one.subject}, {what}",
        **words,
    )
    return replace(found, keys=one.keys)


def choice_readings(every: Iterable[Chosen]) -> tuple[Reading, ...]:
    """Return the figure and the sentence of the budget spent, for each choice of `drawing`.

    The year has no reading of its own, because it only marks a place on the drawing.
    """
    return tuple(
        _choice_reading(
            one,
            [(y.year, y.spent) for y in one.years],
            "budget dépensé",
            meaning=NEGATIVE_SPENDING,
            after=" ".join(
                (
                    *absent_stages([(y.year, y.voted, y.spent) for y in one.years], CHART_STAGES),
                    *([REGROUPED] if one.regrouped else []),
                )
            ),
        )
        for one in every
    )


def absent_gaps(years: list[ChosenYear]) -> str:
    """Return the sentences on the years with no bar in the chart of the gaps of a choice.

    A year where the files have a row and no gap can be computed has its reason, as in the table. A
    year with no row, or with a gap of zero, is named as in any other chart.
    """
    without: dict[str, list[int]] = {}
    for y in years:
        if y.reason:
            without.setdefault(y.reason, []).append(y.year)
    sentences = [
        f"Écart non calculable ({MISSING}) : {year_list(of_reason)}. "
        # A reason of the table speaks of its year; here it can stand for several.
        + (reason if len(of_reason) == 1 else reason.replace("cette année", "ces années"))
        for reason, of_reason in without.items()
    ]
    others = absent_years([(y.year, _million(y.gap)) for y in years if not y.reason])
    return " ".join(filter(None, (*sentences, others)))


def gap_readings(every: Iterable[Chosen]) -> tuple[Reading, ...]:
    """Return the figure and the sentence of the gap, for each choice of `gap_drawing`."""
    return tuple(
        _choice_reading(
            one,
            [(y.year, y.gap) for y in one.years],
            "écart",
            extremes=BOTH,
            meaning=GAP_WORDS,
            after=absent_gaps(one.years),
        )
        for one in every
    )


def gap_table(general: list[ve.Total]) -> Table:
    """Return the table of the gap chart: the totals of each year side by side, newest first."""
    return Table(
        "Année",
        (
            Column("Budget voté (Md€)", 1),
            Column("Budget dépensé (Md€)", 1),
            Column("Écart (Md€)", 1),
            Column("Écart (%)", 1),
        ),
        tuple(
            Row(
                str(t.year),
                (
                    billions(t.voted),
                    billions(t.executed),
                    NOT_COMPUTABLE if t.gap is None else billions(t.gap),
                    NOT_COMPUTABLE if (p := _percent(t.gap, t.voted)) is None else p,
                ),
            )
            for t in reversed(general)
        ),
        caption="Budget voté, budget dépensé et écart du budget général, par année",
    )


def answer(total: ve.Total, *, system: str = "", aside: str = "") -> str:
    """Return the answer to the question of the page: spent, voted and the gap of one year.

    Args:
        total: The total of the general budget of the year.
        system: The accounting system, after « au budget général », where nothing else names it.
        aside: What the reader must know of the spent amount, after it.
    """
    assert total.voted is not None and total.executed is not None and total.gap is not None
    percent = abs(_percent(total.gap, total.voted) or 0.0)
    return (
        f"En {total.year}, au budget général{system}, l’État a dépensé "
        f"{amount_text(total.executed)}{aside} pour un budget voté de {amount_text(total.voted)} : "
        f"{amount_text(abs(total.gap))} {more_or_less(total.gap)} que le vote, soit "
        f"{number(percent, 1)} %."
    )


def gap_blocks(general: list[ve.Total], latest: ve.Total) -> tuple[Chart, Fold]:
    """Return the first chart of the page, the gap of the general budget by year, and its table.

    Its figures are in the sentence under it, because above it they push the drawing out of the
    first screen.

    Args:
        general: The totals of the general budget, from the first year to the last.
        latest: The total of the last complete year.
    """
    reasons = dict.fromkeys(
        note for t in general if t.gap is None for note in ve.part_notes(t, amount_text)
    )
    net = (
        ", net des rétablissements de crédits (par exemple une somme payée à tort et rendue à "
        "l’État),"
    )
    known = [t for t in general if t.gap is not None]
    low, high = (pick(known, key=lambda t: t.gap or Decimal(0)) for pick in (min, max))
    assert low.gap is not None and high.gap is not None
    sentence = " ".join(
        (
            answer(latest, aside=net),
            f"L’écart va de {amount_text(abs(low.gap))} {more_or_less(low.gap)} que le vote en "
            f"{low.year} à {amount_text(abs(high.gap))} {more_or_less(high.gap)} en {high.year}.",
            "Au-dessus de zéro, le budget dépensé est plus grand que le budget voté.",
            *reasons,
        )
    )
    years = f"de {general[0].year} à {general[-1].year}"
    table = gap_table(general)
    drawn = chart(
        "ecart",
        f"Dépensé moins voté, {years}",
        gap_bars(
            [(t.year, billions(t.gap)) for t in general],
            "spending",
            unit=TOTALS_UNIT,
            computed=True,
        ),
        table=table,
        system=GENERAL_BUDGET,
        sources=CREDITS_SOURCES,
        readings=(Reading(sentence),),
        file=PROGRAMMES_FILE,
    )
    return drawn, Fold(
        f"Le budget voté, le budget dépensé et l’écart de chaque année, {years}", (table,)
    )


def compared_with_overview(
    year: int, rows: pd.DataFrame, net_totals: pd.DataFrame | None
) -> Reconciliation | None:
    """Return the amounts of a year here and on the page « Vue d’ensemble », when they reconcile."""
    return None if net_totals is None else reconcile(year, net_totals, rows)


def overview_caveat(
    year: int, rows: pd.DataFrame, net_totals: pd.DataFrame | None
) -> Caveat | None:
    """Return why the page « Vue d’ensemble » gives another spending and another gap for a year.

    Args:
        year: The year of the figures.
        rows: The rows of the programmes.
        net_totals: The rows of `NET_TOTALS`, or None when that table is not published.

    Returns:
        The question and its answer, or None when the refunds of State taxes do not explain the
        amounts of the two pages (`web.gap_reconciliation`).
    """
    if (found := compared_with_overview(year, rows, net_totals)) is None:
        return None
    here, there = (
        number(amount / 10**9, 1) for amount in (found.gross_executed, found.net_executed)
    )
    return Caveat(
        f"Pourquoi {here} ici et {there} dans la vue d’ensemble ?",
        (
            Paragraph(
                f"Ce sont deux mesures des dépenses du budget général en {year}, en "
                "milliards d’euros. Cette page compte les remboursements et dégrèvements d’impôts "
                f"de l’État (programme {ve.STATE_REFUNDS}), que le Parlement vote aussi. La page ",
                OVERVIEW,
                f" les retire ; elle garde ceux d’impôts locaux (programme {ve.LOCAL_REFUNDS}).",
            ),
            Paragraph(
                f"L’écart change donc aussi. La vue d’ensemble donne, pour {year}, "
                f"{amount_text(abs(found.net_gap))} {more_or_less(found.net_gap)} que le vote. Les "
                f"remboursements et dégrèvements d’impôts de l’État (programme {ve.STATE_REFUNDS}) "
                f"ont coûté {amount_text(found.refunds_executed)} pour "
                f"{amount_text(found.refunds_voted)} votés, soit "
                f"{amount_text(abs(found.refunds_gap))} {more_or_less(found.refunds_gap)} : sans "
                f"eux, l’écart de {signed(found.gross_gap / 10**9)} Md€ devient "
                f"{signed(found.net_gap / 10**9)} Md€ (montants arrondis)."
            ),
        ),
    )


def before_comparing(
    total: ve.Total, rows: pd.DataFrame, net_totals: pd.DataFrame | None
) -> BeforeComparing:
    """Return the questions that change how the gap reads, for the last complete year."""
    overview = overview_caveat(total.year, rows, net_totals)
    return BeforeComparing(
        (
            *(() if overview is None else (overview,)),
            Caveat(
                "Un écart est-il une faute ?",
                (
                    Paragraph(
                        "Non. Un écart n’est ni une faute ni une prévision : c’est la différence "
                        "entre deux chiffres, que cette page montre sans l’expliquer. Entre le "
                        "vote et la dépense, le budget est modifié : par une autre loi de "
                        "finances, par un décret qui annule des crédits, par des reports, par des "
                        "mouvements entre programmes."
                    ),
                ),
            ),
            Caveat(
                "Que contient le dépensé, et pas le voté ?",
                (
                    Paragraph(
                        "Au budget général, il contient aussi ce que paient les "
                        f"{FONDS_EXPLAINED}. Le budget voté de cette page ne les contient pas, "
                        "car les crédits qu’ils ouvrent s’ajoutent au vote. "
                        f"En {FUNDS_YEAR}, ils ont payé {amount_text(FUNDS_PAID)} : sans eux, le "
                        "budget dépensé serait inférieur "
                        f"au budget voté. Source du chiffre de {FUNDS_YEAR} : le ",
                        FUNDS_BILL,
                        ", article 1er.",
                    ),
                ),
            ),
        )
    )


def largest_gap(general: list[ve.Total], notes: Table | None) -> Fold:
    """Return the fold on the year with the largest gap in euros, and on the range of the gap."""
    known = [t for t in general if t.gap is not None and t.voted]
    percents = {t.year: _percent(t.gap, t.voted) or 0.0 for t in known}
    low, high = min(percents, key=percents.__getitem__), max(percents, key=percents.__getitem__)
    last = max(percents)
    biggest = max(known, key=lambda t: abs(t.gap or Decimal(0)))
    assert biggest.gap is not None
    size = f"{amount_text(abs(biggest.gap))} {more_or_less(biggest.gap)} que le vote"
    blocks = [
        Paragraph(
            "Au budget général, l’écart du budget dépensé au budget voté va de "
            f"{signed(percents[low])} % en {low} (le plus bas) à {signed(percents[high])} % en "
            f"{high} (le plus haut) ; il est de {signed(percents[last])} % en {last}."
        )
    ]
    if biggest.executed_only and notes is not None:
        extra = sum((i.executed or Decimal(0) for i in biggest.executed_only), Decimal(0))
        blocks.insert(
            0,
            Paragraph(
                f"En euros, l’écart le plus grand est celui de {biggest.year} : {size}. "
                f"{amount_text(extra)} viennent de "
                f"{_programmes(len(biggest.executed_only), 'qui n’a', 'qui n’ont')} "
                "aucune ligne de budget voté cette année-là. Le total de cette année, dans le ",
                Cite(notes),
                ", le nomme." if len(biggest.executed_only) == 1 else ", les nomme.",
            ),
        )
    return Fold(f"{biggest.year} : l’écart le plus grand, {size}", tuple(blocks))


def definitions(total: ve.Total, rows: pd.DataFrame) -> Fold:
    """Return the fold with the words of the page and the limits of its figures."""
    refunded = ve.refunded(rows, total.year, "executed")
    held = (
        f"Le total de {total.year} du budget général contient les remboursements et dégrèvements "
        f"d’impôts (programmes 200 et 201), pour {amount_text(refunded)} dépensés. "
        if refunded
        else ""
    )
    return Fold(
        "Le voté et le dépensé sont comptés en crédits de paiement : ce que l’État peut payer, ou "
        "a payé, dans l’année",
        (
            Paragraph(
                "Le budget voté est celui que le Parlement a voté pour l’année, avant les "
                "rectifications en cours d’année ; le budget dépensé (l’exécution) est celui des "
                "comptes de l’État, net des rétablissements de crédits. L’écart mêle toutes les "
                "décisions qui modifient le budget entre les deux."
            ),
            Paragraph(
                "Un programme regroupe les crédits d’un ministère pour un ensemble cohérent "
                "d’actions ; une mission regroupe plusieurs programmes, et le Parlement vote les "
                "crédits du budget général par mission. Un programme garde ici le nom qu’il avait "
                "chaque année ; il est rangé sous le nom le plus récent de sa mission, y compris "
                "pour les années passées."
            ),
            Paragraph(
                held + "Chaque total additionne toutes ses lignes : un programme qui n’a qu’un des "
                "deux budgets compte dans un total seulement, et le tableau des lignes à lire avec "
                "précaution le nomme avec son montant."
            ),
        ),
    )


SHOWN_STEPS = tuple(c for c in ve.PATH_STEPS if c != "asymmetric_fungibility")
"""The steps of the table of the path: the moves inside a programme (`asymmetric_fungibility`) are
zero for every programme of the files, but for 0.03 euro of programme 140 in 2023, so the table
leaves them out."""

PATH_FILE = "Du budget voté aux crédits ouverts, par programme"
PATH_TITLE = "Du budget voté aux crédits ouverts, étape par étape"


def path_frame(opened: pd.DataFrame) -> pd.DataFrame:
    """Return the rows of the file of the path: each programme, its steps and what is missing."""
    frame = pd.DataFrame(
        {
            "annee": opened["year"],
            "partie": opened["budget_part"],
            "programme": opened["programme_code"],
            "libelle_programme": opened["programme_label"],
            "budget_vote_eur": opened["voted"],
            "rectifications_en_cours_d_annee_eur": opened["amending_laws"],
            "reports_eur": opened["carried_over"],
            "mouvements_reglementaires_eur": opened["regulatory_moves"],
            "fonds_de_concours_eur": opened["funds_attached"],
            "credits_ouverts_eur": opened["opened"],
            "manque_eur": opened["missing"],
        }
    )
    return frame.astype(object).where(frame.notna(), None)


def path_fold(opened: pd.DataFrame) -> Fold:
    """Return the fold from the vote to the opened credits, for the years that publish them.

    Args:
        opened: The rows with opened credits, from `ve.path_rows`.
    """
    lines_of_path = []
    for (year, part), group in sorted(
        opened.groupby(["year", "budget_part"]),
        key=lambda kv: (-cast(int, kv[0][0]), ve.PARTS.index(cast(str, kv[0][1]))),
    ):
        sums = [ve.sum_of(group[c]) for c in (*SHOWN_STEPS, "opened", "missing")]
        lines_of_path.append(
            Row(
                f"Total {ve.PART_NAMES[cast(str, part)]} ({year})", tuple(_million(v) for v in sums)
            )
        )
    table = Table(
        "Total",
        (
            Column("Voté (M€)", 1),
            Column("Rectifications en cours d’année (M€)", 1),
            Column("Reports (M€)", 1),
            Column("Mouvements réglementaires (M€)", 1),
            Column("Fonds de concours (M€)", 1),
            Column("Crédits ouverts (M€)", 1),
            Column("Manque (M€)", 1),
        ),
        tuple(lines_of_path),
        caption=PATH_TITLE,
    )
    sentences = []
    for r in ve.each(ve.broken_paths(opened)):
        label = f"le programme {r.programme_code} ({r.programme_label}) en {r.year}"
        if r.missing > 0:
            sentences.append(f"{label} : il manque {amount_text(r.missing)}")
        else:
            sentences.append(
                f"{label} : les étapes dépassent les crédits ouverts de {amount_text(-r.missing)}"
            )
    text = (
        "Le chemin ne boucle pas pour : " + " ; ".join(sentences) + ". "
        if sentences
        else "Le chemin boucle pour chaque programme. "
    )
    years = period(sorted({int(year) for year in opened["year"]}))
    return Fold(
        PATH_TITLE,
        (
            Paragraph(
                "Entre le budget voté et le budget dépensé, le budget est modifié : rectifications "
                "en cours d’année (par une autre loi de finances ou par un décret qui annule des "
                "crédits), reports de l’année précédente, mouvements réglementaires (par exemple "
                "des virements et des transferts entre programmes), puis les "
                f"{FONDS_EXPLAINED}, dans la colonne « Fonds de concours ». Les fichiers donnent "
                f"ces étapes et les crédits ouverts {years[0].lower()}{years[1:]} seulement. La "
                "colonne « Manque » est la différence entre les crédits ouverts et la somme des "
                "étapes ; un chemin n’est complet que lorsqu’elle est nulle (à un euro près, car "
                "les montants sont arrondis)."
            ),
            table,
            Paragraph(
                text.rstrip(),
                JsOnly(
                    f" Le chemin de chaque programme est dans le fichier « {PATH_FILE} » (CSV), à "
                    "télécharger dans le bloc « Sources et méthode »."
                ),
            ),
        ),
        id="du-budget-vote-aux-credits-ouverts",
    )


def summary(
    general: list[ve.Total], latest: ve.Total, drawn: Chart, compared: Reconciliation | None
) -> Summary:
    """Return the answer of the page and the gap of each year, for its folder on other pages.

    The home page shows the totals of the page « Vue d’ensemble » too. The answer says what
    separates them from those of this page, or nothing when the amounts do not reconcile.
    """
    assert latest.gap is not None
    refunds = (
        ""
        if compared is None
        else " Ces deux totaux comptent les remboursements et dégrèvements d’impôts de l’État "
        f"({amount_text(compared.refunds_executed)} dépensés, "
        f"{amount_text(compared.refunds_voted)} votés), que la « {OVERVIEW.text} » laisse de côté."
    )
    return Summary(
        answer(latest, system=" (comptabilité budgétaire)") + refunds,
        (
            small_bars(
                [(t.year, billions(t.gap)) for t in general],
                "spending",
                "Écart du budget dépensé au budget voté",
                unit="Md€",
                system=GENERAL_BUDGET,
                last=f"{signed(latest.gap / 10**9)} Md€ en {latest.year}",
            ),
        ),
        exhibits=(drawn,),
    )


def search_blocks(
    rows: pd.DataFrame,
    by_title: pd.DataFrame,
    general: list[ve.Total],
    picked: tuple[Select, Select, Select],
) -> tuple[tuple[Block, ...], Table | None]:
    """Return the blocks that follow the three choices, and the table of the notes among them."""
    every = list(choices(rows, general))
    table = Table(
        "Programme",
        (
            Column("Budget voté (M€)", 1),
            Column("Budget dépensé (M€)", 1),
            Column("Écart (M€)", 1),
            Column("Écart (%)", 1),
        ),
        tuple(table_rows(rows)),
        caption="Budget voté, budget dépensé et écart, par mission et par programme",
        row_name="programme",
    )
    stages_chart = chart(
        "depenses",
        "Budget voté et budget dépensé, par année",
        drawing(every, picked),
        picked,
        table,
        system=WORLD,
        sources=CREDITS_SOURCES,
        readings=choice_readings(every),
        key=stages("spending", *CHART_STAGES),
        file=PROGRAMMES_FILE,
    )
    gaps_chart = chart(
        "ecart-par-choix",
        "Écart du budget dépensé au budget voté, par année",
        gap_drawing(every, picked[1:]),
        picked[1:],
        table,
        system=WORLD,
        sources=CREDITS_SOURCES,
        readings=gap_readings(every),
        file=PROGRAMMES_FILE,
    )
    lines_of_notes = notes_rows(rows, by_title)
    notes = (
        Table(
            "Ligne",
            (
                Column("Budget voté (M€)", 1),
                Column("Budget dépensé (M€)", 1),
                Column("À savoir", phrase=True),
            ),
            tuple(lines_of_notes),
            caption="Lignes à lire avec précaution",
        )
        if lines_of_notes
        else None
    )
    blocks: list[Block] = [
        Paragraph(
            "Une mission est une grande politique, comme la défense ; un programme en est une "
            "partie. Sans choix de mission ni de programme, les graphiques additionnent le budget "
            "général seul.",
            JsOnly(
                " Choisissez une mission dans la liste ou dans le ",
                Cite(table),
                " pour voir ses programmes. Un triangle marque l’année choisie.",
            ),
        ),
        stages_chart,
        table,
    ]
    if notes is not None:
        blocks.append(
            Fold(
                "Lignes à lire avec précaution : ce qui compte dans un seul des deux totaux et ce "
                "qui change l’écart",
                (notes,),
            )
        )
    blocks.append(
        Fold(
            f"L’écart de chaque année, par mission ou par programme, de {general[0].year} "
            f"à {general[-1].year}",
            (gaps_chart,),
        )
    )
    return tuple(blocks), notes


def build(
    programmes: Mart,
    by_title: Mart,
    net_totals: Mart | None = None,
    staff_sections: tuple[Section, ...] = (),
    staff_downloads: tuple[Download, ...] = (),
) -> Content:
    """Return the content of the page from its marts; the one of the net amounts can be missing."""
    rows = ve.prepare(programmes.rows)
    last = ve.last_complete_year(rows)
    general = general_totals(ve.totals(rows))
    latest = next(t for t in general if t.year == last)
    picked = controls(rows, last)
    first, its_table = gap_blocks(general, latest)
    found, notes = search_blocks(rows, ve.prepare(by_title.rows), general, picked)
    opened = ve.path_rows(rows)
    net_rows = None if net_totals is None else net_totals.rows
    return Content(
        sections=(
            Section(GAP_HEADING, (first, its_table)),
            Section(
                SEARCH_HEADING,
                (
                    *found,
                    before_comparing(latest, rows, net_rows),
                    largest_gap(general, notes),
                    *(() if opened.empty else (path_fold(opened),)),
                    definitions(latest, rows),
                ),
            ),
            *staff_sections,
        ),
        summary=summary(
            general, latest, first, compared_with_overview(latest.year, rows, net_rows)
        ),
        downloads=(
            Download(
                PROGRAMMES_FILE,
                "Budget voté et budget dépensé, par programme",
                download_frame(rows),
                (PROGRAMMES,),
                (
                    Filter(picked[0], unfiltered=ALL_YEARS),
                    Filter(picked[1], unfiltered=ALL),
                    Filter(picked[2], unfiltered=ALL),
                ),
            ),
            *(
                (Download("chemin", PATH_FILE, path_frame(opened), (PROGRAMMES,)),)
                if not opened.empty
                else ()
            ),
            *staff_downloads,
        ),
    )


def content(marts: Marts) -> Content:
    """Return the content of the page, or the message of a mart that is not published yet."""
    programmes, by_title = marts[PROGRAMMES], marts[TITLE_GROUPS]
    if programmes is None or by_title is None:
        return Content(blocks=(NOT_PUBLISHED,))
    return build(
        programmes,
        by_title,
        marts[NET_TOTALS],
        depenses_effectifs.sections(marts),
        depenses_effectifs.downloads(marts),
    )


PAGE = Page(
    path="depenses.html",
    title="Dépenses",
    heading="L’État dépense-t-il ce que le Parlement a voté ?",
    folder="spending",
    content=content,
    marts=(PROGRAMMES, TITLE_GROUPS, NET_TOTALS, depenses_effectifs.STAFF),
    method=MethodPage.VOTE_AND_EXECUTION,
)
