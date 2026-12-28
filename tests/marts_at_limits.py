"""The marts of the site at their size limits, for the weight check of CI.

`uv run python -m tests.marts_at_limits <folder>` writes each mart that a page names with exactly
the rows of its limit (`Builder.max_rows`), so that `PUBLIC_MONEY_MARTS_DIR=<folder>` makes
`web.build` write the heaviest site that the limits allow. It reads no network.

A row must weigh what a real row weighs: one that repeats compresses to nothing. So the rows go
back in time from `LAST_YEAR`, and each row has its own amounts, with as many digits as real ones.

- `REAL_YEARS` makes the marts with many rows in a year. Their labels are real: the ones of the code
  of the project, or the programmes of 2022 that the repository holds.
- Any other mart repeats its fixture rows (`tests/site_marts_support.py`), so a new small mart needs
  no code here.

The draws have a fixed seed, so two runs write the same marts.
"""

import argparse
import logging
import tempfile
from collections.abc import Callable, Sequence
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from random import Random

import pandas as pd

from core.tables.build import Builder, load_builders
from core.tables.nomenclature import normalise_label
from core.tables.writer import read_metadata
from projects.public_finance import assets_and_debt as ad
from projects.public_finance import budget_flows as bf
from projects.public_finance import highlights as hl
from projects.public_finance import revenue_balance as rb
from projects.public_finance import spending_voted_executed as sve
from projects.public_finance import staff_voted_executed as stv
from projects.public_finance import totals_check as tc
from projects.public_finance.highlights_entries import FIGURES
from tests.marts_support import write_marts
from tests.site_marts_support import publish_site_marts
from web.catalog import SITE

ROOT = Path(__file__).resolve().parent.parent
#: The limits of today accept the data of 2030 (`projects.public_finance.mart_limits`); the laws and
#: the forecasts of a year come one year before its accounts.
LAST_YEAR = 2031
EURO, CENT = Decimal(1), Decimal("0.01")
#: Shares of the rows of the real mart of the programmes on 2026-12-28: no voted amount, no executed
#: amount, and a move of credits that is 0.
NO_VOTED, NO_EXECUTED, NO_MOVE = 0.03, 0.05, 0.4
#: The files give the credits opened during the year from 2023.
FIRST_YEAR_OPENED = 2023
#: The executed amounts have cents from 2019; the finance laws vote whole euros.
FIRST_YEAR_CENTS = 2019
#: The files of the spending and of the vote that the entries of `highlights` cite.
EXECUTION_FILES = tuple(i for i in sve.SPENDING_SOURCES if i.startswith(("execution", "plr")))
VOTED_FILES = tuple(i for i in sve.SPENDING_SOURCES if i.startswith(("voted", "lfi")))
#: Rule 5 of `highlights`, a programme with no credits in the voted budget.
NO_CREDITS = 5

Rows = list[dict[str, object]]
Stages = dict[str, Decimal]


def around(draw: Random, amount: float, unit: Decimal = CENT) -> Decimal:
    """Return an amount at most 20% from the given one, to the cent or to the euro."""
    return Decimal(amount * draw.uniform(0.8, 1.2)).quantize(unit)


def billions(draw: Random) -> Decimal:
    return around(draw, 10 ** draw.uniform(9, 11))


def committed_rows(table: str) -> pd.DataFrame:
    """Return the rows of 2022 of a table, typed from the budget report that has all programmes."""
    path = ROOT / "core" / "sources" / "rows" / "rap-synthese-2022" / f"{table}.jsonl"
    rows = pd.read_json(path, lines=True, dtype={"programme_code": str})
    return rows.iloc[1:].drop(columns=["table", "sha256"])  # the first line says which file it is


def nomenclature(years: Sequence[int]) -> pd.DataFrame:
    """Return the programmes of 2022, with the family of their mission, in each year."""
    families = pd.read_csv(ROOT / "core" / "tables" / "mission_families.csv")
    names = dict(
        zip(families["mission_label"].map(normalise_label), families["mission_family"], strict=True)
    )
    labels = committed_rows("label_frame").drop(columns=["year", "source_id"])
    labels["mission_family"] = labels["mission_label"].map(normalise_label).map(names)
    return labels.merge(pd.DataFrame({"year": years}, dtype="int16"), how="cross")


def voted_and_executed(draw: Random, amount: float, units: tuple[Decimal, Decimal]) -> Stages:
    """Return the voted and the executed amount of a programme; a few programmes lack one."""
    lost = draw.random()
    found = {} if lost < NO_VOTED else {"voted": around(draw, amount, units[0])}
    if not NO_VOTED <= lost < NO_VOTED + NO_EXECUTED:
        found["executed"] = around(draw, amount, units[1])
    return found


