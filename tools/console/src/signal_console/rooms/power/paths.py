"""Every rooms daemon path the console may call, and what kind each one is.

`GuardedClient` refuses a path that isn't here, so a new daemon path needs a line before
anything can call it, reads included.
"""

from collections.abc import Callable, Mapping
from enum import Enum
from types import MappingProxyType
from typing import Any


class Kind(Enum):
    """How a daemon path may be called."""

    READ = "read"  # `read` only
    CONTENT = "content"  # `write`; signs content or a read mark, never a log entry
    WRITE = "write"  # `write`; changes this PC or signs a log entry, no dialog
    ASKS = "asks"  # only through the gate, except the quiet bodies below


_READS = """
    /status /rooms/list /links /sync/status /join/summary /join/status /join/codes
    /join/requests /join/invites /join/invite/people /join/invite/suggestions /admin/log
    /admin/view /admin/preview /admin/opt_in/summary /chat/list /presence/view /events/list
    /events/unread /files/list /files/deletes /member_relay/show /report/mine /report/list
    /skills/list /skills/review /skills/preview /code/repos/list /code/work /code/share/pending
    /code/share/content /agent/access /agent/status /agent/tools /dm/list /admin/recovery/code
"""
_CONTENT = """
    /chat/send /agent/ask /agent/compact /presence/typing /presence/read /events/read
"""
_WRITES = """
    /join/create /join/pair /join/confirm /join/decline /join/codes/create /join/codes/revoke
    /join/vote /join/invite /join/invites/accept /join/invites/decline /agent/clear
    /skills/unapprove /skills/import /member_relay/set /report/opt-in /code/repos/unlink
    /presence/settings /files/deletes/restore /files/open /files/show /dm/open /dm/mode /dm/end
    /dm/block /admin/recovery/saved
"""
_ASKS = """
    /admin/kick /admin/promote /admin/demote /admin/end /admin/mode /admin/leave
    /skills/approve /skills/auto-approve /files/deletes/send /agent/access/set
    /code/share/setting /admin/reinstate /admin/setting /admin/grant /admin/powers
    /admin/opt_in /code/repos/link /code/repos/rules /code/share/answer
"""
# Missing on purpose. Held until the daemon's new shapes: /admin/transfer, /admin/step_down,
# /admin/rotate, /adopt/*, /room/email. Waiting for theirs:
# /join/invite/suggest, /member_relay/caps, /agent/stop, /agent/info.
# Never called from here: /code/share, /member_relay/address, /reload, */test/*.

PATHS: Mapping[str, Kind] = MappingProxyType(
    {
        path: kind
        for kind, listed in (
            (Kind.READ, _READS),
            (Kind.CONTENT, _CONTENT),
            (Kind.WRITE, _WRITES),
            (Kind.ASKS, _ASKS),
        )
        for path in listed.split()
    }
)

# Setting paths that also read, when the body names nothing but the room.
ALSO_READ = frozenset({"/presence/settings", "/code/share/setting"})

# Tool picks that stay in the room folder or take no address. WebFetch isn't one: any member
# could have this PC fetch an address they choose, the LAN and tailnet included.
QUIET_PICKS = frozenset({"Read", "Glob", "Grep", "Write", "Edit", "WebSearch"})


def _only(body: Mapping[str, Any], key: str, value: bool) -> bool:
    """Whether the body is exactly `{room, key: value}` (the bool itself, not 0 or None)."""
    return body.keys() == {"room", key} and body[key] is value


def _quiet_access(body: Mapping[str, Any]) -> bool:
    """Turning full auto or contribute off, or a tool set made only of harmless picks."""
    if _only(body, "room_full_auto", False) or _only(body, "contribute", False):
        return True
    keys = body.keys() - {"was"}  # an addition sends the `rev` it was decided on
    if keys != {"room", "tool_picks"} or type(body.get("was", 0)) is not int:
        return False
    picks = body["tool_picks"]
    return isinstance(picks, list) and all(
        isinstance(pick, str) and pick in QUIET_PICKS for pick in picks
    )


# The bodies of an ASKS path that only take something away, so they go without a dialog. Each
# names the exact keys: an unexpected body asks.
QUIET: Mapping[str, Callable[[Mapping[str, Any]], bool]] = MappingProxyType(
    {
        # The daemon refuses an owner's leave without the recovery code, and nothing is deleted.
        "/admin/leave": lambda body: _only(body, "delete_copy", False),
        "/skills/auto-approve": lambda body: _only(body, "on", False),
        "/agent/access/set": _quiet_access,
        # `ask` gives nothing: every file then waits for the owner's own yes. Only `on` asks.
        "/code/share/setting": lambda body: (
            body.keys() == {"room", "file_sharing"} and body["file_sharing"] in ("off", "ask")
        ),
        # Stopping a repo's sharing, and refusing a waiting file.
        "/code/repos/rules": lambda body: (
            body.keys() == {"room", "repo", "shared"} and body["shared"] is False
        ),
        "/code/share/answer": lambda body: (
            body.keys() == {"room", "id", "allow"} and body["allow"] is False
        ),
        # Revoking one grant, and leaving a manager with no powers.
        "/admin/grant": lambda body: (
            body.keys() == {"room", "member", "grant", "on"} and body["on"] is False
        ),
        "/admin/powers": lambda body: (
            body.keys() == {"room", "member", "powers"} and body["powers"] == []
        ),
    }
)

# The paths whose dialog depends on the daemon's preview, and the log op each one previews as.
_PREVIEW_OPS = {
    "/admin/reinstate": "reinstate",
    "/admin/setting": "setting",
    "/admin/grant": "grant",  # "revoke" when `on` is False
    "/admin/powers": "manager_powers",
}

# What the phone door may send: the reads its pages make, a chat line and its own read marks.
# Never more. Named one by one, not taken from `_CONTENT`: a new content path stays off it.
_PHONE_READS = """
    /rooms/list /sync/status /admin/view /presence/view /join/requests /join/status
    /join/invites /join/invite/suggestions /events/unread /events/list /agent/access
    /agent/status /code/share/pending /chat/list /files/list /files/deletes
"""
_PHONE_WRITES = "/chat/send /presence/read /events/read"
PHONE_PATHS = frozenset((_PHONE_READS + _PHONE_WRITES).split())

if any(PATHS.get(path) not in (Kind.READ, Kind.CONTENT) for path in PHONE_PATHS):
    raise ValueError("a phone path may only read or send content")


def is_quiet(path: str, body: Mapping[str, Any]) -> bool:
    """Whether this body of an ASKS path goes without a dialog."""
    rule = QUIET.get(path)
    return rule is not None and rule(body)


def preview_of(path: str, body: Mapping[str, Any]) -> dict[str, Any] | None:
    """The `/admin/preview` body asking about exactly this write, or None if there is none."""
    op = _PREVIEW_OPS.get(path)
    if op is None or "room" not in body:
        return None
    fields = {key: value for key, value in body.items() if key != "room"}
    if op == "grant":
        is_on = fields.pop("on", None)
        if type(is_on) is not bool:
            return None
        op = "grant" if is_on else "revoke"
    return {"room": body["room"], "op": op, "fields": fields}
