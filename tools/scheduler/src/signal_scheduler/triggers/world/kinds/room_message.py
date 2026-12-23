"""The room message trigger: another member posts in a room's human chat, from `rooms events`.

  {"kind": "room_message", "room": "<64 hex>", "sender": "<64 hex>", "mention_only": true,
   "contains": "deploy", "every_minutes": 10}

All fields but `kind` are optional. Agent-thread lines and withdrawn or blank messages don't
fire, and the feed never holds our own. It lives with the outside triggers because other
members write the text: it reaches an agent only as the event payload, inside the untrusted
frame. A sender is a key, never a name (names are self-chosen and can repeat). Direct messages
aren't room messages, so they never fire it.
"""

import json
import logging
import re
import unicodedata
from dataclasses import replace

from signal_scheduler.checks import CheckContext, Errors, check_bool, check_text
from signal_scheduler.triggers import TriggerKind, poll_every
from signal_scheduler.triggers.world.common import WorldError, check_spec, framed_json
from signal_scheduler.triggers.world.event import Event, make_event
from signal_scheduler.triggers.world.hook import as_kind_poll
from signal_scheduler.triggers.world.sources import Sources

FIELDS = {"room", "sender", "mention_only", "contains"}
ROOMS_TAG = "untrusted_room_content"
ID_PATTERN = re.compile(r"[0-9a-f]{64}")
SHORT_KEY_PATTERN = re.compile(r"[A-Z2-7]{4}-[A-Z2-7]{4}")  # the feed's `who_key`
CURSOR_PATTERN = re.compile(r"[0-9a-f]{8}-[0-9]{1,15}")
MAX_CONTAINS_CHARS = 200
SHORT_ID_CHARS = 8
PAGE_LIMIT = 200
MAX_PAGES = 5
MAX_MESSAGES = 20
MAX_TEXT_CHARS = 1000
NOT_IN_ROOM = "You're not in that room any more, or it has ended, so this schedule can't run."

log = logging.getLogger(__name__)


def validate(spec: dict, ctx: CheckContext) -> Errors:
    """Field errors for a room message trigger."""
    errors = check_spec(spec, FIELDS, ctx)
    for field, words in (("room", "Pick a room."), ("sender", "Pick a member.")):
        value = spec.get(field, "0" * 64)
        if not (isinstance(value, str) and ID_PATTERN.fullmatch(value)):
            errors[field] = words
    checks = {
        "mention_only": check_bool,
        "contains": lambda value: check_text(value, MAX_CONTAINS_CHARS),
    }
    for field, check in checks.items():
        error = check(spec[field]) if field in spec else None
        if error:
            errors[field] = error
    return errors


def describe(spec: dict) -> str:
    """'A room message in room 3f2a91bc that mentions you containing "deploy"'."""
    # The stored sender is the whole key, so it shows as its start, not the short fingerprint.
    parts = ["A room message"]
    if "room" in spec:
        parts.append(f"in room {spec['room'][:SHORT_ID_CHARS]}")
    else:
        parts.append("in any room (not direct messages)")
    if "sender" in spec:
        parts.append(f"from member {spec['sender'][:SHORT_ID_CHARS]}")
    if spec.get("mention_only"):
        parts.append("that mentions you")
    if "contains" in spec:
        parts.append(f"containing {json.dumps(spec['contains'])}")
    return " ".join(parts)


def poll(spec: dict, memory: dict | None, sources: Sources) -> tuple[dict, Event | None]:
    """Check the room feed for new messages; at most one event for all of them.

    Args:
        spec: The trigger.
        memory: {"cursor": ...} from last time. Anything else (None, or what another kind
            left before the item was edited) makes this the baseline check.
        sources: Runs the rooms CLI.

    Raises:
        WorldError: rooms failed or printed something unexpected, or we're no longer in the
            chosen room and have nothing left to fire.
    """
    # A message that names us is a `mention` in the feed instead of a `message`.
    args = ["events", "--kind=mention"]
    if not spec.get("mention_only"):
        args.append("--kind=message")
    if "room" in spec:
        args.append(f"--room={spec['room']}")
    since = (memory or {}).get("cursor")
    if not (isinstance(since, str) and CURSOR_PATTERN.fullmatch(since)):
        # The newest page: its `more` only says older events were left out.
        page = _page(sources, [*args, "--limit=1"])
        if page.get("in_room") is False:
            raise WorldError(NOT_IN_ROOM)
        return {"cursor": page["cursor"]}, None
    rows, cursor, has_left = _since(sources, args, since)
    kept = [message for row in rows if (message := _message(row, spec))]
    # What arrived before we left still fires; the next check says so.
    if has_left and not kept:
        raise WorldError(NOT_IN_ROOM)
    return {"cursor": cursor}, _event(spec, kept) if kept else None


