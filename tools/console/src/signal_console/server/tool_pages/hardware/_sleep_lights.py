"""What the Sleep mode page reads from files: lighting setting, OpenRGB's exe, projector match.

A `tomllib` read and a stat, nothing else: never a connection to OpenRGB's server, never a display
call, nothing written (a profile check would start OpenRGB).
"""

import tomllib
from collections.abc import Mapping
from pathlib import Path
from typing import Any

# `tools/sleepmode/sleepmode.toml`'s `[lighting]` default (an empty path means the install below).
DEFAULT_ENABLED = True
# Words for a machine with no LOCALAPPDATA (never on a real Windows login).
OPENRGB_DEFAULT_TEXT = "%LOCALAPPDATA%\\Programs\\OpenRGB\\OpenRGB.exe"
# sleepmode's `config/settings.py` DEFAULT_PROJECTOR_MATCH; keep in step (tools stay standalone).
DEFAULT_PROJECTOR_MATCH = ""


def _read_toml(path: Path) -> dict[str, Any]:
    """The file's table, `{}` when it doesn't exist.

    Raises:
        OSError: It exists but can't be read.
        ValueError: It isn't valid TOML (`TOMLDecodeError` is one).
    """
    if not path.is_file():
        return {}
    return tomllib.loads(path.read_text(encoding="utf-8"))


def _lighting_setting(config_path: Path) -> tuple[bool, str, str | None]:
    """(enabled, openrgb_path as written, config_error) from sleepmode.toml's `[lighting]`."""
    try:
        lighting = _read_toml(config_path).get("lighting", {})
        enabled = lighting.get("enabled", DEFAULT_ENABLED)
        path = lighting.get("openrgb_path", "")
        if not isinstance(enabled, bool) or not isinstance(path, str):
            raise ValueError("lighting.enabled must be true or false and openrgb_path text")
    except (OSError, ValueError, AttributeError) as error:
        return DEFAULT_ENABLED, "", f"sleepmode.toml couldn't be read: {error}"
    return enabled, path.strip(), None


def read_lights(config_path: Path, environ: Mapping[str, str]) -> dict[str, Any]:
    """The view's `lights`: `{enabled, openrgb_path, openrgb_found, config_error}`.

    Args:
        config_path: `tools/sleepmode/sleepmode.toml` (may not exist: the defaults).
        environ: The environment (for LOCALAPPDATA).
    """
    enabled, written, config_error = _lighting_setting(config_path)
    exe: Path | None
    if written:
        exe, text = Path(written), written
    elif environ.get("LOCALAPPDATA"):
        exe = Path(environ["LOCALAPPDATA"], "Programs", "OpenRGB", "OpenRGB.exe")
        text = str(exe)
    else:
        exe, text = None, OPENRGB_DEFAULT_TEXT
    return {
        "enabled": enabled,
        "openrgb_path": text,
        "openrgb_found": exe is not None and exe.is_file(),
        "config_error": config_error,
    }


def read_projector_match(path: Path) -> tuple[str, str]:
    """(`display.name_match`, where it came from): `whiteboard.toml` or `default`."""
    try:
        match = _read_toml(path).get("display", {}).get("name_match")
    except (OSError, ValueError, AttributeError):
        match = None
    if isinstance(match, str) and match.strip():
        return match.strip(), "whiteboard.toml"
    return DEFAULT_PROJECTOR_MATCH, "default"
