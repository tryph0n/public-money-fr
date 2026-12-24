import pytest

from core.sources.periods import FORMS, PeriodFormError

INSEE = FORMS["insee_sdmx_periods"]
EUROSTAT = FORMS["eurostat_sdmx_csv_periods"]


def obs(period: str, value: str, extra: str = "") -> str:
    return f'<Obs TIME_PERIOD="{period}" OBS_VALUE="{value}" OBS_STATUS="A" OBS_QUAL="DEF"{extra}/>'


def insee(
    series: dict[str, list[str]], *, last_update: str = "2026-11-30", unit_mult: str = "6"
) -> bytes:
    body = "".join(
        f'<Series IDBANK="{idbank}" UNIT_MULT="{unit_mult}" LAST_UPDATE="{last_update}">'
        f"{''.join(observations)}</Series>"
        for idbank, observations in series.items()
    )
    return (
        "<?xml version='1.0' encoding='UTF-8'?>"
        '<message:StructureSpecificData xmlns:message="urn:m"><message:DataSet>'
        f"{body}</message:DataSet></message:StructureSpecificData>"
    ).encode()


MONTHLY = {"S1": [obs("2026-10", "30"), obs("2026-09", "20"), obs("2026-08", "10")]}
QUARTERLY = {"S1": [obs("2026-Q3", "3.5"), obs("2026-Q2", "3.4"), obs("2026-Q1", "3.3")]}


def csv_answer(rows: list[tuple[str, str, str]], *, update: str = "11/12/26 11:00:00") -> bytes:
    lines = ["DATAFLOW,LAST UPDATE,freq,geo,TIME_PERIOD,OBS_VALUE,OBS_FLAG,CONF_STATUS"]
    lines += [f"ESTAT:X(1.0),{update},M,{geo},{period},{v},," for geo, period, v in rows]
    return ("\n".join(lines) + "\n").encode()


RATES = [("FR", "2026-09", "4.5"), ("FR", "2026-10", "4.6"), ("DE", "2026-10", "2.1")]


@pytest.mark.parametrize(
    ("form", "base", "longer", "through", "earlier"),
    [
        (
            INSEE,
            insee(MONTHLY),
            insee({"S1": [obs("2026-11", "99"), *MONTHLY["S1"]]}),
            "2026-10",
            "2026-09",
        ),
        (
            INSEE,
            insee(QUARTERLY),
            insee({"S1": [obs("2026-Q4", "99"), *QUARTERLY["S1"]]}),
            "2026-Q3",
            "2026-Q2",
        ),
        (
            EUROSTAT,
            csv_answer(RATES),
            csv_answer([*RATES, ("FR", "2026-11", "9")]),
            "2026-10",
            "2026-09",
        ),
    ],
    ids=["insee monthly", "insee quarterly", "eurostat"],
)
def test_a_later_period_changes_neither_the_checksum_nor_the_values(
    form, base: bytes, longer: bytes, through: str, earlier: str
) -> None:
    assert form.read(longer, through) == form.read(base, through)
    assert form.checksum(longer, through) == form.checksum(base, through)
    assert form.checksum(longer, through) != form.checksum(longer, earlier)


def test_an_insee_value_changed_up_to_through_changes_the_checksum() -> None:
    changed = insee({"S1": [obs("2026-10", "30"), obs("2026-09", "21"), obs("2026-08", "10")]})
    assert INSEE.checksum(changed, "2026-10") != INSEE.checksum(insee(MONTHLY), "2026-10")


def test_an_insee_status_or_unit_changed_counts_as_a_change() -> None:
    reference = INSEE.checksum(insee(MONTHLY), "2026-10")
    status = insee({"S1": [obs("2026-10", "30").replace('"A"', '"P"'), *MONTHLY["S1"][1:]]})
    assert INSEE.checksum(status, "2026-10") != reference
    assert INSEE.checksum(insee(MONTHLY, unit_mult="9"), "2026-10") != reference


def test_an_insee_answer_differing_in_last_update_or_obs_rev_gives_the_same_checksum() -> None:
    revised = insee({"S1": [obs("2026-10", "30", ' OBS_REV="1"'), *MONTHLY["S1"][1:]]})
    reference = INSEE.checksum(insee(MONTHLY), "2026-10")
    assert INSEE.checksum(insee(MONTHLY, last_update="2026-12-18"), "2026-10") == reference
    assert INSEE.checksum(revised, "2026-10") == reference


def test_a_eurostat_answer_differing_in_last_update_gives_the_same_checksum() -> None:
    assert EUROSTAT.checksum(csv_answer(RATES, update="18/12/26 09:00:00"), "2026-10") == (
        EUROSTAT.checksum(csv_answer(RATES), "2026-10")
    )


def test_a_eurostat_value_changed_up_to_through_changes_the_checksum() -> None:
    changed = csv_answer([("FR", "2026-09", "4.5"), ("FR", "2026-10", "4.7"), RATES[2]])
    assert EUROSTAT.checksum(changed, "2026-10") != EUROSTAT.checksum(csv_answer(RATES), "2026-10")


