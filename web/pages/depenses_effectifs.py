"""The section « Effectifs : voté et exécuté » of the page « Dépenses ».

Design references, taken from the sources of the section and not from a template:

- The table follows the annexes of the law of settlement, which give the staff of each mission and
  programme in ETPT next to the figure of the finance law: the voted figure, the executed one and
  the gap, in the same columns as the amounts of the page.
- The chart of the years pairs a hollow bar (voted) and a filled bar (executed), as every voted
  amount of the site is drawn (`web.chart_look`).

The section reads the mart `staff_voted_executed` (`projects.public_finance.staff_voted_executed`)
and says that the data are not yet published while the mart is not (`web.marts.NOT_PUBLISHED`).
"""

from collections.abc import Mapping
from dataclasses import replace
from typing import Any

import pandas as pd

from core.publish.mart import Mart
from web import voted_executed as ve
from web.amounts import by_sign, more_or_less
from web.chart_forms import stage_bars
from web.charts import chart, stages
from web.marts import mart_blocks, none_if_missing
from web.model import (
    NOT_COMPUTABLE,
    Block,
    Break,
    Column,
    Download,
    Filter,
    Fold,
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
from web.readings import NEITHER, by_year, reading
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
"""The name of the file of the section, one row for each programme and year."""
YEARS_STAGES = ("Emplois votés", "ETPT exécutés")
"""The names of the two bars of a year."""
STAFF_FIRST_ROWS = 6
"""The missions that the staff table shows before its button, because its rows are tall."""
ETPT = (
    "Les effectifs de l’État sont comptés ici en équivalents temps plein travaillés (ETPT). "
    "Un ETPT n’est pas une personne : une personne qui travaille à mi-temps toute "
    "l’année, ou à plein temps pendant six mois, compte pour 0,5 ETPT."
)
CEILING_LINE = (
    "Le chiffre d’un programme n’est pas le plafond d’emplois que le Parlement vote, et les "
    "emplois payés par les opérateurs de l’État ne sont pas comptés"
)
CEILING = (
    "La loi de finances fixe les plafonds d’emplois par ministère et par budget annexe (loi "
    "organique relative aux lois de finances, article 34), pas par programme."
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


def general_budget_only(rows: pd.DataFrame) -> str:
    """Return the sentence on the years whose rows lack a budget part that other years have.

    The sentence is empty when every year has the same budget parts. It speaks of the voted total
    when these years have no executed figure, because it follows a sentence on the executed staff.
    """
    every = set(rows["budget_part"])
    years = sorted(
        int(year)
        for year in rows["year"].unique()
        if set(rows.loc[rows["year"] == year, "budget_part"]) != every
    )
    if not years:
        return ""
    total = (
        "total" if rows.loc[rows["year"].isin(years), "executed"].notna().any() else "total voté"
    )
    return (
        f"{period(years)}, le {total} est celui du budget général seul : les fichiers lus ici ne "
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


def answer(last: int, latest: Mapping[Any, float]) -> str:
    """Return the first sentences of the section: the last year with both stages and its gap.

    Args:
        last: The year.
        latest: The totals of the year, from `_sum`.
    """
    gap, pct = latest["gap"], latest["gap_pct"]
    return (
        f"En {last}, l’État (budget général et budgets annexes) a compté "
        f"{full_time(latest['executed'])} exécutés pour {number(latest['voted'], 0)} emplois "
        f"votés : {full_time(abs(gap))} {more_or_less(gap)}, soit {number(abs(pct), 1)} %. "
        "Un écart n’est pas une faute : c’est la différence entre deux chiffres."
    )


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


GAP_WORDS = by_sign(
    "de moins que les emplois votés",
    "de plus que les emplois votés",
    "d’écart avec les emplois votés",
)
"""Follows the size of the gap of a year: « 36 624 ETPT de moins que les emplois votés »."""

COLUMNS = (
    Column("Emplois votés (ETPT)", 0),
    Column("ETPT exécutés", 0),
    Column("Écart (ETPT)", 0),
    Column("Écart (%)", 1),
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


def years_of(rows: pd.DataFrame, stage: str) -> list[int]:
    """Return the years that have a figure of a stage, `voted` or `executed`."""
    return sorted(int(y) for y in rows.loc[rows[stage].notna(), "year"].unique())


def years_with_both(rows: pd.DataFrame) -> list[int]:
    """Return the years that have a figure of both stages, whose gap can be computed."""
    return sorted(set(years_of(rows, "voted")) & set(years_of(rows, "executed")))


def year_control(rows: pd.DataFrame) -> Select:
    """Return the control of the year, which the blocks and the file of the section share.

    It offers the years with both stages and opens on the last one.
    """
    both = years_with_both(rows)
    return Select(
        YEAR_CONTROL,
        "Année du tableau par mission",
        tuple(Option(y, str(y)) for y in both),
        both[-1],
    )


def blocks_of(staff: Mart) -> tuple[Block, ...]:
    """Return the blocks of the section, from the mart."""
    rows = staff.rows
    year, both = year_control(rows), years_with_both(rows)
    totals = _sum(rows, ["year"])
    missions = _sum(rows, ["year", "mission_family"])
    missions["name"] = missions["mission_family"].map(MISSION_NAMES)
    last = both[-1]
    moved_in = aides(rows, totals)
    broken = None if moved_in is None else Break(AIDES_YEAR)
    years_table = Table(
        "Année",
        COLUMNS,
        tuple(Row(str(int(r["year"])), _cells(r)) for _, r in totals[::-1].iterrows()),
        caption="Emplois votés, ETPT exécutés et écart, par année",
        broken=broken,
    )
    gap_of = dict(zip(totals["year"], totals["gap"], strict=True))
    executed = list(zip(totals["year"], totals["executed"], strict=True))
    fewer_parts = general_budget_only(rows)
    said = (
        reading(by_year(executed), full_time, subject="exécutés", after=fewer_parts)
        if broken is None
        else replace(
            reading(
                by_year((y, value) for y, value in executed if y >= broken.year),
                full_time,
                subject="exécutés",
                extremes=NEITHER,
                after=" ".join(part for part in (AIDES_NOTE, fewer_parts) if part),
            ),
            broken=broken,
        )
    )
    years_chart = chart(
        "effectifs",
        "Emplois de l’État, votés et exécutés, par année",
        stage_bars(
            zip(totals["year"], totals["voted"] / 1000, totals["executed"] / 1000, strict=True),
            "spending",
            YEARS_STAGES,
            unit="Milliers d’ETPT",
            broken=broken,
            picked=year,
        ),
        (year,),
        years_table,
        system=WORLD,
        sources=CREDITS_SOURCES,
        readings=tuple(
            replace(
                said,
                figure=full_time(abs(gap_of[y])),
                beside=f"{GAP_WORDS(gap_of[y])} en {y}",
                keys={YEAR_CONTROL: y},
            )
            for y in both
        ),
        key=stages("spending", *YEARS_STAGES),
        file=STAFF_FILE,
    )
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
        caption="Emplois votés, ETPT exécutés et écart, par mission",
        first=STAFF_FIRST_ROWS,
        row_name="mission",
    )
    cover = f"{period(both)}, les fichiers lus ici donnent les deux chiffres. "
    if voted_only := [y for y in years_of(rows, "voted") if y not in both]:
        cover += f"{period(voted_only)}, ils ne donnent que les emplois votés. "
    if executed_only := [y for y in years_of(rows, "executed") if y not in both]:
        cover += f"{period(executed_only)}, ils ne donnent que les ETPT exécutés. "
    cover += "Pour une année qui n’a qu’un des deux, l’écart n’est pas calculable."
    blocks: list[Block] = [
        Paragraph(answer(last, totals.set_index("year").loc[last].to_dict())),
        Paragraph(ETPT),
        years_chart,
        missions_table,
        Fold(
            "Les emplois votés, les ETPT exécutés et l’écart de chaque année, de "
            f"{int(totals['year'].min())} à {int(totals['year'].max())}",
            (years_table, Paragraph(cover)),
        ),
    ]
    if notes := one_stage_notes(rows, both):
        blocks.append(
            Fold(
                "Des programmes n’ont qu’un des deux chiffres : leur écart n’est pas calculable",
                (Paragraph(" ".join(notes)),),
            )
        )
    if moved_in is not None:
        blocks.append(
            Fold(
                f"Depuis {AIDES_YEAR}, des accompagnants d’élèves que l’État payait déjà sont "
                "entrés dans ce compte",
                (moved_in,),
            )
        )
    if (moved := transfers(rows)) is not None:
        blocks.append(
            Fold(
                "L’écart d’une mission peut contenir un transfert d’emplois entre programmes",
                (moved,),
            )
        )
    blocks.append(Fold(CEILING_LINE, (Paragraph(CEILING),)))
    return tuple(blocks)


def download_of(staff: Mart) -> Download:
    """Return the file of the section, from the mart."""
    return Download(
        STAFF_FILE,
        "Emplois votés et ETPT exécutés, par programme",
        download_frame(staff.rows),
        (STAFF,),
        (Filter(year_control(staff.rows), column=YEAR_COLUMN),),
    )


def sections(marts: Marts) -> tuple[Section, ...]:
    """Return the section: its blocks, or the message that the data are not yet published."""
    return (Section(HEADING, mart_blocks(marts, blocks_of, STAFF)),)


def downloads(marts: Marts) -> tuple[Download, ...]:
    """Return the file of the section, or nothing while the mart is not published."""
    staff = marts[STAFF]
    return () if staff is None else (download_of(staff),)
