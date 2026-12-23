"""The Browser page's view of `tools/browser/browser.toml`: only the keys the page shows.

Read with `tomllib`. Each key takes the file's value when it has the type the tool expects
and its default otherwise, so a wrong type never reaches the page. `DEFAULTS` mirrors
`browser.example.toml` (a test guards the drift).
"""

import copy
import tomllib
from pathlib import Path
from typing import Any

DEFAULTS: dict[str, dict[str, Any]] = {
    "downloads": {"enabled": True, "folder": ".downloads"},
    "browser": {"cookie_file": ".state/cookies.bin"},
    "duo": {"voice_heads_up": True, "site_names": {}, "code_relay_sites": []},
}


def _fit(default: Any, value: Any) -> Any:
    """`value` when it has `default`'s type (list items, dict pairs: str only), else `default`."""
    if isinstance(default, bool):
        return value if isinstance(value, bool) else default
    if isinstance(default, str):
        return value if isinstance(value, str) else default
    if isinstance(default, list):
        if not isinstance(value, list):
            return list(default)
        return [item for item in value if isinstance(item, str)]
    if not isinstance(value, dict):
        return dict(default)
    return {k: v for k, v in value.items() if isinstance(k, str) and isinstance(v, str)}


def read_config(path: Path) -> tuple[dict[str, dict[str, Any]] | None, bool]:
    """The shown keys of the config file.

    Args:
        path: `browser.toml`.

    Returns:
        (the merged keys, whether the file is there). A missing file gives the defaults and
        False; one that isn't valid TOML (or can't be read) gives None and True.
    """
    try:
        raw = tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return copy.deepcopy(DEFAULTS), False
    except (OSError, ValueError):
        return None, True
    merged: dict[str, dict[str, Any]] = {}
    for section, keys in DEFAULTS.items():
        found = raw.get(section)
        found = found if isinstance(found, dict) else {}
        merged[section] = {key: _fit(default, found.get(key)) for key, default in keys.items()}
    return merged, True
