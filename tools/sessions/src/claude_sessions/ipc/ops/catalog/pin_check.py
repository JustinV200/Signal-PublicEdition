"""pin_check: start or stop checking an abliterated model's file, or read the pin found.

Read only: the console writes the settings file once the owner approves.
"""

from typing import Any

from claude_sessions.ipc.ops.spec import ArgSpec, OpContext, OpSpec
from claude_sessions.ipc.protocol import ProtocolError
from claude_sessions.models import MAX_MODEL_CHARS, ModelRefused, Source, parse_ref, read_inputs

ACTIONS = ("start", "stop", "result")
NOT_LOCAL_WORDS = "Only a local model's file is pinned."


def _is_action(value: str) -> None:
    if value not in ACTIONS:
        raise ProtocolError(f"action must be one of: {', '.join(ACTIONS)}")


async def handle(ctx: OpContext, args: dict[str, Any]) -> Any:
    """{"state": ...} after start or stop; {"entry": pin or None} for result.

    Raises:
        ModelRefused: Not a local model, or the server's list can't be read.
    """
    # Imported here: they load the model server's code, which every op module's loader skips.
    from claude_sessions.agents.local import EndpointDown, list_local
    from claude_sessions.models.pins import checks

    ref = parse_ref(args["model"])
    if ref.source is not Source.LOCAL or ref.model is None:
        raise ModelRefused(NOT_LOCAL_WORDS)
    if args["action"] == "result":
        return {"entry": checks.entry(ref.stored)}
    if args["action"] == "stop":
        checks.stop(ref.stored)
    else:
        choices = read_inputs().choices
        try:
            listed = await list_local(choices.local.base_url)
        except EndpointDown as error:
            raise ModelRefused(str(error)) from error
        checks.start(ref, choices, [model.id for model in listed])
    pin = read_inputs().choices.abliterated.pins.get(ref.stored)
    return checks.state(ref.stored, pin)


OP = OpSpec(
    "pin_check",
    (
        ArgSpec("model", str, max_chars=MAX_MODEL_CHARS),
        ArgSpec("action", str, check=_is_action),
    ),
    handle,
)
