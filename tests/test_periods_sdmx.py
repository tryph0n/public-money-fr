import pytest

from core.sources.periods import FORMS, PeriodForm, PeriodFormError

INSEE = FORMS["insee_sdmx_periods"]
EUROSTAT = FORMS["eurostat_sdmx_csv_periods"]


def obs(period: str, value: str, extra: str = "") -> str:
    return f'<Obs TIME_PERIOD="{period}" OBS_VALUE="{value}" OBS_STATUS="A" OBS_QUAL="DEF"{extra}/>'


def bare(period: str, value: str) -> str:
    return f'<Obs TIME_PERIOD="{period}" OBS_VALUE="{value}"/>'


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


def rate(geo: str, period: str, value: str, flag: str = "", conf: str = "") -> tuple[str, ...]:
    return (geo, period, value, flag, conf)


def csv_answer(rows: list[tuple[str, ...]], *, update: str = "11/12/26 11:00:00") -> bytes:
    lines = ["DATAFLOW,LAST UPDATE,freq,geo,TIME_PERIOD,OBS_VALUE,OBS_FLAG,CONF_STATUS"]
    lines += [
        f"ESTAT:X(1.0),{update},M,{geo},{period},{value},{flag},{conf}"
        for geo, period, value, flag, conf in rows
    ]
    return ("\n".join(lines) + "\n").encode()


RATES = [rate("FR", "2026-09", "4.5"), rate("FR", "2026-10", "4.6"), rate("DE", "2026-10", "2.1")]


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
            csv_answer([*RATES, rate("FR", "2026-11", "9")]),
            "2026-10",
            "2026-09",
        ),
    ],
    ids=["insee monthly", "insee quarterly", "eurostat"],
)
def test_a_later_period_changes_neither_the_checksum_nor_the_values(
    form: PeriodForm, base: bytes, longer: bytes, through: str, earlier: str
) -> None:
    assert form.read(longer, through) == form.read(base, through)
    assert form.checksum(longer, through) == form.checksum(base, through)
    assert form.checksum(longer, through) != form.checksum(longer, earlier)


def test_a_later_period_that_alone_has_an_attribute_is_not_a_change() -> None:
    later = insee({"S1": [obs("2026-11", "99", ' OBS_CONF="C"'), bare("2026-10", "30")]})
    assert INSEE.checksum(later, "2026-10") == INSEE.checksum(
        insee({"S1": [bare("2026-10", "30")]}), "2026-10"
    )


@pytest.mark.parametrize(
    ("form", "base", "changed"),
    [
        (INSEE, insee(MONTHLY), insee({"S1": [obs("2026-10", "30"), obs("2026-09", "21")]})),
        (
            INSEE,
            insee(MONTHLY),
            insee({"S1": [obs("2026-10", "30").replace('"A"', '"P"'), *MONTHLY["S1"][1:]]}),
        ),
        (
            INSEE,
            insee(MONTHLY),
            insee({"S1": [obs("2026-10", "30", ' OBS_CONF="C"'), *MONTHLY["S1"][1:]]}),
        ),
        (INSEE, insee(MONTHLY), insee(MONTHLY, unit_mult="9")),
        (
            EUROSTAT,
            csv_answer(RATES),
            csv_answer([RATES[0], rate("FR", "2026-10", "4.7"), RATES[2]]),
        ),
        (
            EUROSTAT,
            csv_answer(RATES),
            csv_answer([RATES[0], rate("FR", "2026-10", "4.6", flag="p"), RATES[2]]),
        ),
        (
            EUROSTAT,
            csv_answer(RATES),
            csv_answer([RATES[0], rate("FR", "2026-10", "4.6", conf="F"), RATES[2]]),
        ),
        (
            EUROSTAT,
            csv_answer(RATES),
            csv_answer([rate("EL" if r[0] == "FR" else r[0], *r[1:]) for r in RATES]),
        ),
    ],
    ids=[
        "insee value",
        "insee status",
        "insee attribute that no list names",
        "insee series unit",
        "eurostat value",
        "eurostat flag",
        "eurostat confidentiality",
        "eurostat series column",
    ],
)
def test_a_changed_value_attribute_or_column_of_a_period_read_changes_the_checksum(
    form: PeriodForm, base: bytes, changed: bytes
) -> None:
    assert form.checksum(changed, "2026-10") != form.checksum(base, "2026-10")


@pytest.mark.parametrize(
    ("form", "field", "answer"),
    [
        (INSEE, "LAST_UPDATE", insee(MONTHLY, last_update="2026-12-18")),
        (
            INSEE,
            "OBS_REV",
            insee({"S1": [obs("2026-10", "30", ' OBS_REV="1"'), *MONTHLY["S1"][1:]]}),
        ),
        (EUROSTAT, "LAST UPDATE", csv_answer(RATES, update="18/12/26 09:00:00")),
    ],
    ids=["insee last update", "insee obs rev", "eurostat last update"],
)
def test_an_answer_differing_only_in_a_field_left_out_gives_the_same_checksum(
    form: PeriodForm, field: str, answer: bytes
) -> None:
    base = insee(MONTHLY) if form is INSEE else csv_answer(RATES)
    assert form.left_out[field]
    assert form.checksum(answer, "2026-10") == form.checksum(base, "2026-10")


def test_the_order_of_the_insee_observations_is_not_a_change() -> None:
    reordered = insee({"S1": MONTHLY["S1"][::-1]})
    assert INSEE.checksum(reordered, "2026-10") == INSEE.checksum(insee(MONTHLY), "2026-10")


