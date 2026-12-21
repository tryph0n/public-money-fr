"""Skip marks for the tests that read the raw files of the cache `data/raw`."""

from pathlib import Path

import pytest

RAW = Path("data/raw")


def needs_raw(*names: str) -> pytest.MarkDecorator:
    """Skip a test or a case unless each given file or folder of `data/raw` exists.

    Args:
        names: The paths below `data/raw` that the test reads, for example a source id.

    Returns:
        A mark for a test, or for `pytest.param(..., marks=...)` of one case.
    """
    return pytest.mark.skipif(
        not all((RAW / name).exists() for name in names), reason="raw files not downloaded"
    )
