"""The `models` block of /api/state: what the model strip shows.

- orchestrator.next: the `model` and `effortLevel` in settings.local.json,
  which every new Signal session starts with (null = the user settings decide).
  The whole block is null when the file can't be read as a JSON object.
- agents: the model ceiling, `{ceiling: alias | null, unreadable: bool}` (ceiling_writer).
- choices: the lists a pick's index points into (signal_console.models.picks).
- settings: model-settings.json as Settings > Models shows it (choices_reader).
"""

import json
import re
from pathlib import Path
from typing import Any, TypeGuard

from signal_jsonstate import read_bytes_retrying

from signal_console.models.ceiling_writer import ceiling_state
from signal_console.models.choices_reader import settings_block
from signal_console.models.files import ModelFiles
from signal_console.models.picks import TARGET_FIELDS, pick_options

# Shown for a settings value the strip can't vouch for (not a short model id or effort).
UNRECOGNISED = "unrecognised"
# A short model id, alias or effort word, e.g. "claude-opus-5-5" or "opus[1m]".
MODEL_ID_PATTERN = re.compile(r"[a-z0-9][a-z0-9.\-\[\]]{0,63}")


def is_model_id(value: object) -> TypeGuard[str]:
    """Whether `value` is a string shaped like a model id (the only kind shown)."""
    return isinstance(value, str) and MODEL_ID_PATTERN.fullmatch(value) is not None


def models_state(files: ModelFiles) -> dict[str, Any]:
    """The `models` block.

    Args:
        files: Where the settings and the ceiling live.
    """
    return {
        "orchestrator": {"next": _next_session(files.settings)},
        "agents": ceiling_state(files.ceiling),
        "settings": settings_block(files.choices),
        "choices": {
            target: {field: list(pick_options(target, field)) for field in fields}
            for target, fields in TARGET_FIELDS.items()
        },
    }


def _next_session(path: Path) -> dict[str, str | None] | None:
    try:
        settings = json.loads(read_bytes_retrying(path))
    except (OSError, ValueError, RecursionError):  # deep nesting overflows the parser
        return None
    if not isinstance(settings, dict):
        return None
    return {"model": _shown(settings.get("model")), "effort": _shown(settings.get("effortLevel"))}


def _shown(value: object) -> str | None:
    if value is None:
        return None
    # The same short-id check fits effort words, and keeps odd text off the page.
    return value if is_model_id(value) else UNRECOGNISED
