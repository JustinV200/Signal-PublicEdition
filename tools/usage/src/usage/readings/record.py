"""`usage record`: the sessions daemon reports plan windows and cost here.

Input on stdin, at most MAX_STDIN_BYTES of JSON:
`{"source": "stream", "windows": {"five_hour": {"utilization": 0.42,
"resets_at": 1767628800}, ...}?, "cost_usd": 0.12?}`. `source` must be "stream": the
only external writer. Either part may be missing; a window that's missing is no reading,
never zero.
"""

import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from usage.agents import prune_subagents
from usage.error_log import log_error
from usage.paths import ERROR_LOG, STATE_FILE
from usage.readings.cost import add_cost
from usage.readings.rate_limits import SOURCE_STREAM, merge_stream_windows
from usage.store import HOOK_LOCK_WAIT_S, StateLockTimeoutError, update_state
from usage.times import local_now

MAX_STDIN_BYTES = 64 * 1024
EXIT_OK = 0
EXIT_FAILED = 1
EXIT_BAD_INPUT = 2


def parse_record(raw_input: bytes) -> dict[str, Any]:
    """The validated record from stdin bytes.

    Raises:
        ValueError: The input isn't a JSON object with source "stream"; the message
            names the bad field and never echoes the input.
    """
    try:
        record = json.loads(raw_input.decode("utf-8"))
    except ValueError as error:  # UnicodeDecodeError is one too
        raise ValueError("input isn't JSON") from error
    if not isinstance(record, dict):
        raise ValueError("input isn't a JSON object")
    if record.get("source") != SOURCE_STREAM:
        raise ValueError('"source" must be "stream"')
    if "windows" in record and not isinstance(record["windows"], dict):
        raise ValueError('"windows" must be an object')
    return record


def apply_record(state_file: Path, record: dict[str, Any], now: datetime) -> None:
    """Merge the record's windows and cost into the state file (one locked update).

    Raises:
        ValueError: The cost isn't a number in range (nothing is written).
        StateLockTimeoutError: Another writer held the lock too long.
        OSError: The state file couldn't be read or written.
    """

    def change(state: dict[str, Any], at: datetime) -> dict[str, Any]:
        state = merge_stream_windows(state, record.get("windows"), at)
        if record.get("cost_usd") is not None:
            state = add_cost(state, record["cost_usd"], at)
        return prune_subagents(state, at)

    update_state(state_file, change, now, HOOK_LOCK_WAIT_S)


def run_record(raw_input: bytes, state_file: Path, now: datetime) -> int:
    """Parse and apply one record; the exit code (0 written, 2 bad input, 1 failed)."""
    try:
        record = parse_record(raw_input)
        apply_record(state_file, record, now)
    except ValueError as error:
        print(f"usage record: {error}", file=sys.stderr)
        return EXIT_BAD_INPUT
    except (StateLockTimeoutError, OSError) as error:
        log_error(ERROR_LOG, "record", error)
        print("usage record: couldn't write the state file (see errors.log)", file=sys.stderr)
        return EXIT_FAILED
    return EXIT_OK


def main() -> int:
    """`usage record` entry: read stdin and write to the real state file."""
    return run_record(sys.stdin.buffer.read(MAX_STDIN_BYTES), STATE_FILE, local_now())
