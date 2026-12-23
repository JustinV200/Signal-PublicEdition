"""How an asking action's write goes out: through the dialog, or quietly when none is needed.

Part of rooms/actions/asking. Activity rows hold our own words only.
"""

from collections.abc import Mapping
from typing import Any

from signal_console.rooms.actions.model import Call, sent
from signal_console.rooms.actions.take_back import take_back
from signal_console.rooms.power import Denied, NoAnswer
from signal_console.rooms.power.gate import Ask


async def ask(call: Call, path: str, question: Ask) -> dict[str, Any]:
    """`Gate.ask_then_write`, with an activity row for how it ended.

    Raises:
        Denied, NoAnswer, RoomsError: As the gate.
    """
    titles: list[str] = []

    async def noted() -> Any:
        body, shown = await question()
        titles.append(shown.title)
        return body, shown

    try:
        reply = await call.service.gate.ask_then_write(path, noted)
    except Denied as denied:
        call.record("denied", f"not done: {denied.title}")
        raise
    except NoAnswer as unsure:
        call.record("failed", f"sent, no answer: {unsure.title}")
        raise
    call.record("allowed", f"allowed: {titles[-1]}")
    return reply


async def send_quietly(
    call: Call, path: str, body: Mapping[str, Any], row: str
) -> dict[str, Any] | None:
    """Send an admin write the daemon's preview says needs no dialog.

    Returns:
        The reply, or None when nothing was sent and it needs `ask`. It has its own time
        limits, so it is never wrapped in `read_under_lock`.
    """
    reply = await sent(path, call.service.client.write_if_no_dialog(path, body))
    if reply is not None:
        call.record("changed", row)
    return reply


async def take_away(call: Call, path: str, body: Mapping[str, Any], row: str) -> dict[str, Any]:
    """`take_back` with its activity row: no dialog and no read."""
    reply = await take_back(call, path, body)
    call.record("changed", row)
    return reply
