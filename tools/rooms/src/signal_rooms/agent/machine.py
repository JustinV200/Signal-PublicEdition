"""One line per member about their machine, from the report they chose to send us.

Part of agent/. It is what that member's PC says of itself, so it goes in the frame like any
member text. Only tools they marked shared are named.
"""

from typing import Any

from signal_rooms.membership.report import ReportError

MAX_LINE_CHARS = 200


def _line(report: dict[str, Any]) -> str:
    """`Windows 11; Example CPU, 8 cores; 16 GB; Example GPU 8 GB; tools: whiteboard, mail`."""
    computer = report["computer"]
    cpu = computer["cpu"]
    if cpu and computer["cores"]:
        cpu = f"{cpu}, {computer['cores']} cores"
    ram = computer["ram_gb"]
    gpus = [
        g["name"] if g["vram_gb"] is None else f"{g['name']} {g['vram_gb']} GB"
        for g in computer["gpus"]
    ]
    tools = [t["name"] for t in report["tools"] if t["shared"]]
    parts = [computer["os"], cpu, f"{ram} GB" if ram else None, *gpus]
    parts.append(f"tools: {', '.join(tools)}" if tools else None)
    return "; ".join(p for p in parts if p)[:MAX_LINE_CHARS]


def machine_lines(reports: Any, room_id: str) -> dict[str, str]:
    """Member key to machine line, for those we hold a report of. `reports` is the daemon's
    `report` component, or None."""
    if reports is None:
        return {}
    try:
        return {row["key"]: _line(row["report"]) for row in reports.list_reports(room_id)}
    except ReportError:
        return {}
