"""Paths past Windows' 260 characters."""

import os
from pathlib import Path

_LIMIT = 240  # leaves room for the suffixes fleet adds


def native(path: Path | str) -> str:
    """`path` as the file system takes it, however long it is."""
    text = str(path)
    if os.name != "nt" or len(text) <= _LIMIT or text.startswith("\\\\?\\"):
        return text
    text = os.path.abspath(text)
    if text.startswith("\\\\"):
        return "\\\\?\\UNC\\" + text[2:]
    return "\\\\?\\" + text
