"""The entries a log entry can't be read without."""

from collections.abc import Mapping
from typing import Any


def links_of(body: Mapping[str, Any]) -> tuple[str, ...]:
    """Its parent, then what it names beside itself (a use of the recovery code)."""
    parent = body["parent"]
    return (() if parent is None else (parent,)) + tuple(body.get("beside", ()))
