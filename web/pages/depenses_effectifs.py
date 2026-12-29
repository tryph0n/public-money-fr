"""The section « Effectifs : voté et exécuté » of the page « Dépenses ».

Design references, taken from the sources of the section and not from a template:

- The table follows the annexes of the law of settlement, which give the staff of each mission and
  programme in ETPT next to the figure of the finance law: the voted figure, the executed one and
  the gap, in the same columns as the amounts of the page.
- The chart of the years pairs a hollow bar (voted) and a filled bar (executed), as every voted
  amount of the site is drawn (`web.chart_look`).
- The chart of the missions is a bar of the gap of each mission from a line at zero, because a gap
  has a sign and a length: the mission names are on the left, where a phone has room to read them.

The section reads the mart `staff_voted_executed` (`projects.public_finance.staff_voted_executed`)
and says that the data are not yet published while the mart is not (`web.marts.NOT_PUBLISHED`).
"""

import json
import math
import textwrap
from collections.abc import Iterable
from dataclasses import replace
from typing import cast

import altair as alt
import pandas as pd

from core.publish.mart import Mart
from web import voted_executed as ve
from web.amounts import by_sign
from web.charts import Stage, chart, chosen, fill, five_years, stages
from web.marts import mart_blocks, none_if_missing
from web.model import (
    NOT_COMPUTABLE,
    Block,
    Cite,
    Column,
    Download,
    Filter,
    Link,
    MartRef,
    Marts,
    Option,
    Paragraph,
    Reading,
    Row,
    Section,
    Select,
    Table,
    Value,
)
from web.readings import HIGHEST, NEITHER, TOP, by_year, ranking, reading
from web.state_budget import CREDITS_SOURCES, MISSION_NAMES, WORLD
from web.typography import alphabetical, number, period

STAFF = MartRef(
    "finance",
    "staff_voted_executed",
    (
        "year",
        "budget_part",
        "programme_code",
        "programme_label",
        "mission_family",
        "voted",
        "executed",
        "gap_fte",
        "gap_pct",
        "no_gap_reason",
    ),
)

HEADING = "Effectifs : voté et exécuté"
YEAR_CONTROL = "annee_effectifs"
YEAR_COLUMN = "annee"
STAFF_FILE = "effectifs"
"""The name of the file of the two charts, one row for each programme and year."""
CHART_HEIGHT = 260
LINE_HEIGHT = 15
"""The height of one line of a mission name in the chart of the missions, in pixels."""
NAME_WIDTH = 28
"""The characters of a line of a mission name in the chart of the missions: a name goes on several
lines, never cut, so that a phone reads each name in full and keeps room for the bars."""
NO_LABEL_LIMIT = 0
"""The `labelLimit` of the names of the missions: 0 is no limit, because Vega cuts a name that has
several lines as a whole, with an ellipsis, wherever the limit lies."""

LABEL_SPACE = 55
"""The width in pixels that a label of the axis of the gap needs, with the space around it (a label
such as « −10 000 » is about 50 px wide)."""
MOST_LABELS = 5
"""The labels that the axis of the gap shows at most, on a wide screen."""

ETPT = (
    "Les effectifs de l’État sont comptés ici en équivalents temps plein travaillés (ETPT). "
    "Un ETPT n’est pas une personne : une personne qui travaille à mi-temps toute "
    "l’année, ou à plein temps pendant six mois, compte pour 0,5 ETPT."
)
CEILING = (
    "Le chiffre d’un programme n’est pas le plafond d’emplois que le Parlement vote : la loi de "
    "finances fixe ces plafonds par ministère et par budget annexe (loi organique relative aux "
    "lois de finances, article 34). Les emplois payés par les opérateurs de l’État ne sont pas "
    "comptés."
)