def opened(draw: Random, voted: Decimal, amount: float) -> Stages:
    """Return the moves of credits from the voted to the opened amount, and the opened amount."""
    moves = {
        stage: Decimal(0) if draw.random() < NO_MOVE else around(draw, amount / 50, EURO)
        for stage in sve.PATH_STAGES[:-1]
    }
    return moves | {sve.PATH_STAGES[-1]: voted + sum(moves.values())}


def budget_lines(years: Sequence[int], draw: Random) -> pd.DataFrame:
    """Return lines of the State budget: each programme of 2022 in each year, other amounts."""
    given = committed_rows("state_budget_lines")
    given = given[(given["credit_type"] == "CP") & (given["stage"] == "executed")]
    rows: Rows = []
    for year in years:
        source_id = sve.SPENDING_SOURCES[year % len(sve.SPENDING_SOURCES)]
        for line in given.to_dict("records"):
            units = (EURO, CENT if year >= FIRST_YEAR_CENTS else EURO)
            amounts = voted_and_executed(draw, line["amount_eur"], units)
            if year >= FIRST_YEAR_OPENED and "voted" in amounts:
                amounts |= opened(draw, amounts["voted"], line["amount_eur"])
            rows += [
                {**line, "year": year, "stage": s, "amount_eur": a, "source_id": source_id}
                for s, a in amounts.items()
            ]
    return pd.DataFrame(rows).astype({"year": "int16"})


def spending_by_programme(years: Sequence[int], draw: Random) -> pd.DataFrame:
    return sve.spending(budget_lines(years, draw), nomenclature(years), by_title_group=False)


def spending_by_title(years: Sequence[int], draw: Random) -> pd.DataFrame:
    return sve.spending(budget_lines(years, draw), nomenclature(years))


def staff(years: Sequence[int], draw: Random) -> pd.DataFrame:
    rows: Rows = [
        {
            **line,
            "year": year,
            "stage": stage,
            "fte": float(amount),
            "source_id": stv.STAFF_SOURCES[year % len(stv.STAFF_SOURCES)],
        }
        for year in years
        for line in committed_rows("state_employment").to_dict("records")
        for stage, amount in voted_and_executed(draw, line["fte"], (EURO, EURO)).items()
    ]
    return stv.staff(pd.DataFrame(rows).astype({"year": "int16"}), nomenclature(years))


def flows(years: Sequence[int], draw: Random) -> pd.DataFrame:
    """Return years with one flow for each family of missions, and the balance that funds them."""
    into = {tc.TAX_TOTAL: bf.KIND_TAX, rb.NON_TAX_TOTAL: bf.KIND_NON_TAX}
    into |= {rb.FONDS_LABEL: bf.KIND_FONDS}
    labels = nomenclature(years[:1])
    families = labels.loc[labels["budget_part"] == "BG", "mission_family"].unique()
    out = dict.fromkeys(families, bf.KIND_FAMILY) | dict.fromkeys(tc.PSR_LINES, bf.KIND_LEVY)
    rows: Rows = []
    for year in years:
        spent = {label: billions(draw) for label in out}
        funded = {label: sum(spent.values()) / 5 for label in into}
        funded = {label: amount.quantize(CENT) for label, amount in funded.items()}
        funded[rb.BALANCE] = sum(spent.values()) - sum(funded.values())
        kinds = {**into, rb.BALANCE: bf.KIND_BUDGET_BALANCE}
        rows += [flow(year, label, bf.BUDGET_NODE, kinds[label], a) for label, a in funded.items()]
        rows += [flow(year, bf.BUDGET_NODE, label, out[label], a) for label, a in spent.items()]
    return pd.DataFrame(rows)


def flow(year: int, start: str, end: str, kind: str, amount: Decimal) -> dict[str, object]:
    return {
        "year": year,
        "from_label": start,
        "to_label": end,
        "flow_kind": kind,
        "amount_eur": amount,
    }


def state_balance(years: Sequence[int], draw: Random) -> pd.DataFrame:
    """Return the three totals of the balance sheet: the net position is their difference."""
    rows: Rows = []
    for year in years:
        assets, liabilities = around(draw, 1.2e12, EURO), around(draw, 3e12, EURO)
        amounts = {"assets": assets, "liabilities": liabilities}
        amounts["net_position"] = assets - liabilities
        rows += [
            {"year": year, "section": s, "line_label": ad.TOTALS[s], "amount_eur": a}
            for s, a in amounts.items()
        ]
    return pd.DataFrame(rows)


