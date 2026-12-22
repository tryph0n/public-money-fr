"""Read a JSON file that a command of the project wrote, and check its top key and its lists.

One reader serves the report of the pin check and the list of the unavailable sources, so both
refuse a broken file with the same words. Each error names the file. The module imports nothing
from the project; a caller turns the error into its own.
"""

import json
from pathlib import Path
from typing import Any, TypeGuard


class JsonFileError(ValueError):
    """A JSON file cannot be used; the message names the file."""


def read_object(path: Path, key: str) -> dict[str, Any]:
    """Read a JSON file whose content is an object that holds a key.

    Args:
        path: The file.
        key: The key that the object must hold.

    Returns:
        The whole object, so that a caller can read its other keys.

    Raises:
        JsonFileError: If the file is missing or unreadable, is not JSON, or is not an object
            that holds the key.
    """
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError) as error:
        raise JsonFileError(f"{path}: cannot be read: {error}") from error
    except json.JSONDecodeError as error:
        raise JsonFileError(f"{path}: is not JSON: {error}") from error
    if not isinstance(data, dict) or key not in data:
        raise JsonFileError(f"{path}: has no key '{key}'")
    return data


def is_str_list(value: object) -> TypeGuard[list[str]]:
    """Tell whether a value read from JSON is a list of texts.

    Args:
        value: The value.

    Returns:
        True for a list whose items are all texts, the empty list included.
    """
    return isinstance(value, list) and all(isinstance(item, str) for item in value)
