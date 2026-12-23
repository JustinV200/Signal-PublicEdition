"""Whether an arriving tool config may go live on the new PC. Configs are never rewritten."""

import json
import tomllib
from collections.abc import Iterator
from typing import Literal

from signal_fleet.place.translate import looks_foreign


def _strings(value) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for name, item in value.items():
            yield name
            yield from _strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)


def config_stays_behind(
    data: bytes,
    kind: Literal["toml", "json"],
    own: bytes | None,
    old_platform: str,
    new_platform: str,
) -> Literal["own", "path"] | None:
    """Why the config is kept aside instead of going live, or None when it goes live.

    Args:
        data: The old PC's file.
        own: This PC's file of the same name, or None.
    """
    if own == data:
        return None
    if own is not None:
        return "own"
    if old_platform == new_platform:
        return None
    try:
        text = data.decode("utf-8-sig")
        values = tomllib.loads(text) if kind == "toml" else json.loads(text)
    except ValueError:
        return "path"
    foreign = any(looks_foreign(value, old_platform) for value in _strings(values))
    return "path" if foreign else None