def _since(sources: Sources, args: list[str], cursor: str) -> tuple[list, str, bool]:
    """The rows after `cursor` (up to MAX_PAGES pages; the rest waits for the next check), the
    new cursor, and whether there's nothing left to read in a room we're out of. A reset drops
    the rows: the trigger misses what was in between."""
    rows: list = []
    for _ in range(MAX_PAGES):
        page = _page(sources, [*args, f"--since={cursor}", f"--limit={PAGE_LIMIT}"])
        cursor = page["cursor"]
        if page["reset"]:
            log.warning("The room feed was reset, so room messages may have been missed.")
            return [], cursor, _is_finished(page)
        rows += page["events"]
        if not page["more"]:
            break
    return rows, cursor, _is_finished(page)


def _is_finished(page: dict) -> bool:
    """We're out of the room and this was its last page. With `more`, the cursor must still move
    on, or the same pages would be read forever and a match further on would never fire."""
    return page.get("in_room") is False and not page["more"]


def _page(sources: Sources, args: list[str]) -> dict:
    data = framed_json(sources.run_tool("rooms", args), ROOMS_TAG, "rooms events")
    if not (
        isinstance(data, dict)
        and isinstance(data.get("events"), list)
        and isinstance(data.get("cursor"), str)
        and CURSOR_PATTERN.fullmatch(data["cursor"])
        and isinstance(data.get("more"), bool)
        and isinstance(data.get("reset"), bool)
    ):
        raise WorldError("rooms events printed an unexpected shape")
    return data


def _message(row: object, spec: dict) -> dict | None:
    """The feed row as a payload message, or None when it's not one this trigger fires on."""
    data = row.get("data") if isinstance(row, dict) else None
    if not isinstance(data, dict):
        return None
    words = [row.get("room"), row.get("room_name"), row.get("who"), row.get("who_name")]
    words += [row.get("who_key"), data.get("text")]
    if not all(isinstance(word, str) for word in words) or not isinstance(row.get("ts"), int):
        return None
    room, room_name, who, name, short_key, text = words
    if not (ID_PATTERN.fullmatch(who) and SHORT_KEY_PATTERN.fullmatch(short_key)):
        return None  # the short key goes in the title, so it must be that and nothing else
    if data.get("thread") != "chat" or data.get("withdrawn") is True or not text.strip():
        return None
    if spec.get("sender", who) != who or _fold(spec.get("contains", "")) not in _fold(text):
        return None
    message = {
        "room": room,
        "room_name": room_name,
        "from": who,
        "from_key": short_key,
        "name": name,
        "time": row["ts"],  # the sender's claim: passed on, never used to filter or sort
        "mentions_me": row.get("kind") == "mention",
        "text": text[:MAX_TEXT_CHARS],
    }
    if len(text) > MAX_TEXT_CHARS or data.get("truncated") is True:
        message["truncated"] = True
    return message


def _fold(text: str) -> str:
    """`text` for matching: any case, composed or decomposed accents."""
    return unicodedata.normalize("NFC", text).casefold()


def _event(spec: dict, messages: list[dict]) -> Event:
    """One event for the newest messages (the feed gives them oldest first)."""
    words = "Room mention from" if spec.get("mention_only") else "New room message from"
    newest = messages[-MAX_MESSAGES:]
    data = {"source": "room", "left_out": len(messages) - len(newest), "messages": newest}
    event = make_event(words, newest[-1]["name"], data)
    # Names are self-chosen, so the title also says whose key it was.
    return replace(event, title=f"{event.title} ({newest[-1]['from_key']})")


KIND = TriggerKind(
    name="room_message",
    validate=validate,
    describe=describe,
    checked=poll_every,
    poll=as_kind_poll(poll),
)
