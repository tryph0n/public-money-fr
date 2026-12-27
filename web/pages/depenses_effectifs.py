"""The section « Effectifs : voté et exécuté » of the page « Dépenses : voté et exécuté ».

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

import textwrap

import altair as alt
import pandas as pd

from core.publish.mart import Mart
from web import voted_executed as ve
from web.charts import chart, chosen, fill, five_years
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
    Row,
    Section,
    Select,
    Table,
    Value,
)
from web.typography import french, number

STAFF = MartRef(
    "finance",
    "staff_voted_executed",
    (
        "year",
        "budget_part",
        "programme_code",
        "programme_label",
        "mission_family",
        "mission_label",
        "voted",
        "executed",
        "gap_fte",
        "gap_pct",
        "no_gap_reason",
    ),
)

HEADING = "Effectifs : voté et exécuté"
YEAR_CONTROL = "annee_effectifs"
CHART_HEIGHT = 260
LINE_HEIGHT = 15
"""The height of one line of a mission name in the chart of the missions, in pixels."""
NAME_WIDTH = 28
"""The characters of a line of a mission name in the chart of the missions: a name goes on several
lines, never cut, so that a phone reads each name in full and keeps room for the bars."""
NO_LABEL_LIMIT = 0
"""The `labelLimit` of the names of the missions: 0 is no limit, because Vega cuts a name that has
several lines as a whole, with an ellipsis, wherever the limit lies."""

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


def _span(years: list[int]) -> str:
    """Return « de 2017 à 2023 » for years in a row, « en 2021 » for one, else « en 2021, 2023 »."""
    if len(years) > 1 and years == list(range(years[0], years[-1] + 1)):
        return f"de {years[0]} à {years[-1]}"
    return "en " + ", ".join(str(year) for year in years)


def _capital(text: str) -> str:
    return text[0].upper() + text[1:]


def _wrapped(name: str) -> str:
    """Return a mission name on lines of at most `NAME_WIDTH` characters, cut at spaces."""
    return "\n".join(textwrap.wrap(french(name), NAME_WIDTH))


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
        f"{_capital(_span(years))}, le total est celui du budget général seul : ces fichiers ne "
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

    def bars(field: str, stage: str, name: str) -> alt.Chart:
        return (  # type: ignore[no-any-return]
            base.transform_calculate(stage=f"'{name}'")
            .mark_bar(**fill("spending", stage))  # type: ignore[arg-type]
            .encode(
                x=alt.X(
                    "y:O",
                    title=None,
                    scale=alt.Scale(domain=years),
                    axis=alt.Axis(labelAngle=0, values=five_years(years)),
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
    return (  # type: ignore[no-any-return]
        alt.Chart(records)
        .transform_filter(alt.datum.y == chosen(year))
        .mark_bar(**fill("spending", "outturn"))  # type: ignore[arg-type]
        .encode(
            y=alt.Y(
                "m:N",
                title=None,
                sort="x",
                axis=alt.Axis(
                    labelLimit=NO_LABEL_LIMIT,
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
            x=alt.X("gap:Q", title="Écart, en ETPT", axis=alt.Axis(format=",.0f")),
        )
        .properties(height=alt.Step(lines * LINE_HEIGHT + 6), width="container")
    )


def transfers(rows: pd.DataFrame, names: dict[str, str]) -> Paragraph | None:
    """Return the paragraph on the jobs that pass from a programme to another, or None.

    It says what two documents give (`TRANSFER_COURT`, `TRANSFER_RAP`) and reads the voted staff
    and the names of the missions from the mart. A sentence is left out when the rows that it names
    are not in the mart, and the paragraph with it when no sentence is left.
    """

    def one(year: int, programme: str) -> pd.Series | None:
        found = rows[(rows["year"] == year) & (rows["programme_code"] == programme)]
        return None if found.empty else found.iloc[0]

    source, target = one(TRANSFER_YEAR, TRANSFER_FROM), one(TRANSFER_YEAR, TRANSFER_TO)
    city = one(TRANSFER_CITY_YEAR, TRANSFER_CITY)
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
            f"« {names[source['mission_family']]} » et le second dans la mission "
            f"« {names[target['mission_family']]} ». Ces emplois sont comptés dans l’exécution du "
            f"programme {TRANSFER_TO} : ils sont donc dans les deux totaux de l’État.",
        ]
    if city is not None and pd.notna(city["voted"]):
        parts += [
            f" Au programme {TRANSFER_CITY} ({city['programme_label']}), "
            f"{number(TRANSFER_CITY_ETPT, 1)} ETPT sont transférés à d’autres programmes en "
            f"{TRANSFER_CITY_YEAR}, pour {number(city['voted'], 0)} votés (",
            TRANSFER_RAP,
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


def download_frame(rows: pd.DataFrame, names: dict[str, str]) -> pd.DataFrame:
    """Return the rows of the file: every programme row, with French column names.

    The column `annee_effectifs` is the control of the section.
    """
    frame = pd.DataFrame(
        {
            YEAR_CONTROL: rows["year"],
            "partie": rows["budget_part"],
            "mission": rows["mission_family"].map(names),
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
    found = (
        rows.dropna(subset=["mission_label"])
        .sort_values("year")
        .groupby("mission_family")["mission_label"]
        .last()
        .to_dict()
    )
    names = {str(f): str(found.get(f, f)) for f in rows["mission_family"].unique()}
    missions = _sum(rows, ["year", "mission_family"])
    missions["name"] = missions["mission_family"].map(names)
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
    years_chart = chart(
        "effectifs",
        "Emplois votés (barres creuses) et ETPT exécutés (barres pleines), par année",
        years_drawing(totals),
        (),
        years_table,
    )
    by_year = totals.set_index("year")
    latest = by_year.loc[last].to_dict()
    missions_table = Table(
        "Mission",
        COLUMNS,
        tuple(
            Row(r["name"], _cells(r), keys={YEAR_CONTROL: int(r["year"])})
            for _, r in missions[missions["year"].isin(both)]
            .sort_values(["year", "name"])
            .iterrows()
        ),
    )
    missions_chart = chart(
        "effectifs-missions",
        f"Écart des ETPT exécutés aux emplois votés, par mission, pour l’année choisie ({last} à "
        "l’ouverture de la page)",
        missions_drawing(missions, year),
        (year,),
        missions_table,
    )
    voted_only = [y for y in years_of["voted"] if y not in both]
    executed_only = [y for y in years_of["executed"] if y not in both]
    cover = f"Les fichiers lus ici donnent les deux chiffres {_span(both)}. " if both else ""
    if voted_only:
        cover += f"{_capital(_span(voted_only))}, ils ne donnent que les emplois votés. "
    if executed_only:
        cover += f"{_capital(_span(executed_only))}, ils ne donnent que les ETPT exécutés. "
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
    moved = transfers(rows, names)
    if moved is not None:
        blocks.append(moved)
    blocks.append(missions_chart)
    download = Download(
        "effectifs",
        "Emplois votés et ETPT exécutés, par programme",
        download_frame(rows, names),
        (STAFF,),
        (Filter(year),),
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
