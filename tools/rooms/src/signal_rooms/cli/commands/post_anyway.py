"""`rooms post-anyway <room id>`: let a restored room post before it has caught up with everyone.

A restored room stays quiet until it has caught up with every member (store/restore_hold.py). A
member who never comes back would keep it quiet for good, so the user can release it here, after
at least one member has been caught up with. Only a person at a terminal can: it risks clashing
numbers. It reads the room's files and writes the hold file; the daemon reads that at every post.
"""

import argparse
import sys
from pathlib import Path

from signal_rooms.cli.common import CommandError
from signal_rooms.identity import public_keys
from signal_rooms.membership.join import names_from_log, room_name
from signal_rooms.paths import state_dir
from signal_rooms.store import RestoreHold, StoreError, get_room
from signal_rooms.sync import OpenRoom

ERRORS = (StoreError,)
SHORT_KEY_CHARS = 8  # for a member whose log entries give no name


def register(commands: argparse._SubParsersAction) -> None:
    """Add `post-anyway` to the CLI."""
    parser = commands.add_parser("post-anyway", help="post in a restored room without everyone")
    parser.add_argument("room_id")
    parser.set_defaults(handler=_post_anyway)


def _post_anyway(args: argparse.Namespace) -> int:
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        raise CommandError("run this yourself in a terminal")
    directory = state_dir()
    hold = RestoreHold(directory)
    hold.check()  # a broken file holds everything and can't be released: say so
    room = _open(directory, args.room_id, hold)
    if not room.is_held():
        print("This room isn't held: you can post in it.")
        return 0
    seen = hold.seen(room.room_id)
    if not seen:
        raise CommandError(
            "first it has to catch up with at least one member who is online; "
            "post-anyway works only after that"
        )
    names = names_from_log(room)
    print("Not caught up with:")
    for key in sorted(room.other_members() - seen):
        print(f"  {names.get(key) or key[:SHORT_KEY_CHARS]}")
    print(
        "If they hold items of yours that nobody else does, your next ones could clash with them."
    )
    name = room_name(room)
    if input(f"Type the room's name ({name}) to post anyway: ").strip() != name:
        raise CommandError("that isn't the room's name; it stays held")
    hold.release(room.room_id)
    print("Released. You can post in this room again.")
    return 0


def _open(directory: Path, room_id: str, hold: RestoreHold) -> OpenRoom:
    """The room loaded from its folder, for reading.

    Raises:
        CommandError: no such room.
        StoreError: the rooms index can't be read.
    """
    entry = get_room(directory, room_id)
    if entry is None:
        raise CommandError("no such room")
    room = OpenRoom(entry, public_keys(directory)[0], hold)
    room.load()
    return room
