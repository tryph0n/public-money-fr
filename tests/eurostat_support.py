"""A synthetic Eurostat SDMX-CSV answer of the long-term rate, for the tests of `macro_fr`."""

from pathlib import Path

HEADER = "DATAFLOW,LAST UPDATE,freq,int_rt,geo,TIME_PERIOD,OBS_VALUE,OBS_FLAG,CONF_STATUS"


def answer(
    months: dict[str, str], *, geo: str = "FR", last_update: str = "11/12/26 11:00:00"
) -> bytes:
    """Write an answer with one series, the months oldest first as Eurostat lists them."""
    lines = [
        f"ESTAT:IRT_LT_MCBY_M(1.0),{last_update},M,MCBY,{geo},{period},{value},,"
        for period, value in sorted(months.items())
    ]
    return ("\n".join([HEADER, *lines]) + "\n").encode()


def write_answer(path: Path, months: dict[str, str], **options: str) -> Path:
    path.write_bytes(answer(months, **options))
    return path
