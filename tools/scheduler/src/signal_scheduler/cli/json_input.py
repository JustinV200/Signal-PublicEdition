"""read_json: the JSON a command reads on stdin (an item for add/edit, a trigger for preview)."""

import json

from signal_scheduler.checks import Errors
from signal_scheduler.cli.env import CliEnv

# Far above any valid item (every text field is capped well below this).
MAX_INPUT_CHARS = 64_000
BYTE_ORDER_MARK = "﻿"


def read_json(env: CliEnv, field: str) -> tuple[object, Errors]:
    """Read and parse stdin.

    Args:
        field: The name to file a parse error under ("item", "trigger").

    Returns:
        (the parsed value, {}) or (None, {field: words}) if it isn't usable JSON.
    """
    text = env.stdin.read(MAX_INPUT_CHARS + 1)
    if len(text) > MAX_INPUT_CHARS:
        return None, {field: f"The input is over {MAX_INPUT_CHARS:,} characters."}
    try:
        # PowerShell's pipe adds a byte-order mark; it isn't part of the JSON.
        return json.loads(text.removeprefix(BYTE_ORDER_MARK)), {}
    except ValueError as error:
        return None, {field: f"This isn't valid JSON ({error})."}
