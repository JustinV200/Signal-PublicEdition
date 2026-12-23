"""What "the user read this message" means: the mark it makes and our last stored marks.

Part of presence/receipts. Both lookups take the room's lock: call with no presence lock held.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from signal_rooms.chat import Message, RoomChat
from signal_rooms.presence.errors import PresenceError
from signal_rooms.presence.receipts.book import stored_marks
from signal_rooms.presence.receipts.marks import THREADS, Mark
from signal_rooms.sync import RoomContentApi


@dataclass(frozen=True)
class Reading:
    """One "read up to here": the thread as loaded, the new mark and our latest batch."""

    messages: Sequence[Message]
    mark: Mark
    stored: Sequence[Mark]


def reading_of(
    chat: RoomChat, content: RoomContentApi, room_id: str, thread: str, item_hash: str
) -> Reading:
    """The Reading for the message `item_hash` of the thread.

    Raises:
        PresenceError: no such thread or message.
        ChatError: no such room, sync isn't running, or the room isn't open yet.
    """
    if thread not in THREADS:
        raise PresenceError("unknown thread")
    messages = chat.thread(room_id, thread).messages
    message = next((m for m in messages if m.hash == item_hash), None)
    if message is None:
        raise PresenceError("no such message")
    stored = stored_marks(content, room_id).get(chat.own_key, [])
    return Reading(messages, Mark(thread, message.author, message.aseq), stored)
