"""ping: proves the daemon is up and says which process and version answered."""

import os
from typing import Any

from claude_sessions import __version__
from claude_sessions.ipc.ops.spec import OpContext, OpSpec


async def handle(ctx: OpContext, args: dict[str, Any]) -> dict[str, Any]:
    """Return the daemon's pid and package version."""
    return {"pid": os.getpid(), "version": __version__}


OP = OpSpec("ping", (), handle)
