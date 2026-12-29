"""The page « Dépenses »: what Parliament voted and what the State spent.

Design references, taken from the sources of the page and not from a template:

- The table follows the annexes of the law of settlement (loi relative aux résultats de la
  gestion et portant approbation des comptes): one line for each programme with the voted amount,
  the executed amount and the gap, a total for each mission and one for each part of the budget.
- The chart pairs two bars for each year, the voted one drawn as an outline and the executed one
  filled, as the site draws every voted amount (`web.chart_look`), so that the eye compares two
  bars on one scale.
- The first screen answers the question in one sentence with its figures and then says what they
  leave out, as the notes of the Cour des comptes on the budget outturn do.
"""

from collections.abc import Iterable, Iterator
from dataclasses import replace
from decimal import Decimal
from typing import Any, NamedTuple, cast

import altair as alt
import pandas as pd

from core.publish.mart import Mart
from web import voted_executed as ve
from web.amounts import amount_text, billions, by_sign, in_md, more_or_less
from web.charts import Stage, chart, chosen, fill, five_years, stages
from web.marts import NOT_PUBLISHED
from web.model import (
    NOT_COMPUTABLE,
    Block,
    Chart,
    Cite,
    Column,
    Content,
    Download,
    Fact,
    Filter,
    JsOnly,
    KeyFigure,
    KeyPoint,
    Link,
    MartRef,
    Marts,
    MethodPage,
    Option,
    Page,
    Paragraph,
    Reading,
    Row,
    Section,
    Select,
    Table,
)
from web.pages import depenses_effectifs
from web.readings import BOTH, by_year, reading
from web.state_budget import (
    CREDITS_SOURCES,
    FONDS_EXPLAINED,
    GENERAL_BUDGET,
    MISSION_NAMES,
    WORLD,
)
from web.typography import alphabetical, number, signed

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

PROGRAMMES_FILE = "programmes"
"""The name of the file of the two charts, one row for each programme and year."""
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
CHART_HEIGHT = 260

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
    listed = ", ".join(f"{i.label} ({i.code}, {amount_text(getattr(i, stage))})" for i in items)
    return f"{'C’est' if len(items) == 1 else 'Ce sont'} : {listed}."


def above_the_law_note(amount: Decimal) -> str:
    """Say that the official voted file differs from the finance law by `amount`."""
    return (
        f"Le fichier officiel donne ici {amount_text(abs(amount))} {more_or_less(amount)} que la "
        "loi de finances."
    )


def total_note(total: ve.Total) -> str:
    """Say what a total holds: what a stage lacks, the programmes with one stage only, refunds."""
    notes = ve.part_notes(total)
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
    return " ".join(notes)


