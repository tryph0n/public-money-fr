"""The series checksum: a SHA-256 of the lines of a file that the project reads.

A source of kind `archive` lists the series that it selects in `access.series`, in a file that
holds the series of every country. A change of other rows changes the SHA-256 of the file but
not the data that the project reads, so the checks can compare this checksum instead (when they
do: docs/develop.md, section "Changed pins and the series checksum").

The rule is in `series_checksum`, and nowhere else: the lines that it takes and the bytes that
it hashes. The fetch writes the value to the lockfile; the pin check and the freshness check
compare values and do not know the format of the file.
"""

from collections.abc import Sequence

from core.fetch.lockfile import sha256_of

SEPARATOR = b";"


def series_lines(data: bytes, series: Sequence[str]) -> tuple[list[bytes], list[str]]:
    r"""Return the header and the lines of the listed series of a file, as the checksum takes them.

    A builder that reads such a file reads these lines and no others, so that the data it
    publishes are the data that the checksum covers.

    Args:
        data: The bytes of the file.
        series: The codes of the selected series.

    Returns:
        The first line (the header), then each line whose first field (the bytes before the
        first `;`) is one of `series`, in the order of the file, each without its line end
        (`\r\n` or `\n`); and the codes that no line has.
    """
    wanted = {code.encode("utf-8") for code in series}
    found: set[bytes] = set()
    selected: list[bytes] = []
    for number, raw_line in enumerate(data.split(b"\n")):
        line = raw_line.removesuffix(b"\r")
        code = line.split(SEPARATOR, 1)[0]
        if number == 0:
            selected.append(line)
        elif code in wanted:
            found.add(code)
            selected.append(line)
    missing = [code for code in series if code.encode("utf-8") not in found]
    return selected, missing


def series_checksum(data: bytes, series: Sequence[str]) -> tuple[str | None, list[str]]:
    r"""Return the SHA-256 of the header and the lines of the listed series of a file.

    The lines are those of `series_lines`, each followed by `\n`, so that the line ends of the
    host do not count. The file is never decoded, because its encoding is the business of the
    reader, not of the checksum. The header is part of the value because a value is read by the
    position of its column, and the header gives the year of each column.

    Args:
        data: The bytes of the file.
        series: The codes of the selected series.

    Returns:
        The checksum and the codes that no line has. The checksum is None when a code is
        missing; the fetch then writes no series checksum for the file.
    """
    selected, missing = series_lines(data, series)
    if missing:
        return None, missing
    return sha256_of(b"".join(line + b"\n" for line in selected)), []
