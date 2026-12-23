"""room_run_question: show this PC's owner a room agent's question, or say how it stands.

Returns {state: open | answered (with answers) | skipped}.
"""

from typing import Any

from claude_sessions.ipc.ops.room_args import ROOM
from claude_sessions.ipc.ops.room_question_args import (
    ASK,
    ASKER_ID,
    ASKER_KEY,
    KEY,
    QUESTIONS,
    ROOM_NAME,
)
from claude_sessions.ipc.ops.spec import OpContext, OpSpec


async def handle(ctx: OpContext, args: dict[str, Any]) -> Any:
    """One poll; the question closes when the polls stop."""
    from claude_sessions.daemon.rooms import room_questions, room_request_of

    return room_questions(ctx.manager).poll(args["key"], room_request_of(args))


OP = OpSpec(
    "room_run_question",
    (KEY, ROOM, ROOM_NAME, ASK, ASKER_ID, ASKER_KEY, QUESTIONS),
    handle,
)
