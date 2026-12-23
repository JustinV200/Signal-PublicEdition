"""Checks on values read from the owner's settings file; each refusal names the file."""

import re
from pathlib import Path
from typing import Any

# Characters the CLI reads as wildcards or escapes in a rule or sandbox path.
_PATTERN_CHARS = re.compile(r"[*?\[\]{}\\]")


def json_object(value: Any, name: str, path: Path) -> dict[str, Any]:
    """The value when it's a JSON object; ValueError otherwise."""
    if not isinstance(value, dict):
        raise ValueError(f"{name} in {path} isn't a JSON object")
    return value


def json_list(value: Any, name: str, path: Path) -> list[Any]:
    """The value when it's a list; ValueError otherwise."""
    if not isinstance(value, list):
        raise ValueError(f"{name} in {path} isn't a list")
    return value


def strings(value: Any, name: str, path: Path) -> list[str]:
    """The value when it's a list of strings; ValueError otherwise."""
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ValueError(f"{name} in {path} isn't a list of strings")
    return value


def rule_folder(folder: Path) -> str:
    """An absolute folder as the CLI writes it in a rule: C:\\x is //c/x, /home/x is //home/x.

    Raises:
        ValueError: As literal_folder.
    """
    base = literal_folder(folder)
    if folder.drive.endswith(":"):
        base = f"/{folder.drive[0].lower()}{base[2:]}"
    return f"/{base.rstrip('/')}"


def literal_folder(folder: Path) -> str:
    """The config folder for use in a pattern; ValueError when part of it would be a wildcard."""
    text = folder.as_posix()
    if _PATTERN_CHARS.search(text):
        raise ValueError(f"{text} has characters that would be read as wildcards in a rule")
    return text
