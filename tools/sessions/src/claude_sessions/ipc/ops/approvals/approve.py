"""approve: answer a tool call waiting as an `approval` event (spec 7.4).

The console's Allow/Deny card and main (relaying the owner's answer from the
chat) both send it. An answer to a call that has already ended (answered,
timed out or cancelled) changes nothing and returns answered: false.
"""

import re
from typing import Any

from claude_sessions.ipc.ops.approvals import require_approvals
from claude_sessions.ipc.ops.spec import ArgSpec, OpContext, OpSpec
from claude_sessions.ipc.ops.text_origin import SENDER
from claude_sessions.ipc.protocol import ProtocolError

# console_approver's ids: "a-" and 8 hex digits.
APPROVAL_ID_PATTERN = re.compile(r"a-[0-9a-f]{8}")
APPROVAL_ID_MAX_CHARS = 10


def check_approval_id(value: str) -> None:
    """Refuse anything that isn't an approval id.

    Raises:
        ProtocolError: value doesn't match APPROVAL_ID_PATTERN.
    """
    if not APPROVAL_ID_PATTERN.fullmatch(value):
        raise ProtocolError(f"{value!r} isn't an approval id")


async def handle(ctx: OpContext, args: dict[str, Any]) -> dict[str, Any]:
    """Pass the answer to the waiting call; say whether one was waiting."""
    console = require_approvals(ctx).console
    _refuse_unseen(ctx, args.get(SENDER.name), console.agent_of(args["id"]))
    is_answered = console.answer(args["id"], args["allow"])
    return {"id": args["id"], "answered": is_answered}


def _refuse_unseen(ctx: OpContext, sender: str | None, asker: str | None) -> None:
    """A named sender can't answer a call it was never shown (main passing on a blind yes)."""
    # Imported here: op specs load in the client too, which never imports the daemon.
    from claude_sessions.daemon.room_text import is_hidden_from
    from claude_sessions.daemon.session import SessionError
    from claude_sessions.ipc.ops.questions.answer_question import UNSEEN

    if sender is None or asker is None:
        return
    sessions = ctx.manager.by_id()
    if is_hidden_from(sessions, sender, asker):
        raise SessionError(UNSEEN)


OP = OpSpec(
    "approve",
    (
        ArgSpec("id", str, max_chars=APPROVAL_ID_MAX_CHARS, check=check_approval_id),
        ArgSpec("allow", bool),
        SENDER,
    ),
    handle,
)
