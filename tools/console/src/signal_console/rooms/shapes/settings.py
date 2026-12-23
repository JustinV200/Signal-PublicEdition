"""Settings and reports: rooms settings, the member relay, join report ticks, member reports.

Part of rooms/shapes.
"""

from typing import Any

from signal_console.rooms.shapes.fields import (
    NAME_CHARS,
    count,
    exact_list,
    is_on,
    iso,
    kept,
    line,
    lines,
    number,
    obj,
    one_of,
    page_words,
    rows,
    text_or_none,
)
from signal_console.rooms.shapes.people import person

RELAY_MODES = ("public", "public_then_custom", "custom")
TICKS = ("files", "information", "scripts")
URL_CHARS = 256
# RelayLimits field -> (lowest, highest, default), the daemon's ranges.
RELAY_LIMITS = {
    "bytesPerSec": (65_536, 1_000_000_000, 2_000_000),
    "monthlyBytes": (0, 2**50, 20_000_000_000),
    "newConnsPerMin": (5, 1000, 10),
}


def rooms_settings(status: object, presence: object, ui: Any) -> dict[str, Any]:
    """RoomsSettings from /status, /presence/settings and our saved UI state.

    `ui` is a RoomsUi (`email`, `email_consented_at` as ISO text).
    """
    relays, switches = obj(obj(status).get("relays")), obj(presence)
    address, consented = ui.email, ui.email_consented_at  # our own, and sent back
    # Sent back together. Odd urls give custom with none, which the daemon won't save.
    urls = exact_list(relays.get("urls"), URL_CHARS)
    mode = "custom" if urls is None else one_of(relays.get("mode"), RELAY_MODES, "custom")
    return {
        "relays": {"mode": mode, "urls": urls or []},
        "sendTyping": is_on(switches.get("typing")),
        "sendReceipts": is_on(switches.get("receipts")),
        "email": {"address": address, "consentedAt": consented} if address and consented else None,
    }


def member_relay(raw: object) -> dict[str, Any]:
    """MemberRelay from /member_relay/show; `usage` is None until the daemon sends all of it."""
    source = obj(raw)
    used, monthly = number(source.get("used_bytes")), number(source.get("monthly_bytes"))
    spent = source.get("spent")
    usage = None
    if used is not None and monthly is not None and isinstance(spent, bool):
        usage = {"usedBytes": used, "monthlyBytes": monthly, "spent": spent}
    return {
        "on": is_on(source.get("on")),
        "running": is_on(source.get("running")),
        "url": text_or_none(source.get("url")),
        "clients": count(source.get("clients")),
        "reached": is_on(source.get("reached")),
        "error": page_words(
            source.get("error"), "The relay couldn't read or write its files on this PC."
        ),
        "usage": usage,
    }


def relay_limits(saved: object) -> dict[str, int]:
    """The saved RelayLimits when all three are in range, else the defaults."""
    values = {field: number(obj(saved).get(field)) for field in RELAY_LIMITS}
    for field, (low, high, _) in RELAY_LIMITS.items():
        if values[field] is None or not low <= values[field] <= high:
            return {name: default for name, (_, _, default) in RELAY_LIMITS.items()}
    return values


def _shared_file(raw: dict) -> dict[str, Any] | None:
    name = raw.get("name")  # unchanged: a file you share is never left out of the list
    return {"name": name, "size": count(raw.get("size"))} if isinstance(name, str) else None


def _script(raw: dict) -> dict[str, Any] | None:
    """One script, unchanged: the page sends the whole list back."""
    name, about = raw.get("name"), raw.get("about")
    if not isinstance(name, str):
        return None
    return {"name": name, "about": about if isinstance(about, str) else None}


def report_opt_in(raw_opt_in: object, report: object = None) -> dict[str, Any]:
    """ReportOptIn from `opt_in` of /report/mine or /report/opt-in.

    `report` is /report/mine's report. None means it is still being collected; one that left out
    everything we ticked and filled in was too big to send. A /report/opt-in reply carries no
    report, so pass the one from /report/mine with it.
    """
    source = obj(raw_opt_in)
    ticked = source.get("ticked")
    information = source.get("information")
    shaped = {
        "ticked": [tick for tick in TICKS if isinstance(ticked, list) and tick in ticked],
        "files": kept(source.get("files"), _shared_file),
        "information": information if isinstance(information, str) else None,
        "scripts": kept(source.get("scripts"), _script),
    }
    has_content = any(shaped[tick] for tick in shaped["ticked"])
    left_out = isinstance(report, dict) and not report.get("opt_in")
    return {**shaped, "tooBig": has_content and left_out, "collecting": report is None}


def _tool(raw: dict) -> dict[str, Any] | None:
    tool = line(raw.get("id"), NAME_CHARS)
    if not tool:
        return None
    return {"id": tool, "name": line(raw.get("name")), "shared": is_on(raw.get("shared"))}


def member_report(raw: object) -> dict[str, Any] | None:
    """MemberReport from a /report/list row, or None without the member's key."""
    source = obj(raw)
    member = person(source, with_role=False)
    if member is None:
        return None
    report = obj(source.get("report"))
    computer, claude = obj(report.get("computer")), obj(report.get("claude"))
    return {
        "person": member,
        "at": iso(source.get("at")),
        "tools": kept(report.get("tools"), _tool),
        "computer": {
            "os": text_or_none(computer.get("os")),
            "cpu": text_or_none(computer.get("cpu")),
            "cores": number(computer.get("cores")),
            "ramGb": number(computer.get("ram_gb")),
            "gpus": [
                {"name": line(gpu.get("name")), "vramGb": number(gpu.get("vram_gb"))}
                for gpu in rows(computer.get("gpus"))
                if line(gpu.get("name"))
            ],
            "diskGb": number(computer.get("disk_gb")),
            "diskFreeGb": number(computer.get("disk_free_gb")),
        },
        "claude": {
            "plan": text_or_none(claude.get("plan"), NAME_CHARS),
            "fiveHourLeftPct": number(claude.get("five_hour_left_pct")),
            "weeklyLeftPct": number(claude.get("weekly_left_pct")),
        },
        "skills": lines(report.get("skills")),
        "mcpServers": lines(report.get("mcp_servers")),
    }
