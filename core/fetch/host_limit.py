"""What a host says when it limits the rate of requests or asks to wait.

RFC 6585, section 4, defines HTTP 429 (Too Many Requests). Its answer, and that of HTTP 503, can
say how long to wait in the header `Retry-After` (RFC 9110, section 10.2.3): the fetch waits when
that time is short enough. Else the status and that value go from the fetch to the list of the
unavailable sources, the report of the pin check and the issue of a failed refresh, so that the
person who runs the refresh again knows when.
"""

import re
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from http import HTTPStatus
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


def wait_seconds(header: str | None, now: datetime) -> float | None:
    """Return the time that a `Retry-After` asks to wait.

    Args:
        header: The value of the header: a number of seconds or an HTTP date; None if absent.
        now: The current time, with its time zone.

    Returns:
        The seconds from now, 0 for a date in the past; None if the header is absent or has
        neither form.
    """
    value = (header or "").strip()
    if value.isascii() and value.isdigit():
        # Not `int`, which refuses a text of more than 4,300 digits.
        return float(value)
    try:
        date = parsedate_to_datetime(value)
    except ValueError:
        return None
    if date.tzinfo is None:
        # The form of `asctime` names no time zone; an HTTP date is always in UTC.
        date = date.replace(tzinfo=UTC)
    return max(0.0, (date - now).total_seconds())


@dataclass(frozen=True)
class HostLimit:
    """The answer of a host that limits the rate of requests (429) or asks to wait (503)."""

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

    @property
    def answer(self) -> str:
        """The status and the value of `Retry-After`, or that there is none."""
        if self.retry_after is None:
            return f"HTTP {self.status}, no Retry-After header"
        return f"HTTP {self.status}, Retry-After: {self.retry_after}"

    def __str__(self) -> str:
        """Return the answer, what it means and what to do."""
        meaning = (
            "limits the rate of requests"
            if self.status == HTTPStatus.TOO_MANY_REQUESTS
            else "asks to wait"
        )
        return f"{self.answer}; the host {meaning}, so run again later"
