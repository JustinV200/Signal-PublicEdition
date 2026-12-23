"""Tell open pages a schedule changed (sched-groups plan, decision 11).

Every console route that changes a schedule calls `schedules_changed` after the write worked:
it drops the Scheduler provider's tool-schedule cache and publishes a `schedules` event, so the
Scheduler page and the tool's own page re-read at once instead of on their next poll.
"""

from signal_console.server.events import new_event_id, now_iso
from signal_console.server.services import Services
from signal_console.server.tool_pages.schedule import PROVIDER

SCHEDULES_EVENT = "schedules"


def schedules_changed(services: Services, tool: str) -> None:
    """Drop the contract cache and publish `schedules` {id, tool, at}.

    Args:
        services: The console's services (its event feed).
        tool: The tool whose schedule changed (`scheduler` for scheduler items and waits).
    """
    PROVIDER.invalidate_contracts()
    services.events.publish(SCHEDULES_EVENT, {"id": new_event_id(), "tool": tool, "at": now_iso()})
