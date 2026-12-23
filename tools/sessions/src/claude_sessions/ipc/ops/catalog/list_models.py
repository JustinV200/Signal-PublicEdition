"""list_models: every source and the models it offers (read only)."""

from typing import Any

from claude_sessions.ipc.ops.spec import ArgSpec, OpContext, OpSpec
from claude_sessions.models import read_inputs
from claude_sessions.models.catalog import catalog, check_address

MAX_URL_CHARS = 200


async def handle(ctx: OpContext, args: dict[str, Any]) -> Any:
    """Return {"sources": [...]}; see models.catalog. A broken local server is its "problem".

    With check_url, only that address is asked and the reply is {"check": {...}}.
    """
    if "check_url" in args:
        return await check_address(args["check_url"])
    return await catalog(read_inputs(), ctx.manager.adapter, is_fresh=args.get("fresh", False))


OP = OpSpec(
    "list_models",
    (
        ArgSpec("fresh", bool, is_required=False),
        ArgSpec("check_url", str, is_required=False, max_chars=MAX_URL_CHARS),
    ),
    handle,
)
