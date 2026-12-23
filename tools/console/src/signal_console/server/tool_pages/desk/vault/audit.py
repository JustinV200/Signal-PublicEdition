"""Reads the vault's `audit.jsonl` for the page's last fills, counts and activity rows.

Takes only `ts`, `event`, `credential_id`, `result`, `via` (page or agent), the host of
`top_origin` and whether `confirm` is `auto`. A line that isn't a JSON object of that shape is
skipped. Nothing else is read into a value (the query part of an origin is never kept: only
its host).
"""

import json
import re
from collections import deque
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from signal_console.server.tool_pages.desk.vault.store import ID_PATTERN, host_of

MAX_AUDIT_LINES = 2000
EVENTS = ("fill", "init", "add", "remove", "policy", "edit", "password")
VIAS = ("page", "agent")
RESULT_PATTERN = re.compile(r"^[a-z_]{1,40}$")
INVALID_ID = "<invalid-id>"
AUTO = "auto"


@dataclass(frozen=True)
class AuditEvent:
    """One audit line, reduced to non-secret facts."""

    ts: datetime
    event: str
    credential_id: str
    result: str
    host: str | None
    is_auto: bool
    via: str = ""


def _event(line: str) -> AuditEvent | None:
    """The line's facts, or None when it isn't a well-formed audit line."""
    try:
        raw = json.loads(line)
        if not isinstance(raw, dict):
            return None
        ts = datetime.fromisoformat(raw["ts"])
        event, credential_id, result = raw["event"], raw["credential_id"], raw["result"]
        top = raw.get("top_origin")
        host = host_of(top, ("http", "https")) if isinstance(top, str) else None
        via = raw.get("via")
    except (ValueError, KeyError, TypeError):
        return None
    ids_ok = credential_id in ("", INVALID_ID) or (
        isinstance(credential_id, str) and ID_PATTERN.fullmatch(credential_id)
    )
    if event not in EVENTS or not ids_ok or not RESULT_PATTERN.fullmatch(str(result)):
        return None
    return AuditEvent(
        ts=ts if ts.tzinfo else ts.replace(tzinfo=UTC),
        event=event,
        credential_id=credential_id,
        result=result,
        host=host,
        is_auto=raw.get("confirm") == AUTO,
        via=via if via in VIAS else "",
    )


def read_audit(path: Path, max_lines: int = MAX_AUDIT_LINES) -> list[AuditEvent]:
    """The last `max_lines` lines of the log as events, oldest first; [] when it isn't there."""
    try:
        with path.open(encoding="utf-8", errors="replace") as handle:
            tail = deque(handle, maxlen=max_lines)
    except OSError:
        return []
    return [event for event in map(_event, tail) if event]
