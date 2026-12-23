"""A room run's arguments: what `room_run_*` takes, and which of them go with which lane.

A helper module beside the groups, so the registry doesn't take it for an op. run_spec
checks the arguments against each other and builds the daemon's RunSpec from them;
room_request (ops/rooms/) goes through it too, so both start runs the same way.
"""

from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

from claude_sessions.ipc.ops.room_args import FROM_MEMBER, REQUEST_TEXT_MAX_CHARS
from claude_sessions.ipc.ops.spec import ArgSpec
from claude_sessions.ipc.protocol import MAX_PROMPT_CHARS, ProtocolError
from claude_sessions.roles import (
    CHAT_ONLY,
    NO_AGENT_WORDS,
    READ_ONLY_AGENT,
    RUN_ID_PATTERN,
    SECURE,
    RoomPolicy,
)

if TYPE_CHECKING:
    from claude_sessions.daemon.rooms import RunSpec

RUN_ID_CHARS = 32
# Room for the header the daemon puts before a room agent's text.
TEXT_RESERVE_CHARS = 2000
# Per lane: what it must carry and what it may, beyond run, room, lane, text, max_s and model.
LANE_ARGS = {
    "own": (("mode", "folder"), ("picks", "full_auto")),
    "others": (("mode", "folder"), ("picks",)),
    "request": (("from_member",), ("picks", "full_auto")),
    "read_only": (("from_member", "folder"), ()),
}
_BY_LANE = ("mode", "folder", "picks", "full_auto", "from_member")
_REQUEST_LANES = ("request", "read_only")
# The lanes whose run answers a member who can be asked back.
_ASKING_LANES = ("own", "others")


def check_run_id(value: str) -> None:
    """Refuse a run id that isn't 32 lowercase hex characters."""
    if not RUN_ID_PATTERN.fullmatch(value):
        raise ProtocolError("a run id is 32 lowercase hex characters")


def check_lane(value: str) -> None:
    """Refuse an unknown lane."""
    if value not in LANE_ARGS:
        raise ProtocolError(f"lane must be one of {', '.join(LANE_ARGS)}")


RUN = ArgSpec("run", str, max_chars=RUN_ID_CHARS, check=check_run_id)
LANE = ArgSpec("lane", str, max_chars=RUN_ID_CHARS, check=check_lane)
RUN_TEXT = ArgSpec("text", str, max_chars=MAX_PROMPT_CHARS - TEXT_RESERVE_CHARS)
MAX_S = ArgSpec("max_s", int)
OPTIONAL_MEMBER = ArgSpec(
    "from_member", str, is_required=False, max_chars=FROM_MEMBER.max_chars, check=FROM_MEMBER.check
)


def run_spec(args: dict[str, Any]) -> "RunSpec":
    """The RunSpec of a start's arguments (each already checked on its own).

    Raises:
        ProtocolError: max_s out of range, an argument missing or not this lane's, or full
            auto where it isn't allowed.
    """
    from claude_sessions.daemon.rooms import MAX_RUN_S, MIN_RUN_S, RunSpec

    lane = args["lane"]
    if not MIN_RUN_S <= args["max_s"] <= MAX_RUN_S:
        raise ProtocolError(f"max_s must be from {MIN_RUN_S} to {MAX_RUN_S}")
    # A full_auto given as false counts as absent.
    given = {name for name in _BY_LANE if args.get(name) not in (None, False)}
    needed, optional = LANE_ARGS[lane]
    if missing := [name for name in needed if name not in given]:
        raise ProtocolError(f"lane {lane} needs {', '.join(missing)}")
    if extra := sorted(given - {*needed, *optional}):
        raise ProtocolError(f"lane {lane} doesn't take {', '.join(extra)}")
    if lane in _REQUEST_LANES and len(args["text"]) > REQUEST_TEXT_MAX_CHARS:
        raise ProtocolError(f"'text' is longer than {REQUEST_TEXT_MAX_CHARS} characters")
    return RunSpec(
        args["run"],
        lane,
        replace(_policy(args, lane, given), may_ask=lane in _ASKING_LANES),
        args["text"],
        args.get("model"),
        args["max_s"],
        args.get("from_member"),
    )


def _policy(args: dict[str, Any], lane: str, given: set[str]) -> RoomPolicy:
    """What the run may call. A named folder is resolved: it is the confinement root."""
    room, picks = args["room"], tuple(args.get("picks") or ())
    full_auto = "full_auto" in given
    folder = str(Path(args["folder"]).resolve()) if "folder" in given else ""
    if lane == "read_only":
        return RoomPolicy(room, READ_ONLY_AGENT, (), folder)
    if lane == "request":
        if len(given & {"picks", "full_auto"}) != 1:
            raise ProtocolError("lane request needs exactly one of picks, full_auto")
        return RoomPolicy(room, SECURE, picks, "", full_auto=full_auto)
    mode = args["mode"]
    if mode == CHAT_ONLY:
        raise ProtocolError(NO_AGENT_WORDS)
    if full_auto and mode == READ_ONLY_AGENT:
        raise ProtocolError("room full auto needs Secure or Full trust mode")
    return RoomPolicy(room, mode, picks, folder, full_auto=full_auto)
