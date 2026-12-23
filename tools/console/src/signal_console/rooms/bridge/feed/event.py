"""One feed event turned into changed parts, an activity row and a notice. Pure.

Part of rooms/bridge. Everything in an event comes from members or the log, so it is data:
names and texts are cleaned to one line before they are shown.
"""

from dataclasses import dataclass
from typing import Any

from signal_console.rooms import is_hex
from signal_console.rooms.shapes import iso, line, with_main_of

# The shapes entry point doesn't export these; reaching in beats a second copy.
from signal_console.rooms.shapes.fields import NAME_CHARS, PATH_CHARS, obj, strings
from signal_console.rooms.shapes.people import key_short

# kind -> the parts of the room it changes (API contract part 7).
KIND_PARTS: dict[str, tuple[str, ...]] = {
    "message": (),
    "mention": (),
    "join_request": ("head", "members"),
    # A kick also withdraws or restores posts, which no event announces (Amendment 13).
    "kick": ("list", "head", "members", "settings", "thread"),
    "warning": ("list", "head", "members", "settings"),
    "overlap": ("code",),
    "conflict": ("code",),
    "file_shared": ("files", "code"),
    "share_waiting": ("head", "shares"),
}
WITHDRAWN_PARTS = ("thread", "list")
NOTICE_CHARS = 80
MAX_PATHS = 5
ROW_CHARS = 300  # the activity log cuts a row here
MORE_PATHS = " and more"
SOMEONE = "someone"
GONE = "someone who can't be looked up any more"


@dataclass(frozen=True)
class FeedEvent:
    """One usable event of /events/list. `ts` is its sender's claim, `seen_at` our own time."""

    room: str
    kind: str
    who: str | None
    who_name: str | None
    room_name: str
    ts: object
    seen_at: float | None
    data: dict[str, Any]
    who_key: str = ""  # the short key of `who`, "" when the daemon sends none

    @property
    def is_withdrawn(self) -> bool:
        """Blanked: the room later refused what it quotes, or the room is no longer ours."""
        return self.data.get("withdrawn") is True

    @property
    def has_more_paths(self) -> bool:
        """Whether there are more shared paths than the first MAX_PATHS we show."""
        # On other kinds `truncated` is about the text.
        is_cut = self.kind in ("overlap", "conflict") and self.data.get("truncated") is True
        sent = self.data.get("shared")
        # More than we show, or than we can read.
        return is_cut or (isinstance(sent, list) and len(sent) > min(len(strings(sent)), MAX_PATHS))

    @property
    def parts(self) -> tuple[str, ...]:
        """What the pages must re-read."""
        return WITHDRAWN_PARTS if self.is_withdrawn else KIND_PARTS[self.kind]


def read_event(raw: object) -> FeedEvent | None:
    """The event, or None without a full room id or a kind we know."""
    source = obj(raw)
    room, kind = source.get("room"), source.get("kind")
    if not is_hex(room, 64) or not isinstance(kind, str) or kind not in KIND_PARTS:
        return None
    who, seen_at = source.get("who"), source.get("seen_at")
    return FeedEvent(
        room=room,
        kind=kind,
        who=who if is_hex(who, 64) else None,
        who_name=line(source.get("who_name"), NAME_CHARS) or None,
        room_name=line(source.get("room_name"), NAME_CHARS),
        ts=source.get("ts"),
        seen_at=seen_at if type(seen_at) in (int, float) else None,
        data=obj(source.get("data")),
        who_key=key_short(source.get("who_key")),
    )


def activity_row(event: FeedEvent) -> tuple[str, str] | None:
    """(row kind, text) for the Rooms page's activity; None for kinds that make no row.

    Message text is never written.
    """
    who, room, data = event.who_name or SOMEONE, event.room_name, event.data
    if event.kind == "join_request":
        return "asked", f"{who} asked to join {room}"
    if event.kind == "kick":
        kicked = "you were" if data.get("is_me") is True else f"{who} was"
        return "kicked", f"{kicked} kicked from {room}"
    if event.kind == "file_shared":
        verb = "'s agent shared" if line(data.get("agent"), NAME_CHARS) else " added"
        return "shared", f"{who}{verb} {line(data.get('path'), PATH_CHARS)}"
    if event.kind in ("overlap", "conflict"):
        return event.kind, _paths_row(event)
    return None


def _paths_row(event: FeedEvent) -> str:
    """The row of an overlap or conflict: whole paths, then "and more" if any was left out.

    Only a first path too long on its own is shortened, with a mark inside it.
    """
    head = f"! {event.kind}: you and {_other_side(event)} on "
    sent = strings(event.data.get("shared"))
    # Fitted here: the log would cut the end off without a word.
    room = ROW_CHARS - len(head) - len(MORE_PATHS)
    shown: list[str] = []
    for path in sent[:MAX_PATHS]:
        whole = line(path, PATH_CHARS)
        if len(", ".join([*shown, whole])) > room:
            break
        shown.append(whole)
    if sent and not shown:
        shown = [line(sent[0], room)]
    is_cut = event.has_more_paths or len(shown) < len(sent)
    return head + ", ".join(shown) + (MORE_PATHS if is_cut else "")


def _other_side(event: FeedEvent) -> str:
    """Whom an overlap or conflict is with.

    A conflict says `with_main`; without it (an older daemon) and on an overlap, no `who`
    means main.
    """
    flag = with_main_of(event.kind, event.data)
    if flag is True:
        return "main"
    if event.who:
        return event.who_name or SOMEONE
    return GONE if flag is False else "main"


def notice_of(event: FeedEvent) -> dict[str, Any]:
    """RoomNotice without its id."""
    who, thread = event.who_name, event.data.get("thread")
    if event.kind == "join_request":
        # A joiner isn't in the log yet, so `who_name` is at best their key.
        who = line(event.data.get("name"), NAME_CHARS) or who
    return {
        "room": event.room,
        "roomName": event.room_name,
        "kind": event.kind,
        "who": who,
        "whoKey": event.who_key,
        "thread": thread if thread in ("chat", "agent") else None,
        "at": iso(event.ts),
        "text": line(event.data.get("text"), NOTICE_CHARS),
        "paths": strings(event.data.get("shared"))[:MAX_PATHS],
        "morePaths": event.has_more_paths,
        "withMain": with_main_of(event.kind, event.data),
        "isMe": event.data.get("is_me") is True,  # R6: the notice is about you
    }