TRANSFER_YEAR = 2017
TRANSFER_FROM = "337"
TRANSFER_TO = "217"
TRANSFER_COURT = Link(
    "Cour des comptes, exécution budgétaire 2017, p. 43",
    "https://www.ccomptes.fr/sites/default/files/2018-05/NEB-2017-Egalite-territoires-logement.pdf",
)
"""The note of the Cour des comptes on the mission « Égalité des territoires et logement » of 2017.

The page printed 43 is the page 43 of the PDF: « En gestion, l’ensemble des moyens de ce programme
est transféré vers le programme 217 » (programme 337, section 2.1). Page 45 says it again, with the
decree n° 2017-681 of 28 April 2017 and, in note 109, the 12 288 ETPT."""
TRANSFER_CITY_YEAR = 2022
TRANSFER_CITY = "147"
TRANSFER_CITY_ETPT = 264.5
TRANSFER_RAP = Link(
    "rapport annuel de performances 2023, p. 217",
    "https://questions.assemblee-nationale.fr/dyn/contenu/visualisation/826932/file/"
    "Coh%C3%A9sion%20des%20territoires",
)
"""The annual performance report of 2023 of the mission « Cohésion des territoires ».

Page 217 of the PDF, programme 147, table « Emplois rémunérés par le programme »: « Transferts de
gestion 2022 » is -264,50 ETPT. The 291 ETPT voted come from the mart, not from this report. In
2023 the report gives -249,25 ETPT, but programme 147 has no executed row that year, so the gap of
its mission is not computed and the text does not claim it."""

AIDES_YEAR = 2023
"""The year from which the rest of the staff that supports disabled pupils (AESH) moves into the
count.

The State paid them before from the same programme, on credits that are not staff costs (« hors
titre 2 »), and an ETPT is counted only on staff costs (« titre 2 »)."""
AIDES = "230"
AIDES_OUTSIDE_ETPT = 41056
"""The ETPT of the AESH « hors titre 2 » in 2022: the State pays them and the count lacks them."""
AIDES_OUTSIDE = Link(
    "rapport annuel de performances 2023 de l’enseignement scolaire, p. 160",
    "https://www2.assemblee-nationale.fr/static/16/pdf/RAP2023_BG_Enseignement_scolaire_EC.pdf",
)
"""The annual performance report of 2023 of the mission « Enseignement scolaire ».

Page 160, programme 230, « Dépenses de rémunération des accompagnants d’élèves en situation de
handicap »: 35,107 ETPT « T2 » and 41,056 « HT2 » in 2022, then 43,634 and 35,182 in 2023. Page 154
explains the gap of the programme in 2023 (`AIDES_GAP`): « les sous exécutions successives des
mesures de périmètre liée au passage sur le titre 2 des AESH ». Page 153 counts 3,065 ETPT of
« assistants d’éducation » in 2023 and none in 2022: they move in the same way."""
AIDES_GAP = Link(
    "rapport annuel de performances 2023 de l’enseignement scolaire, p. 154", AIDES_OUTSIDE.url
)
AIDES_ANSWER = Link(
    "réponse du Gouvernement à la question écrite n° 10088",
    "https://www.assemblee-nationale.fr/dyn/17/questions/QANR5L17QE10088",
)
"""The answer of 23 December 2025: « En 2023 et 2024, tous les AESH ont été transférés sous plafond
d'emplois »."""
AIDES_FIRST = Link(
    "Sénat, rapport sur le projet de loi de finances pour 2018, p. 23",
    "https://www.senat.fr/rap/l17-108-314/l17-108-3141.pdf",
)
"""The first move, of 2018: « 6 400 ETPT résultant de la transformation de contrats aidés en
contrats d’accompagnement d’élèves en situation de handicap »."""
AIDES_NOTE = (
    f"Depuis {AIDES_YEAR}, des accompagnants d’élèves en situation de handicap que l’État payait "
    "déjà sont entrés dans ce compte : ces années ne se comparent pas directement aux précédentes."
)
"""What the sentence of the chart of the years says of the move."""


def _wrapped(name: str) -> str:
    """Return a mission name on lines of at most `NAME_WIDTH` characters, cut at spaces."""
    return "\n".join(textwrap.wrap(name, NAME_WIDTH))


