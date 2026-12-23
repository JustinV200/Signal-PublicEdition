"""status: one managed session's state and its newest assistant texts."""

from typing import Any

from claude_sessions.ipc.ops.args import ID
from claude_sessions.ipc.ops.spec import ArgSpec, OpContext, OpSpec
from claude_sessions.ipc.ops.text_origin import SENDER
from claude_sessions.ipc.protocol import MAX_STATUS_TEXTS, ProtocolError


def check_last_n(value: int) -> None:
    """Refuse a last_n outside 0..MAX_STATUS_TEXTS.

    Raises:
        ProtocolError: value is out of range.
    """
    if not 0 <= value <= MAX_STATUS_TEXTS:
        raise ProtocolError(f'"last_n" must be between 0 and {MAX_STATUS_TEXTS}')


# The one way an agent opens room text; it marks the reader.
READ_ROOM_TEXT = ArgSpec("read_room_text", bool, is_required=False)


async def handle(ctx: OpContext, args: dict[str, Any]) -> Any:
    """Return the status, leaving last_n to the manager's default when absent."""
    if args.get(READ_ROOM_TEXT.name):
        _mark_reader(ctx, args.get(SENDER.name), args["id"])
    # The default lives in daemon.manager, which ipc must not import at runtime.
    extra = {"last_n": args["last_n"]} if "last_n" in args else {}
    return ctx.manager.status(args["id"], **extra)


def _mark_reader(ctx: OpContext, sender: str | None, shown_id: str) -> None:
    """Mark the named reader before the reply is built; a failed save refuses the read.

    A sender with no record, or an agent that isn't hidden, changes nothing. No
    sender is the console, which is shown everything anyway.
    """
    # Imported here: op specs load in the client too, which never imports the daemon.
    from claude_sessions.daemon.room_text import find_sender, read_mark

    sessions = ctx.manager.by_id()
    reader = find_sender(sessions, sender)
    if reader is None:
        return
    mark = read_mark(sessions, sender, shown_id, ctx.manager.clock())
    ctx.manager.set_room_mark(reader.record.id, mark)


OP = OpSpec(
    "status",
    (
        ID,
        ArgSpec("last_n", int, is_required=False, check=check_last_n),
        SENDER,
        READ_ROOM_TEXT,
    ),
    handle,
)