def general_government(years: Sequence[int], draw: Random) -> pd.DataFrame:
    sectors = ("S13", "S1311", "S1313", "S1314", "state", "odac")
    series = [(i, s, u) for i in ("net_lending", "gross_debt") for s in sectors for u in UNITS]
    rows: Rows = [
        {
            "year": year,
            "indicator": indicator,
            "sector": sector,
            "unit": unit,
            "value": round(draw.uniform(-6, 120), 1) if unit == "pct_gdp" else 1e6 * amount,
            "is_forecast": False,
        }
        for year in years
        for indicator, sector, unit in [*series, ("net_debt", "S13", "eur")]
        for amount in [draw.randint(1_000, 3_000_000)]
    ]
    return pd.DataFrame(rows)


UNITS = ("eur", "pct_gdp")


def totals_check(years: Sequence[int], draw: Random) -> pd.DataFrame:
    rows: Rows = [
        {
            "year": year,
            "legislative_text": text,
            "total_label": total,
            "total_eur": amount,
            "lines_sum_eur": amount,
            "gap_eur": amount - amount,
            "is_marked": False,
        }
        for year in years
        for text in (rb.VOTED_TEXT, "Dernière LFR/LFG", rb.EXECUTED_TEXT)
        for total in (tc.PSR_TOTAL, tc.SPENDING_TOTAL, tc.TAX_TOTAL)
        for amount in [billions(draw)]
    ]
    return pd.DataFrame(rows)


def revenue(years: Sequence[int], draw: Random) -> pd.DataFrame:
    rows: Rows = [
        {
            "year": year,
            "line_label": label,
            "voted_eur": voted,
            "executed_eur": voted + gap,
            "gap_eur": gap,
            "gap_pct": float(gap / voted * 100),
            "no_gap_reason": None,
        }
        for year in years
        for label in rb.REVENUE_LABELS
        for voted in [billions(draw)]
        for gap in [around(draw, float(voted) / 20)]
    ]
    return pd.DataFrame(rows)


def highlights(years: Sequence[int], draw: Random) -> pd.DataFrame:
    """Return the entries of ten gaps in each year: three programmes far from their vote (rule 1),
    three with no credits voted (rule 5), two lines of revenue, a disagreement and a total.

    The labels are the ones of the programmes and of the revenue; the figures differ, to the cent.
    """
    rows: Rows = []
    for year in years:
        programmes = nomenclature([year]).sample(6, random_state=year).to_dict("records")
        entries = [(1, programme) for programme in programmes[:3]]
        entries += [(5, programme) for programme in programmes[3:]]
        for rule, programme in entries:
            voted = Decimal(0) if rule == NO_CREDITS else billions(draw)
            executed = billions(draw) if rule == NO_CREDITS else around(draw, float(voted) * 1.5)
            row: dict[str, object] = {
                **{k: programme[k] for k in ("budget_part", "programme_code", "programme_label")},
                "first_year": year - 2 if rule == 1 else year,
                "voted_eur": voted,
                "executed_eur": executed,
                "gap_eur": executed - voted,
                "gap_pct": None if rule == NO_CREDITS else float((executed - voted) / voted * 100),
            }
            # As the real entries: the file of the spending, and for rule 1 the one of the vote.
            sources = [draw.choice(EXECUTION_FILES)]
            sources += [draw.choice(VOTED_FILES)] if rule == 1 else []
            rows.append(entry(year, rule, row, "; ".join(sorted(sources))))
        for label in draw.sample(rb.REVENUE_LABELS, 2):
            voted = billions(draw)
            gap = around(draw, float(voted) / 8)
            row = {
                "line_label": label,
                "voted_eur": voted,
                "executed_eur": voted + gap,
                "gap_eur": gap,
                "gap_pct": float(gap / voted * 100),
            }
            rows.append(entry(year, 2, row, "situations-mensuelles-budgetaires-series-longues"))
        # Rule 3 holds when one figure is above +0.5 point and one below -0.5.
        ranges = ((0.6, 5), (-5, -0.6), (-5, 5))
        figures = {
            name: round(draw.uniform(*span), 6) for name, span in zip(FIGURES, ranges, strict=True)
        }
        rows.append(entry(year, 3, figures, "ameco-gdp; ameco-net-lending; resf-plf-2022"))
        total, lines = billions(draw), billions(draw)
        row = {
            "line_label": tc.SPENDING_TOTAL,
            "legislative_text": rb.EXECUTED_TEXT,
            "total_eur": total,
            "lines_sum_eur": lines,
            "gap_eur": total - lines,
        }
        rows.append(entry(year, 4, row, "situations-mensuelles-budgetaires-series-longues"))
    return pd.DataFrame(rows).astype({"first_year": "int16"})


def entry(year: int, rule: int, figures: dict[str, object], source_ids: str) -> dict[str, object]:
    """Return a row of `highlights`: the figures of a rule in one year, and its sources."""
    return {
        "rule": rule,
        "rank": 1,
        "first_year": year,
        "last_year": year,
        **figures,
        "page": hl.PAGES[rule],
        "source_ids": source_ids,
    }


