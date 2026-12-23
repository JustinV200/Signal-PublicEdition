"""The framed request main gets for a skill or prompt command (plan D7).

The console never sends `/name` raw: the CLI would run it inside main. The frame
names the skill, the bound source path (the one the owner picked), whether the
name is unique across every source and command, and the arguments, so a manager
can run `/name` when it is unique and read that path's SKILL.md when it is not
(the manager prompt's rule). Main hands the frame on unchanged.
"""

import json

from signal_console.agents.messages import ConsoleRequest, chat_request

FRAME_INTRO = (
    "Framed {kind} request. Hand it to a manager unchanged, word for word; "
    "do not run it as a slash command yourself."
)


def framed_request(
    name: str, args: str, source_path: str | None, is_unique: bool, via: str | None = None
) -> ConsoleRequest:
    """The request that carries one skill or prompt command to main.

    Args:
        name: The skill or command name, without its slash.
        args: What the owner typed after it ("" for none).
        source_path: The picked skill's folder, or None for the agent's own command
            (framed as a command, with no source line).
        is_unique: True when no other source or command has this name.
        via: PHONE_VIA when it came through the phone door.

    Returns:
        A ConsoleRequest showing `/name args` to the owner and sending the frame.

    Raises:
        RequestError: The frame is longer than a chat message may be.
    """
    # A skill has a bound file; the agent's own command has none and is framed as a command.
    kind = "skill" if source_path else "command"
    # Free text goes in as one JSON string each, so no typed line can pass for a field.
    lines = [FRAME_INTRO.format(kind=kind), f"{kind}: {name}"]
    if source_path:
        lines.append(f"source: {json.dumps(source_path)}")
    lines += [f"unique: {'yes' if is_unique else 'no'}", f"arguments: {json.dumps(args)}"]
    frame = "\n".join(lines)
    sent = chat_request(frame, via)
    shown = f"/{name} {args}".strip()
    return ConsoleRequest(shown, sent.orchestrator_text, via)
