"""ensure_main: main's status, starting main first when it isn't running (at most one exists).

Every chat send calls this (D12), and so does the console's Start button. With
no main it creates one. A main that isn't running (stopped, or crashed and given
up on by its keeper) is restarted from its handoff or transcript
(daemon.lifecycle), and the keeper's restart count is reset. d06a gives main
its role prompt and tool limits.
"""

from dataclasses import replace
from typing import Any

from claude_sessions.config import REPO_ROOT
from claude_sessions.ipc.ops.agent_args import MODEL, path_arg
from claude_sessions.ipc.ops.agent_request import AgentRequest
from claude_sessions.ipc.ops.args import PROMPT
from claude_sessions.ipc.ops.spec import OpContext, OpSpec
from claude_sessions.ipc.ops.text_origin import ORIGIN_ARGS, take_origin

MAIN_NAME = "main"
# Main's first turn when the caller has nothing to say yet; d06a's role prompt replaces it.
DEFAULT_FIRST_PROMPT = "You are main, Signal's orchestrator. Reply 'ready' and wait for requests."


async def handle(ctx: OpContext, args: dict[str, Any]) -> Any:
    """Return main, creating it in the Signal repo (or the given repo), or restarting it."""
    # Imported here: op specs load in the client too, which never imports the daemon.
    from claude_sessions.daemon import SessionError
    from claude_sessions.daemon.lifecycle import reset_main_restarts, restart_agent

    request = AgentRequest(
        repo=args.get("repo") or str(REPO_ROOT),
        prompt=args.get("prompt") or DEFAULT_FIRST_PROMPT,
        name=MAIN_NAME,
        model=args.get("model"),
    )
    origin, _ = take_origin(args)
    # Only a main created here takes it: one already there isn't given the prompt.
    request = replace(request, room_mark=ctx.manager.incoming_mark(origin))
    status = await ctx.manager.ensure_main(request)
    # Live includes a crashed CLI still being closed: the keeper restarts that one.
    session = ctx.manager.session(status["id"])
    if session.is_live or session.hold is not None:  # Switching models: left alone.
        return status
    reset_main_restarts()
    try:
        return await restart_agent(ctx.manager, status["id"])
    except SessionError:
        if not session.is_live:
            raise
        # The keeper restarted it while this restart waited: main is up either way.
        return ctx.manager.status(status["id"], 0)


OP = OpSpec(
    "ensure_main",
    (
        path_arg("repo", is_required=False),
        replace(PROMPT, is_required=False),
        MODEL,
        *ORIGIN_ARGS,
    ),
    handle,
)
