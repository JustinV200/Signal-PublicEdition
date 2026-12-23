"""Turn collected facts, the user's opt-in and the room's sharing settings into a report.

Part of membership/report. Pure: nothing here reads or sends.
"""

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from signal_rooms.checks import CheckError
from signal_rooms.membership.report.errors import ReportError
from signal_rooms.membership.report.optin import OptIn
from signal_rooms.membership.report.schema import MAX_REPORT_BYTES, check_report, report_text

_TOOL_MODES = ("secure", "full_trust")  # the modes in which the room may use our tools
# Stands in for the facts when a size check runs before the first collection.
NO_FACTS: dict[str, Any] = {
    "tools": [],
    "computer": dict.fromkeys(("os", "cpu", "cores", "ram_gb", "disk_gb", "disk_free_gb"))
    | {"gpus": []},
    "claude": dict.fromkeys(("plan", "five_hour_left_pct", "weekly_left_pct")),
    "skills": [],
    "mcp_servers": [],
}


@dataclass(frozen=True)
class RoomSharing:
    """What decides whether a tool is shared with one room."""

    mode: str | None  # our effective mode there
    tool_picks: tuple[str, ...] = ()
    full_auto: bool = False


def build_report(facts: Mapping[str, Any], opt_in: OptIn, room: RoomSharing) -> dict[str, Any]:
    """The full report for one room, always within the size cap (see `_fit`).

    Raises:
        ReportError: a value doesn't fit the schema.
    """
    report = {
        "v": 1,
        "tools": [{**tool, "shared": _is_shared(tool["id"], room)} for tool in facts["tools"]],
        "computer": facts["computer"],
        "claude": facts["claude"],
        "skills": facts["skills"],
        "mcp_servers": facts["mcp_servers"],
        "opt_in": opt_in.shared(),
    }
    _fit(report)
    try:
        return check_report(report)
    except CheckError as error:
        raise ReportError(f"Your report can't be sent ({error}).") from error


def too_big(facts: Mapping[str, Any], old: OptIn, new: OptIn, room: RoomSharing) -> bool:
    """Whether changing `old` to `new` shares more than fits. Sharing less is never too big."""
    if _size(new.shared()) <= _size(old.shared()):
        return False
    return build_report(facts, new, room)["opt_in"] != new.shared()


def _fit(report: dict[str, Any]) -> None:
    """Get under the cap so an untick can always be sent: trim skill names, then MCP server
    names; if the ticked content still doesn't fit, leave it all out (never keep it stale)."""
    excess = _size(report) - MAX_REPORT_BYTES
    for field in ("skills", "mcp_servers"):
        names = report[field] = list(report[field])
        while excess > 0 and names:
            last = names.pop()
            excess -= _size(last) + bool(names)  # its comma, if it had one
    if excess > 0:
        report["opt_in"] = {}


def _size(value: object) -> int:
    # surrogatepass: bad text is for check_report to refuse, not a crash here
    return len(report_text(value).encode("utf-8", "surrogatepass"))


def report_hash(report: Mapping[str, Any]) -> str:
    """SHA-256 of the sorted-key compact JSON, to tell whether something changed."""
    text = json.dumps(report, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode()).hexdigest()


def _is_shared(tool_id: str, room: RoomSharing) -> bool:
    if room.mode not in _TOOL_MODES:
        return False
    return room.full_auto or any(p.startswith(f"mcp__{tool_id}__") for p in room.tool_picks)
