"""owner_start: a new manager without the room mark, started only after the owner's Allow.

The console's "New manager" form sends it. No MCP tool or CLI command does. It
returns at once (the window waits for minutes); poll owner_start_result.
"""

import re
from typing import Any

from claude_sessions.ipc.ops.agent_args import MODEL, NAME, path_arg
from claude_sessions.ipc.ops.args import PROMPT
from claude_sessions.ipc.ops.spec import ArgSpec, OpContext, OpSpec
from claude_sessions.ipc.protocol import ProtocolError

_REQUEST_ID = re.compile(r"[0-9a-f]{32}")
REQUEST_ID_CHARS = 32
DEFAULT_KIND = "code"
# kind -> the args create_manager takes for it.
_KINDS: dict[str, dict[str, Any]] = {
    "code": {"writes_code": True},
    "life": {"kind": "life"},
    "read": {},
}
_SKILL = (
    "That skill came from a room, so a manager that runs it can't use desktop control. "
    "Start it as an ordinary manager."
)


def check_request_id(value: str) -> None:
    """Refuse anything that isn't 32 lowercase hex characters.

    Raises:
        ProtocolError: value doesn't match.
    """
    if not _REQUEST_ID.fullmatch(value):
        raise ProtocolError("request must be 32 lowercase hex characters")


def check_kind(value: str) -> None:
    """Refuse a kind that isn't code, life or read.

    Raises:
        ProtocolError: value is something else.
    """
    if value not in _KINDS:
        raise ProtocolError(f"kind must be one of {', '.join(_KINDS)}")


REQUEST = ArgSpec("request", str, max_chars=REQUEST_ID_CHARS, check=check_request_id)


async def handle(ctx: OpContext, args: dict[str, Any]) -> Any:
    """Answer a repeated request, else open the window. No await: two copies can't both pass."""
    # Imported here: op specs load in the client too, which never imports the daemon.
    from claude_sessions.daemon.owner_start import (
        OwnerAsk,
        ask_digest,
        normalise,
        owner_start_text,
    )
    from claude_sessions.daemon.room_mark import room_of_prompt
    from claude_sessions.daemon.session import SessionError, refuse_unlaunchable
    from claude_sessions.ipc.ops.agents.create_manager import create
    from claude_sessions.repos import RepoNotFoundError, require_inside_roots

    starts = ctx.manager.owner_starts
    if starts is None:
        raise SessionError("owner starts aren't wired into this daemon")
    prompt = normalise(args["prompt"])
    asked = {**args, "prompt": prompt, "kind": args.get("kind", DEFAULT_KIND)}
    digest = ask_digest(args["repo"], prompt, args.get("name"), args.get("model"), asked["kind"])
    ask = OwnerAsk(args["request"], digest)
    records = [session.record for session in ctx.manager.all_sessions()]
    found = starts.repeat(ask, records)
    if found is not None:
        return found
    starts.refuse_if_busy()
    try:
        require_inside_roots(args["repo"], ctx.manager.repo_roots)
    except RepoNotFoundError as error:
        raise SessionError(str(error)) from error
    if room_of_prompt(prompt) is not None:
        raise SessionError(_SKILL)
    # The owner is never asked to allow a start that would then be refused.
    refuse_unlaunchable(ctx.manager.adapter, args.get("model"))
    text = owner_start_text(asked)
    create_args = {
        key: asked[key] for key in ("repo", "prompt", "name", "model") if key in asked
    } | _KINDS[asked["kind"]]
    return starts.begin(ask, text, lambda: create(ctx, create_args, None, ask.id))


OP = OpSpec(
    "owner_start",
    (
        REQUEST,
        path_arg("repo"),
        PROMPT,
        NAME,
        MODEL,
        ArgSpec("kind", str, is_required=False, max_chars=8, check=check_kind),
    ),
    handle,
)
