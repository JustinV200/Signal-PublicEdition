"""Write and report the model ceiling file, "Highest model agents may use".

The file is tools/console/.state/model-ceiling.json: {"version": 1, "highest": <TIERS key> | null}.
Only the owner's click on the local door writes it (signal_console.models.picks). Every tool that
starts Claude reads it through its copy of model_ceiling.py, so a lowered ceiling applies to the
next Claude each tool starts.
"""

import json
import logging
from pathlib import Path
from typing import Any

from signal_jsonstate import read_bytes_retrying, write_json_atomic

from signal_console.models.model_ceiling import TIERS, read_ceiling
from signal_console.models.settings_writer import SettingsWriteError

logger = logging.getLogger(__name__)

CEILING_VERSION = 1


def write_ceiling(path: Path, highest: str | None) -> None:
    """Set the ceiling to `highest` (a TIERS key), or None for no limit.

    Raises:
        SettingsWriteError: `highest` isn't haiku, sonnet, opus, fable or None.
        signal_jsonstate.StateFileError: The file couldn't be written.
    """
    if highest is not None and highest not in TIERS:
        raise SettingsWriteError(
            f"can't set the ceiling: {highest!r} isn't haiku, sonnet, opus or fable"
        )
    write_json_atomic(path, {"version": CEILING_VERSION, "highest": highest})
    logger.info("model ceiling set to %s", highest or "no limit")


def ceiling_state(path: Path) -> dict[str, Any]:
    """`{"ceiling": <alias or None>, "unreadable": bool}` for the /api/state `models.agents` block.

    `unreadable` is True when the file exists but isn't a clean `{"highest": null | alias}`:
    the readers then cap at sonnet (fail closed), and the page should say so.
    """
    return {"ceiling": read_ceiling(path), "unreadable": _is_unreadable(path)}


def _is_unreadable(path: Path) -> bool:
    try:
        data = json.loads(read_bytes_retrying(path))
    except FileNotFoundError:
        return False
    except (OSError, ValueError, RecursionError):
        return True
    # Strict: the reader forgives case and spaces, the file shouldn't need that.
    return not (isinstance(data, dict) and "highest" in data and data["highest"] in (None, *TIERS))
