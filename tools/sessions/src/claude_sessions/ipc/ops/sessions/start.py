"""start: a new managed session in a repo, with an optional model and permission mode.

The permission mode is checked here on both ends (client before sending,
daemon on receipt): bypassPermissions and other prompt-skipping modes are
always refused.
"""

from typing import Any

from claude_sessions.approvals import DEFAULT_PERMISSION_MODE, validate_permission_mode
from claude_sessions.ipc.ops.agent_args import MODEL
from claude_sessions.ipc.ops.agent_request import AgentRequest
from claude_sessions.ipc.ops.args import PROMPT
from claude_sessions.ipc.ops.spec import ArgSpec, OpContext, OpSpec
from claude_sessions.ipc.ops.text_origin import ORIGIN_ARGS, take_origin
from claude_sessions.ipc.protocol import MAX_NAME_CHARS, MAX_PATH_CHARS


async def handle(ctx: OpContext, args: dict[str, Any]) -> Any:
    """Start the session; the manager connects it in the background."""
    mode = args.get("permission_mode", DEFAULT_PERMISSION_MODE)
    origin, _ = take_origin(args)
    request = AgentRequest(
        args["repo"],
        args["prompt"],
        model=args.get("model"),
        permission_mode=mode,
        room_mark=ctx.manager.incoming_mark(origin, is_new=True),
    )
    return await ctx.manager.create_manager(request)


OP = OpSpec(
    "start",
    (
        ArgSpec("repo", str, max_chars=MAX_PATH_CHARS),
        PROMPT,
        MODEL,
        ArgSpec(
            "permission_mode",
            str,
            is_required=False,
            max_chars=MAX_NAME_CHARS,
            check=validate_permission_mode,
        ),
        *ORIGIN_ARGS,
    ),
    handle,
)
