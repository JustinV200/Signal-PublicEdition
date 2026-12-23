"""The room agent: its part of the page, our access choices and who pays.

Part of rooms/shapes.
"""

from typing import Any

from signal_console.rooms.shapes.fields import (
    ID_LENGTH,
    NAME_CHARS,
    flag_or_none,
    hex_or_none,
    is_on,
    iso,
    obj,
    one_of,
    page_words,
    strings,
    text_or_none,
)
from signal_console.rooms.shapes.join import RUNS_ON
from signal_console.rooms.shapes.people import Named
from signal_console.rooms.shapes.thread import working_asks

FULL_PCT = 100


def _is_key_list(value: object) -> bool:
    return isinstance(value, list) and all(hex_or_none(key, ID_LENGTH) for key in value)


def payer(raw: object) -> dict[str, Any] | None:
    """Payer from the daemon's, or None when there is none or any part of it is odd.

    The page sends it back whole, so a shortened list would change who pays.
    """
    source = obj(raw)
    runs_on, member = one_of(source.get("runs_on"), RUNS_ON, None), source.get("member")
    include, exclude = source.get("include"), source.get("exclude")
    if runs_on is None or (member is not None and hex_or_none(member) is None):
        return None
    if not (_is_key_list(include) and _is_key_list(exclude)):
        return None
    return {"runsOn": runs_on, "member": member, "include": include, "exclude": exclude}


def payer_to_daemon(value: Any) -> Any:
    """The page's Payer as the daemon spells it.

    Unknown keys, and a value that isn't an object, pass through so the daemon refuses them.
    """
    if not isinstance(value, dict):
        return value
    return {("runs_on" if key == "runsOn" else key): item for key, item in value.items()}


def room_access(raw: object) -> dict[str, Any]:
    """RoomAccess from an /agent/access reply."""
    source = obj(raw)
    return {
        "toolPicks": strings(source.get("tool_picks")),  # sent back, so unchanged
        "fullAuto": is_on(source.get("room_full_auto")),
        "contribute": flag_or_none(source.get("contribute")),
        "contributing": flag_or_none(source.get("contributing")),
    }


def _percent(value: object) -> int | None:
    is_number = isinstance(value, int | float) and not isinstance(value, bool)
    return int(value) if is_number and 0 <= value <= FULL_PCT else None


def _done_at(value: object) -> str | None:
    """The `ts` of a `{by, ts}` (Amendment 48), or None: never a made-up 1970."""
    stamp = iso(obj(value).get("ts"))
    return None if stamp == iso(None) else stamp


def agent_part(
    status: object, access: object, names: dict[str, Named], own_key: str, model: object = None
) -> dict[str, Any]:
    """AgentPart from /agent/status and /agent/access.

    `model` is the room's model setting, which neither reply carries.
    """
    source = obj(status)
    return {
        "enabled": is_on(source.get("enabled")),
        "model": text_or_none(model, NAME_CHARS),
        "payer": payer(source.get("payer")),
        "asks": working_asks(source.get("asks"), names, own_key),
        "threadPct": _percent(source.get("thread_pct")),
        "lastCompact": _done_at(source.get("last_compact")),
        "lastClear": _done_at(source.get("last_clear")),
        "lastError": page_words(
            source.get("last_error"), "The room agent hit a problem on this PC."
        ),
        "access": room_access(access),
    }
