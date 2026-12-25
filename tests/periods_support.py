"""A manifest entry with its own `last_update.through`, so that a test does not move with a pin."""

import dataclasses
from collections.abc import Mapping

from core.sources.manifest import Source, load_manifest


def with_throughs(source_id: str, through: Mapping[str, str]) -> dict[str, Source]:
    """Return the manifest entry of a source with `through` set for several files.

    Args:
        source_id: The source id.
        through: The last period read, in the form of the file, by file key.

    Returns:
        The entry, by source id, as a builder takes it.
    """
    source = load_manifest()[source_id]
    assert source.last_update is not None
    last_update = dataclasses.replace(source.last_update, through=dict(through))
    return {source_id: dataclasses.replace(source, last_update=last_update)}


def with_through(source_id: str, file_key: str, through: str) -> dict[str, Source]:
    """Return the manifest entry of a source with `through` set for one file.

    Args:
        source_id: The source id.
        file_key: The file key in `last_update.through`.
        through: The last period read, in the form of the file.

    Returns:
        The entry, by source id, as a builder takes it.
    """
    return with_throughs(source_id, {file_key: through})