def general_budget_only(rows: pd.DataFrame) -> str:
    """Return the sentence on the years whose rows lack a budget part that other years have.

    The sentence is empty when every year has the same budget parts.
    """
    every = set(rows["budget_part"])
    years = sorted(
        int(year)
        for year in rows["year"].unique()
        if set(rows.loc[rows["year"] == year, "budget_part"]) != every
    )
    if not years:
        return ""
    return (
        f"{period(years)}, le total est celui du budget général seul : ces fichiers ne "
        "donnent pas les emplois des budgets annexes "
        + ("de cette année." if len(years) == 1 else "de ces années.")
    )


def _sum(frame: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    """Return the voted and executed sums of each group, and their gap where both exist.

    A group sums all its rows, as the totals of the page do: a programme with one stage counts in
    one sum only. A group with no figure of a stage has none (never zero).
    """
    total = frame.groupby(by)[["voted", "executed"]].sum(min_count=1).reset_index()
    both = total["voted"].notna() & total["executed"].notna()
    total["gap"] = (total["executed"] - total["voted"]).where(both)
    total["gap_pct"] = (total["gap"] / total["voted"].abs() * 100).where(
        both & (total["voted"] != 0)
    )
    return total


def _cells(row: pd.Series) -> tuple[Value, ...]:
    """Return voted, executed, gap and its percent of a sum, with « non calculable » for a gap."""
    gap = none_if_missing(row["gap"])
    pct = none_if_missing(row["gap_pct"])
    return (
        none_if_missing(row["voted"]),
        none_if_missing(row["executed"]),
        NOT_COMPUTABLE if gap is None else gap,
        NOT_COMPUTABLE if pct is None else pct,
    )


def full_time(value: float) -> str:
    """Return a number of full-time equivalents with its unit."""
    return f"{number(value, 0)} ETPT"


def missions_reading(year: int, missions: pd.DataFrame, total: object) -> Reading:
    """Return the gap of all the missions in a year, and the highest and lowest ones."""
    of_year = missions[missions["year"] == year]
    gaps = list(zip(of_year["name"], of_year["gap"], strict=True))
    return ranking(
        f"en {year}",
        ("toutes les missions", total),
        {HIGHEST: gaps},
        full_time,
        lowest=True,
        meaning=by_sign(
            "moins d’ETPT exécutés que d’emplois votés",
            "plus d’ETPT exécutés que d’emplois votés",
            "autant d’ETPT exécutés que d’emplois votés",
        ),
    )


COLUMNS = (
    Column("Emplois votés (ETPT)", 0),
    Column("ETPT exécutés", 0),
    Column("Écart (ETPT)", 0),
    Column("Écart (%)", 1),
)


def years_drawing(totals: pd.DataFrame) -> alt.LayerChart:
    """Return the chart of the years: hollow bars for the voted, filled ones for the executed."""
    records = pd.DataFrame(
        {
            "y": totals["year"],
            "v": totals["voted"] / 1000,
            "e": totals["executed"] / 1000,
        }
    )
    years = [int(y) for y in totals["year"]]
    base = alt.Chart(records)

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
                y=alt.Y(f"{field}:Q", title="Milliers d’ETPT"),
            )
        )

    return alt.layer(  # type: ignore[return-value]
        bars("v", "voted", "voted"),
        bars("e", "outturn", "executed"),
        height=CHART_HEIGHT,
        width="container",
    )


def nice_steps() -> Iterable[int]:
    """Yield 1, 2, 5, 10, 20, 50, ... without end."""
    power = 1
    while True:
        for factor in (1, 2, 5):
            yield factor * power
        power *= 10