#: The marts with many rows in a year, or with a rule between rows: each function returns whole
#: years.
REAL_YEARS: dict[str, Callable[[Sequence[int], Random], pd.DataFrame]] = {
    sve.PROGRAMME_TABLE: spending_by_programme,
    sve.TABLE: spending_by_title,
    stv.TABLE: staff,
    bf.TABLE: flows,
    "state_balance_totals": state_balance,
    "general_government": general_government,
    "legislative_totals_check": totals_check,
    "revenue_vote_execution": revenue,
    hl.TABLE: highlights,
}


def moved_back(small: pd.DataFrame, copy: int, draw: Random) -> pd.DataFrame:
    """Return the fixture rows of a mart moved back in time, with other amounts.

    The newest copy (0) ends in `LAST_YEAR`, and each older one before the first year of the copy
    after it. A mart by month repeats the twelve months of one year.
    """
    years = [name for name in small if name == "year" or name.endswith("_year")]
    if "month" in small:
        small = small.iloc[[0] * 12].assign(month=pd.array(range(1, 13), dtype="int8"))
    last, first = int(small[years].max().max()), int(small[years].min().min())
    move = LAST_YEAR - last - copy * (last - first + 1)
    # One factor for a row: an amount keeps its relation to the other amounts of the row.
    factors = [Decimal(draw.randint(8_000_000, 12_000_000)) / 10_000_000 for _ in range(len(small))]
    moved = small.assign(**{name: small[name] + move for name in years})
    for name, column in small.items():
        if column.dtype == "float64":
            moved[name] = [round(v * float(f), 5) for v, f in zip(column, factors, strict=True)]
        elif column.map(lambda value: isinstance(value, Decimal)).any():
            moved[name] = [
                None if pd.isna(v) else (v * f).quantize(CENT)
                for v, f in zip(column, factors, strict=True)
            ]
    return moved


def at_limit(builder: Builder, small: pd.DataFrame) -> pd.DataFrame:
    """Return the rows of a mart at its limit: whole years back from the last, the first one cut."""
    limit = builder.max_rows
    if limit is None:
        raise ValueError(
            f"{builder.dataset}/{builder.table} is on a page and has no size limit: set `max_rows` "
            'in its builder (docs/develop.md, "Size limit of a mart")'
        )
    draw = Random(builder.table)
    if make := REAL_YEARS.get(builder.table):
        years = -(-limit // len(make([LAST_YEAR], draw)))
        rows = make(range(LAST_YEAR - years + 1, LAST_YEAR + 1), draw)
        if "source_id" in small and "source_id" not in rows:
            rows["source_id"] = small["source_id"].iloc[0]
        rows = rows.reindex(columns=small.columns).astype(object)
        rows = rows.where(rows.notna(), None).astype(small.dtypes)
        order = "year" if "year" in rows else "last_year"
        return rows.sort_values(order, kind="stable").tail(limit).reset_index(drop=True)
    a_copy = len(moved_back(small, 0, draw))
    copies = [moved_back(small, copy, draw) for copy in range(-(-limit // a_copy))]
    return pd.concat(copies[::-1], ignore_index=True).tail(limit).reset_index(drop=True)


def publish_at_limits(folder: Path) -> None:
    """Write each mart that a page of the site names at its size limit into `folder`.

    Raises:
        ValueError: If a mart has no limit, or got fewer rows than its limit.
        KeyError: If no builder makes a mart: its page would weigh nothing, with no failure.
        FileNotFoundError: If a mart has no fixture rows.
    """
    named = {(ref.dataset, ref.table) for page in SITE.pages for ref in page.marts}
    builders = {(builder.dataset, builder.table): builder for builder in load_builders()}
    with tempfile.TemporaryDirectory() as temporary:
        publish_site_marts(Path(temporary))
        for ref in sorted(named):
            builder = builders[ref]
            path = Path(temporary) / builder.dataset / f"{builder.table}.parquet"
            rows = at_limit(builder, pd.read_parquet(path))
            if len(rows) != builder.max_rows:
                raise ValueError(
                    f"{builder.table}: {len(rows)} rows made, its limit is {builder.max_rows}"
                )
            cited = {
                i
                for c in rows
                if c.endswith(("source_id", "source_ids"))
                for value in rows[c].dropna()
                for i in value.split("; ")
            }
            sources = sorted({*read_metadata(path).source_ids, *cited})
            write_marts(
                folder,
                [replace(builder, changes=dict.fromkeys(sources, "one row per year"))],
                {builder.table: rows},
                {builder.table: sources},
            )


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="python -m tests.marts_at_limits",
        description="Write each mart of the site at its size limit.",
    )
    parser.add_argument("folder", type=Path, help="folder for PUBLIC_MONEY_MARTS_DIR")
    publish_at_limits(parser.parse_args().folder)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    main()
