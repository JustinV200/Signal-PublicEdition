"""The approved-rules record: the last rules the owner allowed (or saved stricter).

One small JSON file per profile under .state/approved-rules/. The server only
lets a config file's rules through when they don't loosen this record. Callers
that write hold `state_lock(files.lock_path())`; this file doesn't lock.
"""

import json
import logging
from datetime import datetime
from enum import Enum

from signal_jsonstate import write_json_atomic

from browser_tool.rules.model import Rules, RulesError, rules_from_json, rules_to_json
from browser_tool.rules.profiles import RulesFiles

logger = logging.getLogger(__name__)

RECORD_VERSION = 1
HOW_DIALOG = "dialog"
HOW_STRICTER = "stricter"
HOW_FIRST_START = "first start"


class RecordState(Enum):
    """Why there are no usable rules: no record yet, or one that can't be trusted."""

    MISSING = "missing"
    UNREADABLE = "unreadable"


def _read_payload(profile: str, files: RulesFiles) -> dict | RecordState:
    """The record's JSON object, MISSING when absent, UNREADABLE when broken."""
    path = files.record_path(profile)
    if not path.is_file():
        return RecordState.MISSING
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError) as error:  # deep nesting reads as unreadable
        logger.warning(
            "approved-rules record for %s unreadable (%s)", profile, type(error).__name__
        )
        return RecordState.UNREADABLE
    return payload if isinstance(payload, dict) else RecordState.UNREADABLE


def read_record(profile: str, files: RulesFiles) -> Rules | RecordState:
    """The approved rules, strictly parsed; any defect reads as UNREADABLE."""
    payload = _read_payload(profile, files)
    if isinstance(payload, RecordState):
        return payload
    try:
        if payload.get("version") != RECORD_VERSION:
            raise RulesError({"version": "unknown"})
        return rules_from_json(payload.get("rules"))
    except RulesError as error:
        logger.warning(
            "approved-rules record for %s unreadable (%s)", profile, type(error).__name__
        )
        return RecordState.UNREADABLE


def read_record_time(profile: str, files: RulesFiles) -> str | None:
    """When the record was written (its `approved_at` text), or None."""
    payload = _read_payload(profile, files)
    stamp = None if isinstance(payload, RecordState) else payload.get("approved_at")
    return stamp if isinstance(stamp, str) else None


def write_record(profile: str, rules: Rules, how: str, now: datetime, files: RulesFiles) -> None:
    """Save `rules` as the approved rules (atomic).

    Args:
        profile: desktop, jobs or docker.
        rules: What the owner allowed.
        how: HOW_DIALOG, HOW_STRICTER or HOW_FIRST_START.
        now: The time to stamp (timezone-aware).
        files: Where the record lives.

    Raises:
        signal_jsonstate.StateFileError: The file couldn't be written.
    """
    payload = {
        "version": RECORD_VERSION,
        "rules": rules_to_json(rules),
        "approved_at": now.isoformat(),
        "how": how,
    }
    write_json_atomic(files.record_path(profile), payload)