def axis_ticks(low: float, high: float, labels: int) -> list[int]:
    """Return the values of the axis of the gap for a year: zero, and others, at most `labels`.

    Vega chooses its ticks from the width and hides the labels that overlap, so a year whose gaps
    run on both sides of zero could keep only the zero on a phone. These values are of the data
    of the year: multiples of a round step, far enough from each other to hold `labels` labels
    on the width of the axis. When no multiple but zero is in the range, the other value is the
    largest gap rounded down to a multiple of half a power of ten, so the axis shows zero and one
    other value.

    Args:
        low: The smallest gap of the year, at most 0.
        high: The largest gap of the year, at least 0.
        labels: The labels that fit on the axis, at least 2.

    Returns:
        The values in ascending order.
    """
    if low == high == 0:
        return [0]
    step = next(s for s in nice_steps() if s >= (high - low) / (labels - 1))
    ticks = [step * k for k in range(math.ceil(low / step), math.floor(high / step) + 1)]
    if len(ticks) >= 2:
        return ticks
    largest = low if -low >= high else high
    unit = max(1, 10 ** math.floor(math.log10(abs(largest))) // 2)
    return sorted({0, int(math.copysign(abs(largest) // unit * unit, largest))})


def axis_values(records: pd.DataFrame, year: Select) -> alt.ExprRef:
    """Return the values of the axis of the gap: the ones of the chosen year, for the width.

    The expression reads the year of the control and the width of the chart, and takes the list
    that `axis_ticks` made for the number of labels that this width holds.

    Args:
        records: The rows of the chart, with the columns `y` (year) and `gap`.
        year: The control of the year.
    """
    by_year = {}
    for of_year, gaps in records.groupby("y")["gap"]:
        low, high = min(float(gaps.min()), 0), max(float(gaps.max()), 0)
        by_year[str(int(cast(int, of_year)))] = [
            axis_ticks(low, high, labels) for labels in range(2, MOST_LABELS + 1)
        ]
    wanted = f"max(0, min({MOST_LABELS - 2}, floor(width / {LABEL_SPACE}) - 1))"
    return alt.expr(f"(({json.dumps(by_year)})[toString({year.name})] || [[0]])[{wanted}]")


def missions_drawing(missions: pd.DataFrame, year: Select) -> alt.Chart:
    """Return the chart of the missions: for the chosen year, the gap of each mission, in ETPT."""
    records = pd.DataFrame(
        {
            "y": missions["year"],
            "m": missions["name"].map(_wrapped),
            "gap": missions["gap"],
        }
    ).dropna()
    lines = max(name.count("\n") + 1 for name in records["m"])
    bars = (
        alt.Chart(records)
        .transform_filter(alt.datum.y == chosen(year))
        .mark_bar(**fill("spending", "outturn"))
        .encode(
            y=alt.Y(
                "m:N",
                title=None,
                sort="x",
                axis=alt.Axis(
                    labelLimit=NO_LABEL_LIMIT,
                    labelOverlap=False,
                    labelExpr="split(datum.label, '\\n')",
                    labelOffset={
                        "condition": [
                            {"test": "length(split(datum.label, '\\n')) == 2", "value": -8},
                            {"test": "length(split(datum.label, '\\n')) == 3", "value": -16},
                        ],
                        "value": 0,
                    },
                ),
            ),
            # On a phone the names leave the bars less width than the title: it ends where they end.
            x=alt.X(
                "gap:Q",
                title="Écart, en ETPT",
                axis=alt.Axis(format=",.0f", titleAnchor="end", values=axis_values(records, year)),
            ),
        )
    )
    zero = alt.Chart(pd.DataFrame({"zero": [0]})).mark_rule().encode(x="zero:Q")
    return alt.layer(  # type: ignore[return-value]
        bars,
        zero,
        height=alt.Step(lines * LINE_HEIGHT + 6),
        width="container",
        padding={"left": 5, "right": 20, "top": 5, "bottom": 5},
    )


def row_of(rows: pd.DataFrame, year: int, programme: str) -> pd.Series | None:
    """Return the row of a programme in a year, or None."""
    found = rows[(rows["year"] == year) & (rows["programme_code"] == programme)]
    return None if found.empty else found.iloc[0]


def aides(rows: pd.DataFrame, totals: pd.DataFrame) -> Paragraph | None:
    """Return the paragraph on the staff that the count takes in from `AIDES_YEAR`, or None.

    It compares the year before with the last one, with and without the programme that pays them.
    It is None when the mart lacks the executed staff of the programme in one of the two years:
    the two totals then do not cross the move, or the text could not say what it changes.

    Args:
        rows: The rows of the mart.
        totals: The totals of each year, from `_sum`.
    """
    executed = totals.dropna(subset="executed").set_index("year")["executed"]
    before, last = AIDES_YEAR - 1, int(executed.index.max())
    then, now = row_of(rows, before, AIDES), row_of(rows, last, AIDES)
    if last < AIDES_YEAR or then is None or now is None:
        return None
    if pd.isna(then["executed"]) or pd.isna(now["executed"]):
        return None
    without = [
        number(executed[year] - row["executed"], 0) for year, row in ((before, then), (last, now))
    ]
    return Paragraph(
        f"Ce que ce compte contient change en {AIDES_YEAR}. En {before}, l’État payait "
        f"{number(AIDES_OUTSIDE_ETPT, 0)} ETPT d’accompagnants d’élèves en situation de handicap "
        "(AESH) sans les compter dans ces emplois (",
        AIDES_OUTSIDE,
        "). Les autres AESH y étaient déjà. Depuis les passages de 2023 et 2024, tous sont dans ce "
        "compte (",
        AIDES_ANSWER,
        f"). Ils sont surtout dans le programme {AIDES} ({now['programme_label']}), qui passe de "
        f"{number(then['executed'], 0)} ETPT exécutés en {before} à {number(now['executed'], 0)} "
        f"en {last}. Sans ce programme, le total passe de {without[0]} à {without[1]}. Le "
        "programme a aussi reçu une partie des assistants d’éducation, payés avant de la même "
        "façon, et des emplois créés. Un premier passage, plus petit, date de 2018 (",
        AIDES_FIRST,
        "). Pour une même année, les emplois votés et les ETPT exécutés suivent la même règle.",
    )


def transfers(rows: pd.DataFrame) -> Paragraph | None:
    """Return the paragraph on the transfers that a gap contains, or None.

    It says what three documents give (`TRANSFER_COURT`, `TRANSFER_RAP`, `AIDES_GAP`) and reads the
    staff from the mart. A sentence is left out when the rows that it names are not in the mart, and
    the paragraph with it when no sentence is left.
    """
    source, target = (row_of(rows, TRANSFER_YEAR, code) for code in (TRANSFER_FROM, TRANSFER_TO))
    city, school = row_of(rows, TRANSFER_CITY_YEAR, TRANSFER_CITY), row_of(rows, AIDES_YEAR, AIDES)
    parts: list[str | Link] = [
        "Des emplois votés pour un programme peuvent passer, pendant l’année, à un programme "
        "d’une autre mission : l’écart des deux missions contient alors ce transfert."
    ]
    if source is not None and target is not None and pd.notna(source["voted"]):
        parts += [
            f" En {TRANSFER_YEAR}, l’ensemble des moyens du programme {TRANSFER_FROM} "
            f"({number(source['voted'], 0)} ETPT votés) est transféré au programme {TRANSFER_TO} (",
            TRANSFER_COURT,
            f"). Dans le tableau par mission, le premier est dans la mission "
            f"« {MISSION_NAMES[source['mission_family']]} » et le second dans la mission "
            f"« {MISSION_NAMES[target['mission_family']]} ». Ces emplois sont comptés dans "
            f"l’exécution du programme {TRANSFER_TO} : ils sont donc dans les deux totaux "
            "de l’État.",
        ]
    if city is not None and pd.notna(city["voted"]):
        parts += [
            f" Au programme {TRANSFER_CITY} ({city['programme_label']}), "
            f"{number(TRANSFER_CITY_ETPT, 1)} ETPT sont transférés à d’autres programmes en "
            f"{TRANSFER_CITY_YEAR}, pour {number(city['voted'], 0)} votés (",
            TRANSFER_RAP,
            ").",
        ]
    if school is not None and (gap := none_if_missing(school["gap_fte"])) is not None:
        parts += [
            f" Au programme {AIDES} ({school['programme_label']}), une partie de l’écart de "
            f"{AIDES_YEAR} ({number(gap, 0)} ETPT) vient des accompagnants d’élèves en situation "
            "de handicap : ils sont entrés dans ce compte moins vite que le vote ne le prévoyait (",
            AIDES_GAP,
            ").",
        ]
    return Paragraph(*parts) if len(parts) > 1 else None


def one_stage_notes(rows: pd.DataFrame, both: list[int]) -> list[str]:
    """Return one sentence for each programme of a year with both stages that has one stage only."""
    notes = []
    kept = rows[
        rows["year"].isin(both) & rows["no_gap_reason"].isin(["no_executed_row", "no_voted_row"])
    ]
    for r in ve.each(kept.sort_values(["year", "programme_code"])):
        if r.no_gap_reason == "no_executed_row":
            has = f"{number(r.voted, 2 if r.voted % 1 else 0)} ETPT " + (
                "votés" if r.voted >= 2 else "voté"
            )
            lacks = "le fichier de l’exécution ne donne pas son nombre d’ETPT exécutés"
        else:
            has = f"{number(r.executed, 2 if r.executed % 1 else 0)} ETPT " + (
                "exécutés" if r.executed >= 2 else "exécuté"
            )
            lacks = "le fichier de la loi de finances ne donne pas son nombre d’emplois votés"
        notes.append(
            f"En {r.year}, le programme {r.programme_code} ({r.programme_label}) a {has}, "
            f"et {lacks}."
        )
    return notes


def download_frame(rows: pd.DataFrame) -> pd.DataFrame:
    """Return the rows of the file: every programme row, with French column names.

    The column `annee` is the one that the control of the section filters.
    """
    frame = pd.DataFrame(
        {
            YEAR_COLUMN: rows["year"],
            "partie": rows["budget_part"],
            "mission": rows["mission_family"].map(MISSION_NAMES),
            "programme": rows["programme_code"],
            "libelle_programme": rows["programme_label"],
            "emplois_votes_etpt": rows["voted"],
            "etpt_executes": rows["executed"],
            "ecart_etpt": rows["gap_fte"],
            "ecart_pct": rows["gap_pct"],
            "raison_sans_ecart": rows["no_gap_reason"],
        }
    )
    return frame.astype(object).where(frame.notna(), None)


def blocks_and_download(staff: Mart) -> tuple[tuple[Block, ...], Download]:
    """Return the blocks of the section and its file, from the mart."""
    rows = staff.rows
    years_of = {
        stage: sorted(int(y) for y in rows.loc[rows[stage].notna(), "year"].unique())
        for stage in ("voted", "executed")
    }
    both = sorted(set(years_of["voted"]) & set(years_of["executed"]))
    totals = _sum(rows, ["year"])
    missions = _sum(rows, ["year", "mission_family"])
    missions["name"] = missions["mission_family"].map(MISSION_NAMES)
    last = both[-1]
    year = Select(
        YEAR_CONTROL,
        "Année des missions",
        tuple(Option(y, str(y)) for y in both),
        last,
    )
    years_table = Table(
        "Année",
        COLUMNS,
        tuple(Row(str(int(r["year"])), _cells(r)) for _, r in totals.iterrows()),
    )
    moved_in = aides(rows, totals)
    years_chart = chart(
        "effectifs",
        "Emplois votés et ETPT exécutés, par année",
        years_drawing(totals),
        table=years_table,
        system=WORLD,
        sources=CREDITS_SOURCES,
        readings=(
            reading(
                by_year(zip(totals["year"], totals["executed"], strict=True)),
                full_time,
                subject="exécutés",
                extremes=TOP if moved_in is None else NEITHER,
                after="" if moved_in is None else AIDES_NOTE,
            ),
        ),
        key=stages("spending", "Emplois votés", "ETPT exécutés"),
        file=STAFF_FILE,
    )
    latest = totals.set_index("year").loc[last].to_dict()
    gap_of = dict(zip(totals["year"], totals["gap"], strict=True))
    missions_table = Table(
        "Mission",
        COLUMNS,
        tuple(
            Row(r["name"], _cells(r), keys={YEAR_CONTROL: int(r["year"])})
            for _, r in sorted(
                missions[missions["year"].isin(both)].iterrows(),
                key=lambda row: (row[1]["year"], alphabetical(row[1]["name"])),
            )
        ),
    )
    missions_chart = chart(
        "effectifs-missions",
        "Écart des ETPT exécutés aux emplois votés, par mission",
        missions_drawing(missions, year),
        (year,),
        missions_table,
        system=WORLD,
        sources=CREDITS_SOURCES,
        readings=tuple(
            replace(missions_reading(y, missions, gap_of[y]), keys={YEAR_CONTROL: y}) for y in both
        ),
        file=STAFF_FILE,
        fixed_text=True,
    )
    voted_only = [y for y in years_of["voted"] if y not in both]
    executed_only = [y for y in years_of["executed"] if y not in both]
    cover = f"{period(both)}, les fichiers lus ici donnent les deux chiffres. " if both else ""
    if voted_only:
        cover += f"{period(voted_only)}, ils ne donnent que les emplois votés. "
    if executed_only:
        cover += f"{period(executed_only)}, ils ne donnent que les ETPT exécutés. "
    cover += "Pour une année qui n’a qu’un des deux, l’écart n’est pas calculable."
    cover = " ".join(part for part in (cover, general_budget_only(rows)) if part)
    notes = one_stage_notes(rows, both)
    blocks: list[Block] = [
        Paragraph(ETPT),
        Paragraph(CEILING),
        Paragraph(
            f"En {last}, l’État (budget général et budgets annexes) a compté "
            f"{number(float(latest['executed']), 0)} ETPT exécutés pour "
            f"{number(float(latest['voted']), 0)} emplois votés : "
            f"{number(float(latest['gap']), 0)} ETPT, soit "
            f"{number(float(latest['gap_pct']), 1)} %. Un écart n’est pas une faute : c’est la "
            "différence entre deux chiffres. Le ",
            Cite(years_chart),
            " et son tableau donnent les totaux de chaque année. " + cover,
        ),
        years_chart,
        *(() if moved_in is None else (moved_in,)),
    ]
    if notes:
        blocks.append(
            Paragraph(
                "Programmes dont les fichiers ne donnent qu’un des deux chiffres : "
                + " ".join(notes)
            )
        )
    blocks += [
        Paragraph(
            "Le ",
            Cite(missions_chart),
            " donne, pour l’année choisie, l’écart de chaque mission : une barre à droite est "
            "un nombre d’ETPT exécutés plus grand que celui des emplois votés, une barre à "
            "gauche un nombre plus petit. Une mission qui n’a pas les deux chiffres n’a pas de "
            "barre ; son tableau l’indique.",
        ),
    ]
    moved = transfers(rows)
    if moved is not None:
        blocks.append(moved)
    blocks.append(missions_chart)
    download = Download(
        STAFF_FILE,
        "Emplois votés et ETPT exécutés, par programme",
        download_frame(rows),
        (STAFF,),
        (Filter(year, column=YEAR_COLUMN),),
    )
    return tuple(blocks), download


def sections(marts: Marts) -> tuple[Section, ...]:
    """Return the section: its blocks, or the message that the data are not yet published."""
    return (
        Section(HEADING, mart_blocks(marts, lambda staff: blocks_and_download(staff)[0], STAFF)),
    )


def downloads(marts: Marts) -> tuple[Download, ...]:
    """Return the file of the section, or nothing while the mart is not published."""
    staff = marts[STAFF]
    return () if staff is None else (blocks_and_download(staff)[1],)
