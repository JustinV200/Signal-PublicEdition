"""The room's work on this PC: relaying for members and unlinking a repo.

Part of rooms/actions/plain. Linking a repo and changing its rules can ask, so they are in
rooms/actions/asking/code_sharing.
"""

from typing import Any

from signal_console.rooms import flag_field
from signal_console.rooms.actions.model import Action, Call, unreadable
from signal_console.rooms.actions.one_call import Field, plain
from signal_console.rooms.actions.take_back import take_back
from signal_console.rooms.actions.takes import repo_value
from signal_console.rooms.shapes import member_relay

RELAY = "/member_relay/set"


async def _relay(call: Call) -> dict[str, Any]:
    body = {"room": call.room, "on": flag_field(call.body, "on")}
    # Turning it off takes something back, so it waits behind nothing that reads first.
    raw = await (call.write(RELAY, body) if body["on"] else take_back(call, RELAY, body))
    if not isinstance(raw.get("on"), bool):
        raise unreadable(RELAY)
    return {"relay": member_relay(raw)}


ACTIONS = (
    Action("{room}/relay", frozenset({"on"}), _relay, ("settings",)),
    plain(
        "{room}/repo-unlink",
        "/code/repos/unlink",
        Field("repo", "repo", repo_value),
        row=("repo", "Unlinked a repo."),
        changed=("code",),
    ),
)