def test_the_order_of_the_observations_or_rows_is_not_a_change() -> None:
    reordered = insee({"S1": MONTHLY["S1"][::-1]})
    assert INSEE.checksum(reordered, "2026-10") == INSEE.checksum(insee(MONTHLY), "2026-10")
    assert EUROSTAT.checksum(csv_answer(RATES[::-1]), "2026-10") == (
        EUROSTAT.checksum(csv_answer(RATES), "2026-10")
    )


def test_a_series_missing_a_period_has_none_there_and_is_not_an_empty_value() -> None:
    answer = insee({"S1": MONTHLY["S1"], "S2": [obs("2026-10", "5")]})
    read = INSEE.read(answer, "2026-10")
    assert read.periods == ("2026-08", "2026-09", "2026-10")
    assert {r.values for r in read.rows} == {("10", "20", "30"), (None, None, "5")}
    empty = insee({"S1": MONTHLY["S1"], "S2": [obs("2026-10", "5"), obs("2026-09", "")]})
    assert INSEE.checksum(empty, "2026-10") != INSEE.checksum(answer, "2026-10")


def test_each_form_lists_what_it_leaves_out_with_a_reason() -> None:
    assert set(INSEE.left_out) == {"LAST_UPDATE", "OBS_REV"}
    assert set(EUROSTAT.left_out) == {"LAST UPDATE"}
    assert all(reason for form in (INSEE, EUROSTAT) for reason in form.left_out.values())


@pytest.mark.parametrize(
    ("form", "text", "valid"),
    [
        (INSEE, "2026-10", True),
        (INSEE, "2026-Q3", True),
        (INSEE, "2026-Q5", False),
        (INSEE, "2026", False),
        (EUROSTAT, "2026-11", True),
        (EUROSTAT, "2026-Q3", False),
    ],
    ids=[
        "insee month",
        "insee quarter",
        "insee quarter 5",
        "insee year",
        "eurostat month",
        "eurostat quarter",
    ],
)
def test_each_form_accepts_its_own_periods_only(form, text: str, valid: bool) -> None:
    if valid:
        form.check_period(text)
    else:
        with pytest.raises(PeriodFormError, match="not a"):
            form.check_period(text)


@pytest.mark.parametrize(
    ("form", "data", "through", "reason"),
    [
        (INSEE, b"not xml at all", "2026-10", "not XML"),
        (INSEE, b"<a><b/></a>", "2026-10", "no Series"),
        (INSEE, insee({"S1": ['<Obs OBS_VALUE="1"/>']}), "2026-10", "no TIME_PERIOD"),
        (INSEE, insee({"S1": [obs("2026", "1")]}), "2026-10", "not a month"),
        (INSEE, insee(MONTHLY), "2026-Q3", "frequency"),
        (INSEE, insee({"S1": [obs("2026-10", "1"), obs("2026-10", "2")]}), "2026-10", "two obs"),
        (INSEE, insee(MONTHLY), "2026-11", "no observation is of the period 2026-11"),
        (INSEE, insee(MONTHLY), "2026", "not a month"),
        (EUROSTAT, b"\xff\xfe", "2026-10", "UTF-8"),
        (EUROSTAT, b"", "2026-10", "no header"),
        (EUROSTAT, b"a,OBS_VALUE\n1,2\n", "2026-10", "no column TIME_PERIOD"),
        (EUROSTAT, b"a,TIME_PERIOD\n1,2026-10\n", "2026-10", "no column OBS_VALUE"),
        (EUROSTAT, b"TIME_PERIOD,OBS_VALUE\n2026-10\n", "2026-10", "has 1 cells"),
        (EUROSTAT, b"TIME_PERIOD,OBS_VALUE\n2026,1\n", "2026-10", "not a month"),
        (EUROSTAT, b"TIME_PERIOD,OBS_VALUE\n2026-10,1\n2026-10,2\n", "2026-10", "two rows"),
        (EUROSTAT, csv_answer(RATES), "2026-11", "no observation is of the period 2026-11"),
        (EUROSTAT, b"TIME_PERIOD,OBS_VALUE\n2026-10," + b"x" * 200000, "2026-10", "not CSV"),
    ],
    ids=[
        "insee not xml",
        "insee no series",
        "insee obs without period",
        "insee period not a period",
        "insee quarter through on monthly answer",
        "insee two obs of a period",
        "insee through absent",
        "insee through not a period",
        "eurostat not utf-8",
        "eurostat empty",
        "eurostat no TIME_PERIOD",
        "eurostat no OBS_VALUE",
        "eurostat short row",
        "eurostat period not a month",
        "eurostat duplicate period",
        "eurostat through absent",
        "eurostat field over the csv limit",
    ],
)
def test_an_answer_a_form_cannot_read_raises_its_error_with_the_reason(
    form, data: bytes, through: str, reason: str
) -> None:
    with pytest.raises(PeriodFormError, match=reason):
        form.checksum(data, through)
