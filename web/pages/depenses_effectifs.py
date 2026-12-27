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
and leaves out the part when the mart is not published (`web.marts.mart_blocks`).
"""

import altair as alt
import pandas as pd

from core.publish.mart import Mart
from web import voted_executed as ve
from web.charts import chart, chosen, fill, five_years
from web.marts import none_if_missing
from web.model import (
    NOT_COMPUTABLE,
    Block,
    Cite,
    Column,
    Download,
    Filter,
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
from web.typography import number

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
MISSION_STEP = 16
"""The height of one mission in the chart of the missions, in pixels."""
LABEL_LIMIT = 150
"""The width of a mission name in the chart of the missions, in pixels, so that a phone keeps
room for the bars."""

ETPT = (
    "Les effectifs de l’État sont comptés ici en emplois en équivalent temps plein travaillé "
    "(ETPT). Un ETPT n’est pas une personne : une personne qui travaille à mi-temps toute "
    "l’année, ou à plein temps pendant six mois, compte pour 0,5 ETPT."
)
CEILING = (
    "Le chiffre d’un programme n’est pas le plafond d’emplois que le Parlement vote : il vote "
    "ces plafonds par ministère pour le budget général, et par budget annexe (loi organique "
    "relative aux lois de finances, article 7, III). Cette partie parle donc des « emplois "
    "votés du programme », et jamais d’un plafond pour une somme de programmes. Les emplois "
    "que paient les opérateurs de l’État ne sont pas comptés : ils sont payés par ces "
    "opérateurs, pas par l’État."
)


def _span(years: list[int]) -> str:
    """Return « de 2017 à 2023 » for years in a row, else the years in a list."""
    if years == list(range(years[0], years[-1] + 1)) and len(years) > 1:
        return f"de {years[0]} à {years[-1]}"
    return ", ".join(str(year) for year in years)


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
        {"y": missions["year"], "m": missions["name"], "gap": missions["gap"]}
    ).dropna()
    return (  # type: ignore[no-any-return]
        alt.Chart(records)
        .transform_filter(alt.datum.y == chosen(year))
        .mark_bar(**fill("spending", "outturn"))  # type: ignore[arg-type]
        .encode(
            y=alt.Y(
                "m:N",
                title=None,
                sort="x",
                axis=alt.Axis(labelLimit=LABEL_LIMIT),
            ),
            x=alt.X("gap:Q", title="Écart, en ETPT", axis=alt.Axis(format=",.0f")),
        )
        .properties(height=alt.Step(MISSION_STEP), width="container")
    )


def one_stage_notes(rows: pd.DataFrame, both: list[int]) -> list[str]:
    """Return one sentence for each programme of a year with both stages that has one stage only."""
    notes = []
    kept = rows[
        rows["year"].isin(both) & rows["no_gap_reason"].isin(["no_executed_row", "no_voted_row"])
    ]
    for r in ve.each(kept.sort_values(["year", "programme_code"])):
        stage, value, absent = (
            ("votés", r.voted, "aucun ETPT exécuté")
            if r.no_gap_reason == "no_executed_row"
            else ("exécutés", r.executed, "aucun emploi voté")
        )
        counted = "le total voté" if r.no_gap_reason == "no_executed_row" else "le total exécuté"
        notes.append(
            f"En {r.year}, le programme {r.programme_code} ({r.programme_label}) a "
            f"{number(value, 2 if value % 1 else 0)} ETPT {stage} et {absent} : il compte dans "
            f"{counted} et pas dans l’autre."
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
        "Écart des ETPT exécutés aux emplois votés, par mission, pour l’année choisie",
        missions_drawing(missions, year),
        (year,),
        missions_table,
    )
    voted_only = [y for y in years_of["voted"] if y not in both]
    executed_only = [y for y in years_of["executed"] if y not in both]
    cover = f"Les deux chiffres existent {_span(both)}. " if both else ""
    if voted_only:
        cover += f"Pour {_span(voted_only)}, seuls les emplois votés sont connus. "
    if executed_only:
        cover += f"Pour {_span(executed_only)}, seuls les ETPT exécutés sont connus. "
    cover += "Pour une année qui n’a qu’un des deux, l’écart n’est pas calculable."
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
            "différence entre deux chiffres. Chaque total additionne toutes ses lignes. Le ",
            Cite(years_chart),
            " et son tableau donnent les totaux de chaque année. " + cover,
        ),
        years_chart,
    ]
    if notes:
        blocks.append(
            Paragraph("Programmes qui n’ont qu’un des deux chiffres : " + " ".join(notes))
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
        missions_chart,
    ]
    download = Download(
        "effectifs",
        "Emplois votés et ETPT exécutés, par programme",
        download_frame(rows, names),
        (STAFF,),
        (Filter(year),),
    )
    return tuple(blocks), download


def sections(marts: Marts) -> tuple[Section, ...]:
    """Return the section, or nothing while the mart is not published (the page still builds)."""
    staff = marts[STAFF]
    return () if staff is None else (Section(HEADING, blocks_and_download(staff)[0]),)


def downloads(marts: Marts) -> tuple[Download, ...]:
    """Return the file of the section, or nothing while the mart is not published."""
    staff = marts[STAFF]
    return () if staff is None else (blocks_and_download(staff)[1],)
