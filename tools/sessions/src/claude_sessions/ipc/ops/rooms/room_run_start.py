"""room_run_start: start a run under an id the caller chose; returns {state, text, error}."""

from typing import Any

from claude_sessions.ipc.ops.agent_args import MODEL
from claude_sessions.ipc.ops.room_args import FULL_AUTO, MODE, OPTIONAL_FOLDER, PICKS, ROOM
from claude_sessions.ipc.ops.room_run_args import (
    LANE,
    MAX_S,
    OPTIONAL_MEMBER,
    RUN,
    RUN_TEXT,
    run_spec,
)
from claude_sessions.ipc.ops.spec import OpContext, OpSpec
from claude_sessions.ipc.protocol import ProtocolError


async def handle(ctx: OpContext, args: dict[str, Any]) -> Any:
    """Reserve the id and return at once; a known id returns its state and starts nothing."""
    # Imported here: op specs load in the client too, which never imports the daemon.
    from claude_sessions.daemon.rooms import room_runs
    from claude_sessions.daemon.session import SessionError

    try:
        spec = run_spec(args)
    except ProtocolError as error:
        # A refusal the caller sees, not an internal error (the server maps SessionError so).
        raise SessionError(str(error)) from error
    return room_runs(ctx.manager).start(spec)


OP = OpSpec(
    "room_run_start",
    (
        RUN,
        ROOM,
        LANE,
        RUN_TEXT,
        MAX_S,
        MODEL,
        MODE,
        OPTIONAL_FOLDER,
        PICKS,
        FULL_AUTO,
        OPTIONAL_MEMBER,
    ),
    handle,
)
