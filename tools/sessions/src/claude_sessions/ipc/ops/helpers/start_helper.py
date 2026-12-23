"""start_helper: a builder or reviewer for the calling manager (daemon.helpers)."""

from typing import Any, get_args

from claude_sessions.ipc.ops.agent_args import MODEL
from claude_sessions.ipc.ops.agent_pick import PREFER, SIZE
from claude_sessions.ipc.ops.args import PROMPT
from claude_sessions.ipc.ops.spec import ArgSpec, OpContext, OpSpec
from claude_sessions.ipc.ops.text_origin import ORIGIN_ARGS, take_origin
from claude_sessions.ipc.protocol import ProtocolError
from claude_sessions.models import MAX_MODEL_CHARS
from claude_sessions.models.picks import Job


def _check_job(value: str) -> None:
    jobs = tuple(job for job in get_args(Job) if job != "orchestration")
    if value not in jobs:
        raise ProtocolError(f"job must be one of: {', '.join(jobs)}")


JOB = ArgSpec("job", str, check=_check_job)
BUILDER_MODEL = ArgSpec("builder_model", str, is_required=False, max_chars=MAX_MODEL_CHARS)


async def handle(ctx: OpContext, args: dict[str, Any]) -> Any:
    """Return the helper's status; its result reaches the caller later as a message."""
    # Imported here: clients load op specs without the daemon's code.
    from claude_sessions.daemon.helpers import HelperAsk, start_helper

    origin, args = take_origin(args)
    given = {key: value for key, value in args.items() if value}
    mark = ctx.manager.incoming_mark(origin, is_new=True)
    return await start_helper(ctx.manager, origin.sender, HelperAsk(**given), mark)


OP = OpSpec("start_helper", (JOB, PROMPT, SIZE, MODEL, PREFER, BUILDER_MODEL, *ORIGIN_ARGS), handle)
