"""Which events go in the brief, and the `brief log` arguments for each.

Part of events/brief. Titles start with fixed words and every value is one argument, so member
text can never become an option. Every entry is marked untrusted. Names are
self-chosen, so the detail starts with the member's short key fingerprint.
"""

from signal_rooms.chat.labels import short_fingerprint
from signal_rooms.events.brief.clean import one_line

MAX_TITLE_CHARS = 140
MAX_DETAIL_CHARS = 600
_ROOM_CHARS = 8
_WARNING_WORDS = {
    "mode_changed": "mode changed from {old} to {new}",
    "room_ended": "the room ended",
    "owner_changed": "the owner changed",
}


def brief_args(event: dict, own_key: str) -> list[str] | None:
    """The arguments after `brief` for one event's JSON, or None when it isn't brief news."""
    entry = _entry(event, own_key)
    if entry is None:
        return None
    kind, priority, title, detail = entry
    if event["who"] not in (None, own_key):
        detail = f"Key {short_fingerprint(event['who'])}. {detail}"
    family = f"rooms:{event['room'][:_ROOM_CHARS]}:{event['kind']}"
    return [
        "log",
        kind,
        one_line(title, MAX_TITLE_CHARS),
        f"--detail={one_line(detail, MAX_DETAIL_CHARS)}",
        "--priority",
        priority,
        "--source",
        "rooms",
        "--untrusted",
        "--family",
        family,
    ]


def _entry(event: dict, own_key: str) -> tuple[str, str, str, str] | None:
    """(brief kind, priority, title, detail)."""
    kind, data = event["kind"], event["data"]
    room, who = event["room_name"], event["who_name"]
    match kind:
        case "join_request":
            name = data["name"]
            title = f"Room join request: {name} wants to join {room}"
            return "heads_up", "high", title, name
        case "mention":
            return "new", "normal", f"Room mention from {who} in {room}", data["text"]
        case "kick":
            priority = "high" if data["is_me"] else "normal"
            return "heads_up", priority, f"Room member removed: {who} from {room}", ""
        case "warning":
            words = _WARNING_WORDS[data["code"]].format(old=data["old"], new=data["new"])
            return "heads_up", "high", f"Room change in {room}: {words}", words
        case "overlap" | "conflict":
            nobody = "main" if data.get("with_main") else "someone no longer in the room"
            title = f"Room code {kind} with {who or nobody} in {room}"
            return "heads_up", "normal", title, data["text"]
        case "file_shared" if event["who"] == own_key:
            name = data["path"].rsplit("/", 1)[-1]
            return "done", "low", f"Your agent shared {name} into {room}", data["path"]
        case "share_waiting":
            title = f"Your agent wants to share {data['name']} into {room}"
            return "heads_up", "high", title, f"Agent: {data['agent']}"
    return None
