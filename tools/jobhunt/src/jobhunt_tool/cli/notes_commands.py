"""`jobhunt notes add|remove|list`: each prints the active notes as one JSON line."""

import json
from argparse import Namespace
from datetime import datetime

from jobhunt_tool import paths
from jobhunt_tool.cli.show import note_dicts
from jobhunt_tool.notes import add_note, read_notes, remove_note


def _print_notes() -> int:
    notes, unreadable = read_notes(paths.NOTES_PATH)
    print(json.dumps({"notes": note_dicts(notes), "notes_unreadable": unreadable}))
    return 0


def notes_command(args: Namespace) -> int:
    """Run the notes subcommand. Raises NotesError when a note is refused."""
    if args.notes_action == "add":
        add_note(
            args.text,
            args.file,
            datetime.now(),
            path=paths.NOTES_PATH,
            attach_dir=paths.ATTACH_DIR,
        )
    elif args.notes_action == "remove":
        remove_note(args.id, datetime.now(), path=paths.NOTES_PATH)
    return _print_notes()
