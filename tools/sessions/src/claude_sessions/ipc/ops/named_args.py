"""What the ops on the owner's named managers share: the name, who may ask, and refusals with
a code. A helper module beside the groups, so the registry doesn't take it for an op.

An error reply carries only text, so a refusal the caller must tell from the others is an
ordinary reply instead: {"refused": "<code>", "error": "<why>"}.
"""

from collections.abc import Callable
from typing import Any

from claude_sessions.ipc.ops.spec import ArgSpec
from claude_sessions.ipc.ops.text_origin import SENDER
from claude_sessions.ipc.protocol import MAX_NAME_CHARS

NAME = ArgSpec("name", str, max_chars=MAX_NAME_CHARS)
_OWNER_ONLY = "Only the owner can {} a named manager from here."


async def owner_reply(args: dict[str, Any], verb: str, work: Callable[[], Any]) -> Any:
    """The result of `work`, for the owner alone.

    Args:
        args: The request's; one that names a sender is an agent's.
        verb: What was asked, for the refusal.
        work: Makes the coroutine to await. Not called for an agent.

    Returns:
        work's result, or {"refused", "error"} (codes: daemon.named.NamedRefused).

    Raises:
        SessionError: An agent asked, or any other refusal.
    """
    # Imported here: op specs load in the client too, which never imports the daemon.
    from claude_sessions.daemon.named import NamedRefused
    from claude_sessions.daemon.session import SessionError

    if args.get(SENDER.name) is not None:
        raise SessionError(_OWNER_ONLY.format(verb))
    try:
        return await work()
    except NamedRefused as refused:
        return {"refused": refused.code, "error": str(refused)}
