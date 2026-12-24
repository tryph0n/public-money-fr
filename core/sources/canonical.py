"""Canonical forms of a downloaded file, by name.

Some hosts write the time of the request in their answer, so two fetches of the same data give
two checksums and each fetch would look like a change of the data. A canonical form removes
what depends on the request and keeps the data, so the SHA-256 of the stored file changes only
when the data change. A manifest entry of kind `url_file` names its form in `access.canonical`.
A second host with a time in its answer adds one function here and one name in `FORMS`; no
caller changes. The module imports nothing of the project, so the manifest can check the names
without loading the fetch layer, which adds the host and the URL to an error.

The records export of a portal has its own fixed form, applied by its kind and not by a name
(`canonical_records` in `core.fetch.adapters`).
"""

import re
import xml.etree.ElementTree as ET
from collections.abc import Callable

_INSEE_HEADER = re.compile(rb"<message:(ID|Prepared)>[^<]*</message:\1>")


class CanonicalFormError(ValueError):
    """A canonical form cannot read the answer; the message gives the reason."""


def insee_sdmx(data: bytes) -> bytes:
    """Remove the elements of the header of an Insee SDMX-ML answer that hold the request time.

    ``message:ID`` ends with the time of the request in milliseconds and ``message:Prepared`` gives
    it to the second; the rest of the answer is kept byte for byte.

    Args:
        data: The SDMX-ML answer.

    Returns:
        The answer without the ``message:ID`` and ``message:Prepared`` elements of its header.

    Raises:
        CanonicalFormError: If the answer is not readable XML (this includes an XML declaration
            that names an unknown or a multi-byte encoding), or has no ``message:ID`` element
            (the header is not the one that this form knows, and the form would remove nothing).
    """
    try:
        ET.fromstring(data)
    except (ET.ParseError, LookupError, ValueError) as error:
        raise CanonicalFormError(f"the answer is not readable XML: {error}") from error
    canonical, removed = _INSEE_HEADER.subn(b"", data)
    if not removed:
        raise CanonicalFormError("no message:ID element in the header")
    return canonical


#: Each canonical form by the name that a manifest entry gives it.
FORMS: dict[str, Callable[[bytes], bytes]] = {"insee_sdmx": insee_sdmx}
