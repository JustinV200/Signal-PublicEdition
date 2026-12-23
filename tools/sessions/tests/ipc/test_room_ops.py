"""The room ops refuse bad arguments before the daemon acts on them."""

from pathlib import Path
from typing import Any

import pytest

from claude_sessions.ipc.ops.room_args import request_mode
from claude_sessions.ipc.ops.room_run_args import run_spec
from claude_sessions.ipc.protocol import ProtocolError, validate_request

ROOM, MEMBER, RUN = "ab" * 32, "cd" * 32, "0f" * 16


def _start(base: Path, lane: str, **changes: Any) -> dict[str, Any]:
    """A good start of this lane, with changes; a change to None drops the argument."""
    by_lane = {
        "own": {"mode": "secure", "folder": str(base)},
        "others": {"mode": "secure", "folder": str(base), "picks": ["Read"]},
        "request": {"from_member": MEMBER, "picks": ["Read"]},
        "read_only": {"from_member": MEMBER, "folder": str(base)},
    }
    args = {"run": RUN, "room": ROOM, "lane": lane, "text": "hi", "max_s": 600}
    args |= by_lane.get(lane, {}) | changes
    return {key: value for key, value in args.items() if value is not None}


@pytest.mark.parametrize(
    ("lane", "changes", "is_good"),
    [
        ("own", {}, True),
        ("own", {"full_auto": True, "picks": ["Read"], "model": "haiku"}, True),
        ("others", {"full_auto": False}, True),
        ("others", {"full_auto": True}, False),
        ("own", {"full_auto": True, "mode": "read_only_agent"}, False),
        ("own", {"mode": "chat_only"}, False),
        ("own", {"mode": "root"}, False),
        ("own", {"mode": None}, False),
        ("own", {"folder": None}, False),
        ("own", {"folder": "relative/path"}, False),
        ("own", {"from_member": MEMBER}, False),
        ("request", {}, True),
        ("request", {"picks": None, "full_auto": True}, True),
        ("request", {"full_auto": True}, False),  # Both.
        ("request", {"picks": None}, False),  # Neither.
        ("request", {"mode": "secure"}, False),
        ("request", {"folder": "{folder}"}, False),
        ("request", {"from_member": None}, False),
        ("request", {"text": "x" * 32_001}, False),
        ("read_only", {}, True),
        ("read_only", {"picks": []}, False),
        ("read_only", {"folder": None}, False),
        ("own", {"run": "0F" * 16}, False),
        ("own", {"run": "../x"}, False),
        ("own", {"room": "AB" * 32}, False),
        ("main", {}, False),
        ("own", {"max_s": 59}, False),
        ("own", {"max_s": 1801}, False),
        ("own", {"max_s": True}, False),
        ("own", {"text": ""}, False),
        ("own", {"picks": ["Read"] * 65}, False),
        ("own", {"extra": 1}, False),
    ],
)
def test_run_start_arguments(
    tmp_path: Path, lane: str, changes: dict[str, Any], is_good: bool
) -> None:
    changes = {k: str(tmp_path) if v == "{folder}" else v for k, v in changes.items()}

    def check() -> None:
        run_spec(validate_request("room_run_start", _start(tmp_path, lane, **changes)).args)

    if is_good:
        check()
    else:
        with pytest.raises(ProtocolError):
            check()


@pytest.mark.parametrize("op", ["room_run_result", "room_run_stop"])
def test_result_and_stop_check_the_id_and_the_room(op: str) -> None:
    validate_request(op, {"run": RUN, "room": ROOM})
    for args in ({"run": "x", "room": ROOM}, {"run": RUN, "room": "x"}, {"run": RUN}):
        with pytest.raises(ProtocolError):
            validate_request(op, args)


@pytest.mark.parametrize(
    ("args", "mode"),
    [
        ({"picks": []}, "picks"),
        ({"full_auto": True}, "full_auto"),
        ({"full_auto": False, "read_only": True, "folder": "/f"}, "read_only"),
        # Both, neither, a folder with picks or full auto, read-only without one: all refused.
        ({"picks": [], "full_auto": True}, None),
        ({}, None),
        ({"full_auto": False}, None),
        ({"read_only": True}, None),
        ({"picks": [], "folder": "/f"}, None),
        ({"full_auto": True, "folder": "/f"}, None),
    ],
)
def test_request_needs_exactly_one_mode(args: dict[str, object], mode: str | None) -> None:
    if mode is None:
        with pytest.raises(ProtocolError):
            request_mode(args)
    else:
        assert request_mode(args) == mode


QUESTION = {"question": "?", "header": "", "options": ["a", "b"], "multi": False}
QUESTION |= {"recommended": None}
ANSWER = {"room": ROOM, "run": RUN, "question": "q-0123abcd", "answers": {"1": "a"}}
ASKED = {"key": MEMBER, "room": ROOM, "room_name": "Den", "ask": MEMBER, "asker_id": "AB"}
ASKED |= {"asker_key": MEMBER, "questions": [QUESTION]}


@pytest.mark.parametrize(
    ("op", "args"),
    [
        ("room_run_answer", ANSWER | {"question": "q-1"}),
        ("room_run_answer", ANSWER | {"answers": {}}),
        ("room_run_answer", ANSWER | {"answers": {"9": "a"}}),
        ("room_run_answer", ANSWER | {"answers": {"1": "x" * 501}}),
        ("room_run_question", ASKED | {"key": "x"}),
        ("room_run_question", ASKED | {"questions": []}),
        ("room_run_question", ASKED | {"questions": [QUESTION] * 5}),
        ("room_run_question", ASKED | {"questions": [QUESTION | {"options": ["a"]}]}),
        ("room_run_question", ASKED | {"questions": [QUESTION | {"recommended": 2}]}),
        ("room_run_question", ASKED | {"questions": [QUESTION | {"extra": 1}]}),
        ("room_run_cost", {"room": "x"}),
    ],
)
def test_question_and_cost_arguments(op: str, args: dict[str, object]) -> None:
    validate_request("room_run_answer", ANSWER)
    validate_request("room_run_question", ASKED)
    with pytest.raises(ProtocolError):
        validate_request(op, args)