def test_a_series_missing_a_period_has_none_there_and_is_not_an_empty_value() -> None:
    missing = insee(
        {"S1": [bare("2026-10", "30"), bare("2026-09", "20")], "S2": [bare("2026-10", "5")]}
    )
    empty = insee(
        {
            "S1": [bare("2026-10", "30"), bare("2026-09", "20")],
            "S2": [bare("2026-10", "5"), bare("2026-09", "")],
        }
    )
    assert {r.values for r in INSEE.read(missing, "2026-10").rows} == {
        ("20", "30"),
        (None, "5"),
    }
    assert INSEE.checksum(empty, "2026-10") != INSEE.checksum(missing, "2026-10")


def test_a_series_with_no_observation_up_to_through_is_left_out_until_through_reaches_it() -> None:
    plain = insee({"S1": MONTHLY["S1"]})
    with_later_series = insee({"S1": MONTHLY["S1"], "S2": [obs("2026-11", "5")]})
    assert INSEE.read(with_later_series, "2026-10") == INSEE.read(plain, "2026-10")
    assert INSEE.checksum(with_later_series, "2026-10") == INSEE.checksum(plain, "2026-10")
    assert INSEE.checksum(with_later_series, "2026-11") != INSEE.checksum(
        insee({"S1": [obs("2026-11", "1"), *MONTHLY["S1"]]}), "2026-11"
    )


def test_a_value_that_looks_like_another_attribute_does_not_make_two_sets_the_same() -> None:
    one = insee({"S1": ['<Obs TIME_PERIOD="2026-10" OBS_VALUE="1" A="x" B="y,C=z"/>']})
    other = insee({"S1": ['<Obs TIME_PERIOD="2026-10" OBS_VALUE="1" A="x,B=y" C="z"/>']})
    assert INSEE.checksum(one, "2026-10") != INSEE.checksum(other, "2026-10")


@pytest.mark.parametrize(
    ("form", "text"),
    [(INSEE, "2026-10"), (INSEE, "2026-Q3"), (EUROSTAT, "2026-11")],
    ids=["insee month", "insee quarter", "eurostat month"],
)
def test_each_form_accepts_its_own_periods(form: PeriodForm, text: str) -> None:
    form.check_period(text)


@pytest.mark.parametrize(
    ("form", "text"),
    [(INSEE, "2026-Q5"), (INSEE, "2026"), (EUROSTAT, "2026-Q3")],
    ids=["insee quarter 5", "insee year", "eurostat quarter"],
)
def test_each_form_refuses_a_text_that_is_not_its_period(form: PeriodForm, text: str) -> None:
    with pytest.raises(PeriodFormError, match="not a"):
        form.check_period(text)


DUPLICATE_SERIES = (
    b"<a><Series IDBANK='1'><Obs TIME_PERIOD='2026-10'/></Series>"
    b"<Series IDBANK='1'><Obs TIME_PERIOD='2026-09'/></Series></a>"
)


@pytest.mark.parametrize(
    ("form", "data", "through", "reason"),
    [
        (INSEE, b"not xml at all", "2026-10", "not readable XML"),
        (INSEE, b'<?xml version="1.0" encoding="x-nope"?><a/>', "2026-10", "not readable XML"),
        (INSEE, b'<?xml version="1.0" encoding="utf-32"?><a/>', "2026-10", "not readable XML"),
        (INSEE, b"<a><b/></a>", "2026-10", "no Series"),
        (INSEE, insee({"S1": ['<Obs OBS_VALUE="1"/>']}), "2026-10", "no TIME_PERIOD"),
        (INSEE, insee({"S1": [obs("2026", "1")]}), "2026-10", "not a month"),
        (INSEE, insee(MONTHLY), "2026-Q3", "frequency"),
        (INSEE, insee({"S1": [obs("2026-10", "1"), obs("2026-10", "2")]}), "2026-10", "two obs"),
        (INSEE, DUPLICATE_SERIES, "2026-10", "two series have the same attributes"),
        (INSEE, insee(MONTHLY), "2026-11", "no observation is of the period 2026-11"),
        (INSEE, insee(MONTHLY), "2026", "not a month"),
        (EUROSTAT, b"\xff\xfe", "2026-10", "UTF-8"),
        (EUROSTAT, b"", "2026-10", "no header"),
        (EUROSTAT, b"x" * 200000 + b",TIME_PERIOD,OBS_VALUE\n", "2026-10", "not CSV"),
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
        "insee unknown encoding",
        "insee multi-byte encoding",
        "insee no series",
        "insee obs without period",
        "insee period not a period",
        "insee quarter through on monthly answer",
        "insee two obs of a period",
        "insee two series with the same attributes",
        "insee through absent",
        "insee through not a period",
        "eurostat not utf-8",
        "eurostat empty",
        "eurostat header over the csv limit",
        "eurostat no TIME_PERIOD",
        "eurostat no OBS_VALUE",
        "eurostat short row",
        "eurostat period not a month",
        "eurostat duplicate period",
        "eurostat through absent",
        "eurostat row over the csv limit",
    ],
)
def test_an_answer_a_form_cannot_read_raises_its_error_with_the_reason(
    form: PeriodForm, data: bytes, through: str, reason: str
) -> None:
    with pytest.raises(PeriodFormError, match=reason):
        form.checksum(data, through)
