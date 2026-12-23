"""The two args that say where an op's text came from, and reading them.

A helper module beside the groups, so the registry doesn't take it for an op. They
only ever add a room mark, so any token holder may send them.
"""

from typing import TYPE_CHECKING, Any

from claude_sessions.ipc.ops.spec import ArgSpec

if TYPE_CHECKING:
    from claude_sessions.daemon.room_text import TextOrigin

# Its shape isn't checked here: any value must mark, and a refusal would only confuse.
ROOM_TEXT = ArgSpec("room_text", str, is_required=False, max_chars=200)
SENDER = ArgSpec("sender", str, is_required=False, max_chars=64)
ORIGIN_ARGS = (ROOM_TEXT, SENDER)


def take_origin(args: dict[str, Any]) -> tuple["TextOrigin", dict[str, Any]]:
    """The text's origin, and args without the two origin args.

    A prompt that starts with a room skill's /name is room text even when nobody says so.
    """
    # Imported here: op specs load in the client too, which never imports the daemon.
    from claude_sessions.daemon.room_mark import room_of_prompt
    from claude_sessions.daemon.room_text import TextOrigin

    room = args.get(ROOM_TEXT.name)
    if room is None and args.get("prompt"):
        room = room_of_prompt(args["prompt"])
    names = {arg.name for arg in ORIGIN_ARGS}
    rest = {key: value for key, value in args.items() if key not in names}
    return TextOrigin(room, args.get(SENDER.name)), rest
