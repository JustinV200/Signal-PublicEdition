"""Build one thread (chat or agent) from the accepted items, in the order chat/order/ gives.

Part of chat/. Unreadable peer fields and forged replies are skipped and counted; compact items
show as notes from their envelope only (their fields are never parsed here), and a Clear (a log
entry) shows as a note in the chat thread and ends a stretch of the agent thread.
"""

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace

from signal_rooms.chat.agent import parse_agent, without_forged
from signal_rooms.chat.fields import parse_chat
from signal_rooms.chat.mentions import find_mentions
from signal_rooms.chat.order import Line, Spot, believe_all
from signal_rooms.checks import MAX_SAFE_INT
from signal_rooms.signing import SignedRecord
from signal_rooms.sync import ClearMark, Segments

CHAT_THREAD = "chat"
AGENT_THREAD = "agent"
# The item types shown in each thread.
THREAD_TYPES = {CHAT_THREAD: ("chat", "compact"), AGENT_THREAD: ("agent",)}
# Gives each line its place in the order, by hash.
Settler = Callable[[Sequence[Line]], Mapping[str, Spot]]


@dataclass(frozen=True)
class Message:
    """One line of a thread. `kind` is chat, compact, clear, ask, reply, request, help, stop,
    question or answer; `text` is None for the compact and clear notes and the last three.
    `runner` is set for asks, and for requests (the member asked); `request` for help, whose
    `ask` is its request's (a stop's and an answer's is the ask they are about). `order_ts` and
    `order_n` are its spot in the order; `placed_ts` is set while `ts` is ahead of this PC's
    clock."""

    hash: str
    author: str
    aseq: int
    ts: int
    order_ts: int
    kind: str
    text: str | None
    ask: str | None = None
    asker: str | None = None
    mentions: tuple[str, ...] = ()
    runner: str | None = None
    # Last and defaulted, so archive records written without them still load.
    order_n: int = 0
    placed_ts: int | None = None
    request: str | None = None
    # A question's `q` and `questions`, or an answer's `question` and `answers`.
    extra: dict | None = None


@dataclass(frozen=True)
class Thread:
    """Messages oldest first (since the last Clear), how many items were skipped, and the
    finished stretches, oldest first."""

    messages: tuple[Message, ...]
    skipped: int
    archived: tuple[tuple[Message, ...], ...] = ()


def _message(record: SignedRecord, fields: object) -> Message | None:
    """The message for one item, or None when its fields are unreadable."""
    body = record.body
    base = (record.hash, record.author, body["aseq"], body["ts"], body["ts"])
    if body["type"] == "compact":
        return Message(*base, "compact", None)
    if body["type"] == "chat":
        text = parse_chat(fields)
        return None if text is None else Message(*base, "chat", text, mentions=find_mentions(text))
    agent = parse_agent(fields)
    if agent is None:
        return None
    mentions = find_mentions(agent.text) if agent.kind == "ask" else ()
    extra = (agent.ask, agent.asker, mentions, agent.runner)
    return Message(*base, agent.kind, agent.text, *extra, request=agent.request, extra=agent.extra)


def sort_key(message: Message) -> tuple[int, int, str, int]:
    """The total order of a thread on this PC."""
    return (message.order_ts, message.order_n, message.author, message.aseq)


def _order(messages: list[Message], settler: Settler) -> tuple[Message, ...]:
    """`messages` with their spots filled in, sorted. A Clear note is a chain of its own."""
    lines = [
        Line(m.hash, m.hash if m.kind == "clear" else m.author, m.author, m.aseq, m.ts)
        for m in messages
    ]
    spots = settler(lines)
    placed = (
        replace(m, order_ts=spot.at, order_n=spot.nth, placed_ts=spot.placed_ts)
        for m in messages
        for spot in (spots[m.hash],)
    )
    return tuple(sorted(placed, key=sort_key))


def _clear_note(mark: ClearMark) -> Message:
    """The chat thread's note for one Clear; it keeps the entry's own time."""
    # A note has no item aseq. Its log seq counted down from the largest number a cursor or
    # receipt can carry: an honest item's aseq never gets up there, so (author, aseq) names one
    # line. Only an author who lies about aseq or seq can collide, and only with their own lines.
    aseq = MAX_SAFE_INT - mark.seq
    return Message(mark.hash, mark.author, aseq, mark.ts, mark.ts, "clear", None)


def _stretches(
    ordered: tuple[Message, ...], heads: dict[str, str], segments: Segments
) -> list[tuple[Message, ...]]:
    """`ordered` split at the Clears. A reply, request or help goes where its ask is, whatever its
    own head."""
    buckets: list[list[Message]] = [[] for _ in range(segments.current + 1)]
    for message in ordered:
        head = heads[message.ask or message.hash]
        buckets[segments.of(head)].append(message)
    return [tuple(bucket) for bucket in buckets]


def build_thread(
    pairs: Iterable[tuple[SignedRecord, dict]],
    segments: Segments | None = None,
    marks: Sequence[ClearMark] = (),
    settler: Settler = believe_all,
) -> Thread:
    """The thread for `(record, fields)` pairs of the accepted items of this thread's types.

    With `segments` (the agent thread) only the stretch since the last Clear is in `messages`;
    `marks` (the chat thread) adds a note per Clear; `settler` orders the lines.
    """
    messages: list[Message] = []
    heads: dict[str, str] = {}
    total = 0
    for record, fields in pairs:
        total += 1
        message = _message(record, fields)
        if message is not None:
            messages.append(message)
            if segments is not None:
                heads[message.hash] = record.body["head"]
    messages = without_forged(messages)
    skipped = total - len(messages)
    ordered = _order([*messages, *map(_clear_note, marks)], settler)
    if segments is None:
        return Thread(ordered, skipped)
    *archived, current = _stretches(ordered, heads, segments)
    return Thread(current, skipped, tuple(archived))
