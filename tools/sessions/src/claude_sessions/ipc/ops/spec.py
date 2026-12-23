"""The shapes every daemon op file fills in: ArgSpec, OpSpec and the OpContext a handler gets.

Each op module under ipc/ops/<group>/ defines one module-level `OP = OpSpec(...)`.
The protocol validates requests against the arg specs and the daemon's
dispatch runs the handler. Nothing here imports the daemon at runtime, so the
client (CLI, MCP server) can load every spec without the daemon's code.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from claude_sessions.approvals import ApprovalRouter
    from claude_sessions.daemon.manager import SessionManager


@dataclass(frozen=True)
class ArgSpec:
    """One argument an op accepts.

    Attributes:
        name: The key in the request's "args".
        kind: The JSON type it must have (str or int; bool never counts as int).
        is_required: Whether the request must carry it.
        max_chars: Length cap for strings, or None.
        check: Extra value rule run after the type and size checks; raises to refuse.
    """

    name: str
    kind: type
    is_required: bool = True
    max_chars: int | None = None
    check: Callable[[Any], object] | None = None


@dataclass(frozen=True)
class OpContext:
    """What a handler may act on.

    Attributes:
        manager: The daemon's sessions.
        on_shutdown: Asks the daemon to exit (only the shutdown op calls it).
        approvals: The daemon's approval routing and full-auto switch (the
            approvals ops), or None in a daemon built without them (tests).
    """

    manager: "SessionManager"
    on_shutdown: Callable[[], None]
    approvals: "ApprovalRouter | None" = None


Handler = Callable[[OpContext, dict[str, Any]], Awaitable[Any]]


@dataclass(frozen=True)
class OpSpec:
    """One daemon op: its wire name, its arguments and the coroutine that runs it.

    Attributes:
        name: The "op" value clients send.
        args: Every argument it accepts; anything else is refused.
        handler: Runs a validated request and returns JSON-ready data.
    """

    name: str
    args: tuple[ArgSpec, ...]
    handler: Handler