def anomaly_note(groups: list[tuple[str, str, Decimal]]) -> str:
    """Say which title groups of a programme have one stage only."""
    parts = [
        f"{GROUP_NAMES[group]} ({amount_text(amount)}) ont un {STAGE_NAMES[stage]} et pas de "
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


def drawing(rows: pd.DataFrame, picked: tuple[Select, Select, Select]) -> alt.LayerChart:
    """Return the chart: for each year, the voted and the executed amount of the choice, in Md€.

    With no mission and no programme chosen, the chart adds the general budget only, the part that
    the key figures give; with a choice it adds the rows of the choice, whatever their part. The
    chosen year is marked by a triangle in ink over its bars (none for « toutes les années »).
    """
    year, family, programme = (chosen(control) for control in picked)
    records = [
        {
            "y": r.year,
            "part": r.budget_part,
            "fam": MISSION_NAMES[r.mission_family],
            "prog": r.programme_code,
            "v": billions(r.voted),
            "e": billions(r.executed),
        }
        for r in ve.each(rows)
    ]
    nothing = (family == ALL) & (programme == ALL)
    kept = (nothing & (alt.datum.part == "BG")) | (
        ~nothing
        & ((family == ALL) | (alt.datum.fam == family))
        & ((programme == ALL) | (alt.datum.prog == programme))
    )
    years = sorted(int(y) for y in rows["year"].unique())
    base = (
        alt.Chart(pd.DataFrame(records))
        .transform_filter(kept)
        .transform_aggregate(v="sum(v)", e="sum(e)", groupby=["y"])
    )

    def bars(field: str, stage: Stage, name: str) -> alt.Chart:
        return (  # type: ignore[no-any-return]
            base.transform_calculate(stage=f"'{name}'")
            .mark_bar(**fill("spending", stage))
            .encode(
                x=alt.X(
                    "y:O",
                    title=None,
                    scale=alt.Scale(domain=years),
                    axis=alt.Axis(labelAngle=0, values=five_years(years[0], years[-1])),
                ),
                xOffset=alt.XOffset("stage:N", scale=alt.Scale(domain=["voted", "executed"])),
                y=alt.Y(f"{field}:Q", title="Milliards d’euros"),
            )
        )

    chosen_year = (
        base.transform_filter(alt.datum.y == year)
        .transform_calculate(top="max(datum.v, datum.e)")
        .mark_point(shape="triangle-down", size=90, yOffset=-10)
        .encode(x="y:O", y="top:Q")
    )
    return alt.layer(  # type: ignore[return-value]
        bars("v", "voted", "voted"),
        bars("e", "outturn", "executed"),
        chosen_year,
        height=CHART_HEIGHT,
        width="container",
    )


def general_totals(totals: list[ve.Total]) -> list[ve.Total]:
    """Return the totals of the general budget, from the first year to the last."""
    return sorted((t for t in totals if t.part == "BG"), key=lambda t: t.year)


NEGATIVE_SPENDING = by_sign("un montant négatif dans la source officielle", "", "")
"""Says beside a figure that its minus sign is no error of the page; `notes_rows` names the rows."""


def choice_readings(rows: pd.DataFrame, general: list[ve.Total]) -> tuple[Reading, ...]:
    """Return the figure and the sentence of the budget spent, for each mission and programme.

    They speak of the amounts that `drawing` adds for the choice. The year has no reading of its
    own, because it only marks a place on the drawing. A programme that was in one mission only
    reads the same whether its mission is chosen or not, so one reading serves the two choices: the
    page would hold twice as many of them.
    """
    years = sorted(rows["year"].unique())

    def spent(kept: pd.DataFrame, subject: str, keys: dict[str, str]) -> Reading:
        by = {year: ve.sum_of(of_year["executed"]) for year, of_year in kept.groupby("year")}
        found = reading(
            by_year((year, by.get(year)) for year in years),
            lambda value: amount_text(Decimal(value)),
            subject=f"{subject}, budget dépensé",
            meaning=NEGATIVE_SPENDING,
        )
        return replace(found, keys=keys)

    out = [
        replace(
            reading(
                by_year((t.year, t.executed) for t in general),
                in_md,
                subject="budget général, budget dépensé",
            ),
            keys={"mission": ALL, "programme": ALL},
        )
    ]
    for family, of_family in rows.groupby("mission_family"):
        name = MISSION_NAMES[cast(str, family)]
        out.append(spent(of_family, f"mission « {name} »", {"mission": name, "programme": ALL}))
    of_code = dict(iter(rows.groupby("programme_code")))
    for p in ve.each(ve.programmes(rows)):
        kept = of_code[p.programme_code]
        subject = f"programme {p.programme_code} « {short(p.programme_label)} »"
        own = {"programme": p.programme_code}
        if len(p.families) == 1:
            out.append(spent(kept, subject, own))
            continue
        out.append(spent(kept, subject, {"mission": ALL, **own}))
        for key in p.families:
            name = MISSION_NAMES[key]
            within = kept[kept["mission_family"] == key]
            out.append(spent(within, f"{subject}, mission « {name} »", {"mission": name, **own}))
    return tuple(out)


def gap_drawing(general: list[ve.Total]) -> alt.LayerChart:
    """Return the chart of the gap of the general budget, in Md€: a bar for each year with a gap.

    The bars start at a line at zero: above it the executed amount is the larger, below it the
    voted one. A year with no gap (2010) has no bar.
    """
    records = pd.DataFrame([{"y": t.year, "gap": billions(t.gap)} for t in general])
    years = [t.year for t in general]
    bars = (
        alt.Chart(records)
        .mark_bar(**fill("spending", "outturn"))
        .encode(
            x=alt.X(
                "y:O",
                title=None,
                scale=alt.Scale(domain=years),
                axis=alt.Axis(labelAngle=0, values=five_years(years[0], years[-1])),
            ),
            y=alt.Y("gap:Q", title="Écart, en milliards d’euros"),
        )
    )
    zero = alt.Chart(pd.DataFrame({"zero": [0]})).mark_rule().encode(y="zero:Q")
    return alt.layer(bars, zero, height=CHART_HEIGHT, width="container")  # type: ignore[return-value]


def gap_table(general: list[ve.Total]) -> Table:
    """Return the table of the gap chart: the totals of each year side by side."""
    rows = []
    for t in general:
        rows.append(
            Row(
                str(t.year),
                (
                    billions(t.voted),
                    billions(t.executed),
                    NOT_COMPUTABLE if t.gap is None else billions(t.gap),
                    NOT_COMPUTABLE if (p := _percent(t.gap, t.voted)) is None else p,
                ),
            )
        )
    return Table(
        "Année",
        (
            Column("Budget voté (Md€)", 1),
            Column("Budget dépensé (Md€)", 1),
            Column("Écart (Md€)", 1),
            Column("Écart (%)", 1),
        ),
        tuple(rows),
    )


def gap_blocks(general: list[ve.Total]) -> tuple[Paragraph, Chart]:
    """Return the sentence that reads the gap chart, with the reason of a missing bar, and it."""
    reasons = dict.fromkeys(note for t in general if t.gap is None for note in ve.part_notes(t))
    missing = [t.year for t in general if t.gap is None]
    absent = (
        f"Pas de barre pour {', '.join(str(y) for y in missing)}. {' '.join(reasons)} "
        if missing and reasons
        else ""
    )
    figure = chart(
        "ecart",
        "Écart du budget dépensé au budget voté, au budget général, par année",
        gap_drawing(general),
        table=gap_table(general),
        system=GENERAL_BUDGET,
        sources=CREDITS_SOURCES,
        readings=(
            reading(
                by_year((t.year, t.gap) for t in general),
                in_md,
                extremes=BOTH,
                meaning=by_sign(
                    "un budget dépensé plus petit que le budget voté",
                    "un budget dépensé plus grand que le budget voté",
                    "un budget dépensé égal au budget voté",
                ),
            ),
        ),
        file=PROGRAMMES_FILE,
    )
    return (
        Paragraph(
            "Le graphique suivant donne l’écart au budget général, en milliards d’euros : une "
            "barre au-dessus de la ligne de zéro est un budget dépensé plus grand que le budget "
            "voté, une barre en dessous est un budget dépensé plus petit. " + absent
        ),
        figure,
    )


def key_figures(total: ve.Total) -> tuple[KeyFigure, ...]:
    """Return the figures of the first screen: voted, executed and the gap of the last full year."""
    assert total.voted is not None and total.executed is not None
    year = total.year
    return (
        KeyFigure(
            total.voted / 10**9,
            1,
            "Md€",
            Paragraph(f"Le budget général de {year} : budget voté, en crédits de paiement."),
        ),
        KeyFigure(
            total.executed / 10**9,
            1,
            "Md€",
            Paragraph(
                f"Le budget général de {year} : budget dépensé, net des rétablissements de crédits "
                "(par exemple une somme payée à tort et rendue à l’État)."
            ),
        ),
        KeyFigure(
            _percent(total.gap, total.voted) or 0.0,
            1,
            "%",
            Paragraph(f"L’écart du budget dépensé au budget voté en {year}, au budget général."),
        ),
    )


def key_points(totals: list[ve.Total], figure: Chart, notes: Table | None) -> tuple[KeyPoint, ...]:
    """Return the key points: the range of the gap, then the year with the largest gap."""
    general = [t for t in totals if t.part == "BG" and t.gap is not None and t.voted]
    percents = {t.year: _percent(t.gap, t.voted) or 0.0 for t in general}
    low = min(percents, key=lambda y: percents[y])
    high = max(percents, key=lambda y: percents[y])
    last = max(percents)
    points = [
        KeyPoint(
            "Au budget général, l’écart du budget dépensé au budget voté va de "
            f"{signed(percents[low])} % en {low} (le plus bas) à {signed(percents[high])} % en "
            f"{high} (le plus haut) ; il est de {signed(percents[last])} % en {last}. ",
            Cite(figure),
        )
    ]
    sizes = {t.year: abs(t.gap) for t in general if t.gap is not None}
    biggest = next(t for t in general if t.year == max(sizes, key=sizes.__getitem__))
    assert biggest.gap is not None
    if biggest.executed_only and notes is not None:
        extra = sum((i.executed or Decimal(0) for i in biggest.executed_only), Decimal(0))
        points.append(
            KeyPoint(
                f"En euros, l’écart le plus grand est celui de {biggest.year} : "
                f"{amount_text(abs(biggest.gap))} {more_or_less(biggest.gap)} "
                f"que le vote. {amount_text(extra)} viennent de "
                f"{_programmes(len(biggest.executed_only), 'qui n’a', 'qui n’ont')} "
                "aucune ligne de budget voté cette année-là. ",
                Cite(notes),
            )
        )
    return tuple(points)


def reading_blocks(total: ve.Total, rows: pd.DataFrame) -> tuple[Paragraph, ...]:
    """Return the answer, its limits and the words of the page, for the last full year."""
    assert total.voted is not None and total.executed is not None and total.gap is not None
    year = total.year
    refunds = rows[
        (rows["year"] == year)
        & (rows["budget_part"] == "BG")
        & rows["programme_code"].isin(ve.REFUND_PROGRAMMES)
    ]
    refunded = sum((e for e in refunds["executed"] if e is not None), Decimal(0))
    percent = abs(_percent(total.gap, total.voted) or 0.0)
    held = (
        f"Le total de {year} du budget général contient les remboursements et dégrèvements "
        f"d’impôts (programmes 200 et 201), pour {amount_text(refunded)} dépensés. "
        if refunded
        else ""
    )
    return (
        Paragraph(
            f"En {year}, au budget général, l’État a dépensé {amount_text(total.executed)} pour un "
            f"budget voté de {amount_text(total.voted)} : {amount_text(abs(total.gap))} "
            f"{more_or_less(total.gap)} que le vote, soit {number(percent, 1)} %. Un écart n’est "
            "ni une faute ni une prévision : c’est la différence entre deux chiffres, que cette "
            "page montre sans l’expliquer."
        ),
        Paragraph(
            "Ces chiffres ont des limites. Le budget voté est celui que le Parlement a voté pour "
            "l’année, avant les rectifications en cours d’année ; le budget dépensé (l’exécution) "
            "est celui des comptes de l’État, net des rétablissements de crédits (par exemple une "
            "somme payée à tort et rendue à l’État). Les deux sont comptés en crédits de paiement "
            "(ce que l’État peut payer, ou a payé, dans l’année). Entre le vote et la dépense, le "
            "budget peut être modifié, et l’écart mêle ces décisions. Un programme regroupe les "
            "crédits d’un ministère pour un ensemble cohérent d’actions ; une mission regroupe "
            "plusieurs programmes, et le Parlement vote les crédits du budget général par "
            "mission. Dans les tableaux, un programme est rangé sous le nom le plus récent de sa "
            "mission, y compris pour les années passées."
        ),
        Paragraph(
            held + "Chaque total additionne toutes ses lignes : un programme qui n’a qu’un des "
            "deux budgets compte dans un total seulement, et le tableau des lignes à lire avec "
            "précaution le nomme avec son montant. Au budget général, le budget dépensé contient "
            f"aussi ce que paient les {FONDS_EXPLAINED}. "
            "Le budget voté de cette page ne les contient pas, car les crédits qu’ils "
            "ouvrent s’ajoutent au vote. Sans eux, l’écart serait plus bas : en "
            f"{FUNDS_YEAR}, ils ont payé {amount_text(FUNDS_PAID)}, et le budget dépensé serait "
            "inférieur au budget voté. Source du chiffre de "
            f"{FUNDS_YEAR} : le ",
            FUNDS_BILL,
            ", article 1er.",
        ),
    )


SHOWN_STEPS = tuple(c for c in ve.PATH_STEPS if c != "asymmetric_fungibility")
"""The steps of the table of the path: the moves inside a programme (`asymmetric_fungibility`) are
zero for every programme of the files, but for 0.03 euro of programme 140 in 2023, so the table
leaves them out."""

PATH_FILE = "Du budget voté aux crédits ouverts, par programme"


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


def path_blocks(opened: pd.DataFrame) -> tuple[Block, ...]:
    """Return the section from the vote to the opened credits, for the years that publish them.

    Args:
        opened: The rows with opened credits, from `ve.path_rows`.
    """
    lines_of_path = []
    for (year, part), group in sorted(
        opened.groupby(["year", "budget_part"]), key=lambda kv: (kv[0][0], ve.PARTS.index(kv[0][1]))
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
        caption="Du budget voté aux crédits ouverts, étape par étape",
    )
    sentences = []
    for r in ve.each(ve.broken_paths(opened)):
        label = f"le programme {r.programme_code} ({short(r.programme_label)}) en {r.year}"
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
    return (
        Paragraph(
            "Entre le budget voté et le budget dépensé, le budget est modifié : rectifications en "
            "cours d’année (par une autre loi de finances ou par un décret qui annule des "
            "crédits), reports de l’année précédente, mouvements réglementaires (par exemple des "
            f"virements et des transferts entre programmes), puis les {FONDS_EXPLAINED}, dans la "
            "colonne « Fonds de concours ». Les fichiers donnent ces étapes et les crédits ouverts "
            "de 2023 à 2025 seulement. La colonne « Manque » est la différence entre les crédits "
            "ouverts et la somme des étapes ; un chemin n’est complet que lorsqu’elle est nulle "
            "(à un euro près, car les montants sont arrondis)."
        ),
        table,
        Paragraph(
            text.rstrip(),
            JsOnly(
                f" Le chemin de chaque programme est dans le fichier « {PATH_FILE} » (CSV), à "
                "télécharger dans le bloc « Sources et méthode »."
            ),
        ),
    )


def build(
    programmes: Mart,
    by_title: Mart,
    staff_sections: tuple[Section, ...] = (),
    staff_downloads: tuple[Download, ...] = (),
) -> Content:
    """Return the content of the page from its two marts."""
    rows = ve.prepare(programmes.rows)
    totals = ve.totals(rows)
    last = ve.last_complete_year(rows)
    latest = next(t for t in totals if t.year == last and t.part == "BG")
    picked = controls(rows, last)
    general = general_totals(totals)
    figure = chart(
        "depenses",
        "Budget voté et budget dépensé, par année",
        drawing(rows, picked),
        picked,
        Table(
            "Programme",
            (
                Column("Budget voté (M€)", 1),
                Column("Budget dépensé (M€)", 1),
                Column("Écart (M€)", 1),
                Column("Écart (%)", 1),
            ),
            tuple(table_rows(rows)),
        ),
        system=WORLD,
        sources=CREDITS_SOURCES,
        readings=choice_readings(rows, general),
        key=stages("spending", "Budget voté", "Budget dépensé"),
        file=PROGRAMMES_FILE,
    )
    lines_of_notes = notes_rows(rows, ve.prepare(by_title.rows))
    notes = (
        Table(
            "Ligne",
            (Column("Budget voté (M€)", 1), Column("Budget dépensé (M€)", 1), Column("À savoir")),
            tuple(lines_of_notes),
            caption="Lignes à lire avec précaution : ce qui compte dans un seul des deux totaux "
            "et ce qui change l’écart",
        )
        if lines_of_notes
        else None
    )
    gap_figure = gap_blocks(general)
    blocks: list[Block] = [
        *reading_blocks(latest, rows),
        *gap_figure,
        Paragraph(
            JsOnly(
                "Les trois choix ci-dessous changent le ",
                Cite(figure),
                ", son tableau"
                + (" et le tableau des lignes à lire avec précaution" if notes is not None else "")
                + ". ",
            ),
            "Sans choix de mission ni de programme, le graphique additionne le budget général "
            "seul.",
            JsOnly(" Un triangle marque l’année choisie."),
        ),
        figure,
    ]
    if notes is not None:
        blocks += [Paragraph("Les lignes à lire avec précaution : ", Cite(notes), "."), notes]
    opened = ve.path_rows(rows)
    paths = path_blocks(opened) if not opened.empty else ()
    return Content(
        blocks=tuple(blocks),
        sections=(
            *((Section("Du budget voté aux crédits ouverts", paths),) if paths else ()),
            *staff_sections,
        ),
        key_figures=key_figures(latest),
        key_points=key_points(totals, gap_figure[1], notes),
        facts=(
            Fact("Dernière année complète", str(last)),
            Fact("Années couvertes", f"{rows['year'].min()} à {rows['year'].max()}"),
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
        depenses_effectifs.sections(marts),
        depenses_effectifs.downloads(marts),
    )


PAGE = Page(
    path="depenses.html",
    title="Dépenses",
    heading="L’État dépense-t-il ce que le Parlement a voté ?",
    folder="spending",
    content=content,
    marts=(PROGRAMMES, TITLE_GROUPS, depenses_effectifs.STAFF),
    method=MethodPage.VOTE_AND_EXECUTION,
)
