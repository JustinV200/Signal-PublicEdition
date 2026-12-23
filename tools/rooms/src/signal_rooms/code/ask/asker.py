"""The asking side: send a question to a member's daemon and fetch the answer.

Part of code/ask. The peer isn't trusted: its reply's shape is checked exactly, its text is
cleaned and capped again, and of its refusal words only known ones are repeated.
"""

import secrets
from typing import Any

from signal_rooms.checks import CheckError, bool_field, check_object, nullable, one_of
from signal_rooms.code.ask import model
from signal_rooms.code.ask.clean import clean_answer
from signal_rooms.code.ask.model import AskError
from signal_rooms.sidecar import SidecarError
from signal_rooms.sync import PeerKind, SyncEngine
from signal_rooms.wire import FrameError, encode_request, parse_reply

RPC_TIMEOUT_MS = 10_000
# What a refusal from their side may say; any other wording is peer text we don't repeat.
KNOWN_REFUSALS = frozenset(
    {
        model.TOO_MANY,
        "not allowed in this mode",
        "no content in this room now",
        "not a member of this room",
        "unknown room",
        "unknown method",
        "not supported here",
    }
)


def _is_text(value: object) -> str | None:
    return None if isinstance(value, str) else "must be text"


_RESULT_REPLY = {
    "state": one_of(*model.STATES),
    "text": _is_text,
    "error": nullable(_is_text),
    "truncated": bool_field(),
}


def _node_of(engine: SyncEngine, room_id: str, member: str) -> str:
    """The online node of a current member who isn't us."""
    room = engine.rooms.get(room_id)
    if room is None:
        raise AskError("That room isn't open.")
    node = next(
        (p.node for p in room.peers.values() if p.kind is PeerKind.MEMBER and p.key == member),
        None,
    )
    if node is None or node == engine.own_node:
        raise AskError("That isn't another member of the room.")
    if engine.ticker.is_offline(node):
        raise AskError("They're offline.")
    return node


def _call(
    engine: SyncEngine, room_id: str, member: str, method: str, args: dict[str, Any]
) -> dict[str, Any]:
    """One rpc to the member; the `result` object."""
    node = _node_of(engine, room_id, member)
    link = engine.link()
    if link is None:
        raise AskError("The connection service isn't running.")
    try:
        frame = encode_request("rpc", room_id, {"method": method, "args": args})
        raw = link.send(node, frame, timeout_ms=RPC_TIMEOUT_MS)
        reply = parse_reply(raw["frame"], "rpc")
    except (SidecarError, FrameError, ValueError) as error:
        raise AskError(f"Couldn't reach them: {error}") from error
    if not reply.ok or reply.body is None:
        why = f"They said no: {reply.error}" if reply.error in KNOWN_REFUSALS else "They refused."
        raise AskError(why)
    return reply.body["result"]


def send_question(
    engine: SyncEngine, room: str, member: str, question: str, repo: str | None
) -> str:
    """Ask `member`'s agent; returns the ask id to fetch the answer with.

    Raises:
        AskError: a bad question, an unreachable member or their refusal (in words).
    """
    problem = model.question_problem(question)
    if problem:
        raise AskError(problem)
    ask_id = secrets.token_hex(model.ASK_ID_CHARS // 2)
    args = {"ask": ask_id, "question": question, "repo": repo}
    _call(engine, room, member, model.START_METHOD, args)
    return ask_id


def fetch_answer(engine: SyncEngine, room: str, member: str, ask_id: str) -> dict[str, Any]:
    """{"state", "text", "error", "truncated"} of our question, cleaned.

    Raises:
        AskError: they couldn't be reached, refused, or answered with the wrong shape.
    """
    reply = _call(engine, room, member, model.RESULT_METHOD, {"ask": ask_id})
    try:
        data = check_object(reply, _RESULT_REPLY)
    except CheckError as error:
        raise AskError("Their answer had the wrong shape.") from error
    text, cut = clean_answer(data["text"])
    error_text = data["error"]
    if error_text is not None:
        error_text = clean_answer(error_text)[0][: model.MAX_ERROR_CHARS]
    return {**data, "text": text, "error": error_text, "truncated": data["truncated"] or cut}
