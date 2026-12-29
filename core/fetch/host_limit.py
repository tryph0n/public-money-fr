"""What a host says when it limits the rate of requests.

RFC 6585, section 4, defines HTTP 429 (Too Many Requests); its answer can say how long to wait in
the header `Retry-After` (RFC 9110, section 10.2.3). The status and that value go from the fetch
to the list of the unavailable sources, the report of the pin check and the issue of a failed
refresh, so that the person who runs the refresh again knows when.
"""

import re
from dataclasses import dataclass
from typing import Self

#: Longest text of a `Retry-After` that is shown; an HTTP date has 24 to 33 characters.
SHOWN_LENGTH = 80


def _shown(value: str) -> str:
    """Return the text of a `Retry-After`, safe for a log, a workflow and an issue.

    The value comes from an external host. The characters that a number, a date or a plain word
    needs stay as they were sent. Each other one becomes `?`, so that the value starts no line
    and no workflow command, writes no markup or link, and cannot end the text around it.
    """
    text = re.sub(r"[^A-Za-z0-9 ,:.+-]", "?", value)
    return text if len(text) <= SHOWN_LENGTH else text[:SHOWN_LENGTH] + "..."


@dataclass(frozen=True)
class HostLimit:
    """The answer of a host that limits the rate of requests."""

    status: int
    #: The value of `Retry-After` as it was sent, made safe to show; None if absent or empty.
    retry_after: str | None

    @classmethod
    def from_answer(cls, status: int, header: str | None) -> Self:
        """Keep the status and the header of an answer.

        Args:
            status: The HTTP status.
            header: The value of `Retry-After`, or None if the answer has no such header.

        Returns:
            The limit, with a value that is safe to show.
        """
        return cls(status, _shown(header) if header else None)

    def __str__(self) -> str:
        """Return the status, the value of `Retry-After`, what they mean and what to do."""
        header = (
            "no Retry-After header"
            if self.retry_after is None
            else f"Retry-After: {self.retry_after}"
        )
        return (
            f"HTTP {self.status}, {header}; the host limits the rate of requests, "
            "so run again later"
        )
