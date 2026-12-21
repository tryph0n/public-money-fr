"""Read a YAML file that is written by hand and check its fields.

One reader serves the source manifest and the notes on the cells of the coverage summaries, so
both refuse the same mistakes with the same words. Each error names the file and the field. The
module imports nothing from the project; a caller turns the error into its own.
"""

from pathlib import Path
from typing import Any

import yaml


class YamlFileError(ValueError):
    """A YAML file breaks a rule; the message names the file and the field."""


class _UniqueKeyLoader(yaml.SafeLoader):
    """YAML loader that refuses a key written twice in the same mapping."""

    def construct_mapping(self, node: yaml.MappingNode, deep: bool = False) -> dict[Any, Any]:
        seen: set[Any] = set()
        for key_node, _ in node.value:
            key = self.construct_object(key_node, deep=True)
            if key in seen:
                raise yaml.YAMLError(f"line {key_node.start_mark.line + 1}: duplicate key {key!r}")
            seen.add(key)
        return super().construct_mapping(node, deep)


def read_mapping(path: Path) -> dict[Any, Any]:
    """Read a YAML file whose content is a mapping.

    Args:
        path: The YAML file.

    Returns:
        The mapping.

    Raises:
        YamlFileError: If the file is not valid YAML, writes a key twice in one mapping, or
            holds something else than a mapping.
    """
    try:
        data = yaml.load(path.read_text(encoding="utf-8"), Loader=_UniqueKeyLoader)
    except yaml.YAMLError as error:
        raise YamlFileError(f"{path.name}: not valid YAML: {error}") from error
    return check_mapping(data, "file", path)


def check_mapping(value: Any, where: str, path: Path) -> dict[Any, Any]:
    """Return a field that must be a mapping.

    Args:
        value: The value read.
        where: Name of the field, for the message.
        path: The file, for the message.

    Returns:
        The value.

    Raises:
        YamlFileError: If the value is not a mapping.
    """
    if not isinstance(value, dict):
        raise YamlFileError(f"{path.name}: {where}: must be a mapping")
    return value


def check_keys(
    data: dict[Any, Any],
    required: tuple[str, ...],
    optional: tuple[str, ...],
    where: str,
    path: Path,
) -> None:
    """Refuse a mapping with a missing or an unknown field.

    Args:
        data: The mapping.
        required: The fields it must have.
        optional: The fields it may have.
        where: Name of the mapping, for the message; empty for the whole file.
        path: The file, for the message.

    Raises:
        YamlFileError: If a required field is missing, or a field is neither required nor
            optional.
    """
    prefix = f"{where}." if where else ""
    for key in required:
        if key not in data:
            raise YamlFileError(f"{path.name}: {prefix}{key}: missing")
    for key in data:
        if key not in required and key not in optional:
            raise YamlFileError(f"{path.name}: {prefix}{key}: unknown field")


def check_text(value: Any, where: str, path: Path) -> str:
    """Return a field that must be a text with at least one visible character.

    Args:
        value: The value read.
        where: Name of the field, for the message.
        path: The file, for the message.

    Returns:
        The value.

    Raises:
        YamlFileError: If the value is not a text, or is empty or blank.
    """
    if not isinstance(value, str) or not value.strip():
        raise YamlFileError(f"{path.name}: {where}: must be a non-empty text")
    return value


def check_text_list(value: Any, where: str, path: Path) -> tuple[str, ...]:
    """Return a field that must be a list of one or more texts.

    Args:
        value: The value read.
        where: Name of the field, for the message.
        path: The file, for the message.

    Returns:
        The texts.

    Raises:
        YamlFileError: If the value is not a list, is empty, or holds something else than a
            non-empty text.
    """
    if not isinstance(value, list) or not value:
        raise YamlFileError(f"{path.name}: {where}: must be a non-empty list of texts")
    return tuple(check_text(item, f"{where}[{i}]", path) for i, item in enumerate(value))


def check_years(value: Any, where: str, path: Path) -> tuple[int, int]:
    """Return a field that must be a range of years, written `{first: 2010, last: 2012}`.

    Args:
        value: The value read.
        where: Name of the field, for the message.
        path: The file, for the message.

    Returns:
        The first and the last year.

    Raises:
        YamlFileError: If the value has other fields, a year is not a whole number, or the last
            year is before the first.
    """
    data = check_mapping(value, where, path)
    check_keys(data, ("first", "last"), (), where, path)
    for key in ("first", "last"):
        if not isinstance(data[key], int) or isinstance(data[key], bool):
            raise YamlFileError(f"{path.name}: {where}.{key}: must be a whole year")
    if data["first"] > data["last"]:
        raise YamlFileError(f"{path.name}: {where}.last: must not be before {where}.first")
    return data["first"], data["last"]
