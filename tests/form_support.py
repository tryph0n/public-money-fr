"""What the tests of the charts read in a spec."""

from collections.abc import Iterator
from typing import Any


def units(spec: dict[str, Any]) -> Iterator[dict[str, Any]]:
    """Return the marks of a spec, those of its layers and of the layers in them."""
    if "mark" in spec:
        yield spec
    for layer in spec.get("layer", []):
        yield from units(layer)
