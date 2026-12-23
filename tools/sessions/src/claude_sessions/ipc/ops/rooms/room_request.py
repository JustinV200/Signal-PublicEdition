"""room_request: run another member's request as a room run; returns {agent_id, turn_id}.

The older shape of room_run_start: the daemon picks the id (both values are it), and the
call waits until the run has launched or been refused.
"""

import asyncio
import uuid
from typing import Any

from claude_sessions.ipc.ops.agent_args import MODEL
from claude_sessions.ipc.ops.room_args import (
    FROM_MEMBER,
    FULL_AUTO,
    OPTIONAL_FOLDER,
    PICKS,
    READ_ONLY,
    ROOM,
    TEXT,
    request_mode,
)
from claude_sessions.ipc.ops.room_run_args import run_spec
from claude_sessions.ipc.ops.spec import OpContext, OpSpec
from claude_sessions.ipc.protocol import ProtocolError

# Under the client's 30 s reply limit, so a slow usage check is answered, not abandoned.
SETTLE_S = 25.0
SLOW_WORDS = "couldn't start the request in time; try again"


async def handle(ctx: OpContext, args: dict[str, Any]) -> Any:
    """Start the request's run, limited to the picks, to room full auto or to read-only.

    Raises:
        SessionError: Bad arguments, the lane is full, the usage guard says pause, or it
            didn't launch.
    """
    # Imported here: op specs load in the client too, which never imports the daemon.
    from claude_sessions.daemon.rooms import MAX_RUN_S, room_runs
    from claude_sessions.daemon.session import SessionError

    run = uuid.uuid4().hex
    try:
        lane = "read_only" if request_mode(args) == "read_only" else "request"
        start = {key: value for key, value in args.items() if key != "read_only"}
        spec = run_spec({**start, "run": run, "lane": lane, "max_s": MAX_RUN_S})
    except ProtocolError as error:
        # A refusal the caller sees, not an internal error (the server maps SessionError so).
        raise SessionError(str(error)) from error
    runs = room_runs(ctx.manager)
    runs.start(spec)
    try:
        async with asyncio.timeout(SETTLE_S):
            refusal = await runs.settled(run)
    except TimeoutError:
        await runs.stop(args["room"], run)  # The caller gets no id, so it must not run.
        raise SessionError(SLOW_WORDS) from None
    if refusal is not None:
        raise SessionError(refusal)
    return {"agent_id": run, "turn_id": run}


OP = OpSpec(
    "room_request",
    (ROOM, FROM_MEMBER, TEXT, PICKS, FULL_AUTO, READ_ONLY, OPTIONAL_FOLDER, MODEL),
    handle,
)
