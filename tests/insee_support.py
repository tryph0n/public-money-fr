"""A synthetic Insee SDMX answer of one series, quarterly or monthly, for `macro_fr` tests."""

from pathlib import Path

IDBANK = "010777611"


def answer(
    periods: dict[str, str],
    *,
    idbank: str = IDBANK,
    unit_measure: str = "EUROS",
    unit_mult: str = "9",
    request_time: str = "2026-12-24T22:17:19",
) -> bytes:
    """Write an answer with one series, the periods newest first as Insee lists them."""
    obs = "".join(
        f'<Obs TIME_PERIOD="{period}" OBS_VALUE="{value}" OBS_STATUS="A" OBS_QUAL="DEF"/>'
        for period, value in sorted(periods.items(), reverse=True)
    )
    return (
        "<?xml version='1.0' encoding='UTF-8'?>"
        '<message:StructureSpecificData xmlns:message="urn:m"><message:Header>'
        f"<message:ID>X_1</message:ID><message:Prepared>{request_time}</message:Prepared>"
        "</message:Header><message:DataSet>"
        f'<Series IDBANK="{idbank}" UNIT_MEASURE="{unit_measure}" UNIT_MULT="{unit_mult}" '
        f'LAST_UPDATE="2026-12-18">{obs}</Series></message:DataSet>'
        "</message:StructureSpecificData>"
    ).encode()


def write_answer(path: Path, periods: dict[str, str], **options: str) -> Path:
    path.write_bytes(answer(periods, **options))
    return path
