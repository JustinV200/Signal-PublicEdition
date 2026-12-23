"""The two rpc methods a member's daemon answers: `ask_start` and `ask_result`.

Part of code/ask. They run on the inbox thread under the room's lock: check the shape, ask the
service (which reads the linked repos before it hands an answer out), return. The router has already
checked membership, the mode on both sides and that content is open. The asker's key comes from the
link, never from the args.
"""

import time
from typing import Any

from signal_rooms.checks import check_object, hex_field, nullable
from signal_rooms.code.ask.model import (
    ASK_ID_CHARS,
    ASK_MODE,
    REPO_ID_CHARS,
    RESULT_METHOD,
    START_METHOD,
    Ask,
    Refused,
    question_problem,
)
from signal_rooms.code.ask.service import AskService
from signal_rooms.sync import Sender, SyncEngine

_ID = hex_field(ASK_ID_CHARS)
_START_ARGS = {"ask": _ID, "question": question_problem, "repo": nullable(hex_field(REPO_ID_CHARS))}


def register_ask_rpc(engine: SyncEngine, service: AskService) -> None:
    """Answer `ask_start` and `ask_result` (Secure or higher on both sides).

    Raises:
        ValueError: one of them is already registered.
    """

    def start(args: dict[str, Any], sender: Sender) -> dict[str, Any]:
        data = check_object(args, _START_ARGS)
        assert sender.room_id is not None and sender.key is not None
        ask = Ask(
            sender.room_id,
            sender.key,
            data["ask"],
            data["question"],
            data["repo"],
            int(time.time()),
        )
        try:
            return {"state": service.offer(ask)}
        except Refused as error:
            raise ValueError(str(error)) from error

    def result(args: dict[str, Any], sender: Sender) -> dict[str, Any]:
        data = check_object(args, {"ask": _ID})
        assert sender.room_id is not None and sender.key is not None
        return service.result(sender.room_id, sender.key, data["ask"]).to_json()

    engine.register_rpc(START_METHOD, start, min_mode=ASK_MODE)
    engine.register_rpc(RESULT_METHOD, result, min_mode=ASK_MODE)
