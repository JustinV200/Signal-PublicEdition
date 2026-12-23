"""answer_question: answer or skip an agent's question waiting as a `question` event (plan D8).

The console's question dialog and main (relaying the owner's text or voice
reply) both send it. `answers` maps each answered question's text, or its
1-based number as a string ("1"), to its answer (a multi-select's labels
joined with ", ", or typed Other text); `skipped: true` skips instead, and
exactly one of the two is given. An answer to a question that has already
ended changes nothing and returns answered: false.
"""

import re
from typing import Any

from claude_sessions.ipc.ops.spec import ArgSpec, OpContext, OpSpec
from claude_sessions.ipc.ops.text_origin import ORIGIN_ARGS, take_origin
from claude_sessions.ipc.protocol import ProtocolError

# daemon.questions' ids: "q-" and 8 hex digits.
QUESTION_ID_PATTERN = re.compile(r"q-[0-9a-f]{8}")
QUESTION_ID_MAX_CHARS = 10
# One ask carries a few questions (Claude's tool allows up to 4).
MAX_ANSWERS = 10
# Room for a long question's full text as a key, and a paragraph as an answer.
MAX_TEXT_CHARS = 2000


def check_question_id(value: str) -> None:
    """Refuse anything that isn't a question id.

    Raises:
        ProtocolError: value doesn't match QUESTION_ID_PATTERN.
    """
    if not QUESTION_ID_PATTERN.fullmatch(value):
        raise ProtocolError(f"{value!r} isn't a question id")


def check_answers(value: dict[str, Any]) -> None:
    """Refuse an answers map that isn't a few short strings: question text or number -> answer.

    Raises:
        ProtocolError: Too many entries, or a key or value isn't a string within its cap.
    """
    if len(value) > MAX_ANSWERS:
        raise ProtocolError(f"answers has more than {MAX_ANSWERS} entries")
    for question, answer in value.items():
        if not isinstance(answer, str):
            raise ProtocolError("every answer must be a string")
        if len(question) > MAX_TEXT_CHARS or len(answer) > MAX_TEXT_CHARS:
            raise ProtocolError(f"a question or answer is longer than {MAX_TEXT_CHARS} characters")


UNSEEN = (
    "You haven't seen what this asks, so you can't answer it. The owner answers on the console "
    "or phone."
)


async def handle(ctx: OpContext, args: dict[str, Any]) -> dict[str, Any]:
    """Pass the answers (or the skip) to the waiting question; say whether one was waiting."""
    origin, _ = take_origin(args)
    _mark_asker(ctx, ctx.manager.questions.agent_of(args["id"]), origin)
    is_answered = ctx.manager.questions.answer(
        args["id"], args.get("answers"), args.get("skipped", False)
    )
    return {"id": args["id"], "answered": is_answered}


def _mark_asker(ctx: OpContext, asker: str | None, origin: Any) -> None:
    """Refuse an answer to a question the sender was never shown, else mark the asker as for
    a send. Nothing for a question that has ended."""
    # Imported here: op specs load in the client too, which never imports the daemon.
    from claude_sessions.daemon.room_text import is_hidden_from, refuse_to_main
    from claude_sessions.daemon.session import SessionError

    if asker is None:
        return
    sessions = ctx.manager.by_id()
    if origin.sender is not None and is_hidden_from(sessions, origin.sender, asker):
        raise SessionError(UNSEEN)
    refuse_to_main(sessions, origin.sender, asker)
    ctx.manager.set_room_mark(asker, ctx.manager.incoming_mark(origin))


OP = OpSpec(
    "answer_question",
    (
        ArgSpec("id", str, max_chars=QUESTION_ID_MAX_CHARS, check=check_question_id),
        ArgSpec("answers", dict, is_required=False, check=check_answers),
        ArgSpec("skipped", bool, is_required=False),
        *ORIGIN_ARGS,
    ),
    handle,
)
