"""`backup sources`: what gets backed up, for people and (as JSON) for fleet."""

import argparse
import json
import sys
from dataclasses import asdict

from signal_backup.config import load_settings
from signal_backup.parts.known import REENTER, find_parts
from signal_backup.parts.lean import left_out_lines
from signal_backup.parts.pc import pc_id
from signal_backup.paths import BackupPaths


def register(commands: argparse._SubParsersAction) -> None:
    """Add `sources` to the parser."""
    parser = commands.add_parser("sources", help="list what gets backed up")
    parser.add_argument("--json", action="store_true", help="the version 1 JSON")
    parser.set_defaults(run=_sources)


def sources_document(paths: BackupPaths) -> dict:
    """The version 1 contract: fields are added, never changed.

    Raises:
        BackupError: Bad settings, or no machine id.
    """
    parts = find_parts(paths, load_settings(paths))
    return {
        "v": 1,
        "platform": sys.platform,
        "pc_id": pc_id(paths.home),
        "parts": [
            {**asdict(part), "path": str(part.path), "exclude": [str(p) for p in part.exclude]}
            for part in parts
        ],
        "reenter": [asdict(entry) for entry in REENTER],
    }


def _sources(paths: BackupPaths, args: argparse.Namespace) -> int:
    document = sources_document(paths)
    if args.json:
        print(json.dumps(document))
        return 0
    for part in document["parts"]:
        missing = "" if part["exists"] else "  (not there)"
        print(f"{part['id']:<24} {part['kind']:<5} {part['path']}{missing}")
    print("\n".join(left_out_lines(paths.left_out_file)))
    print("Folders outside these parts aren't looked at.")
    return 0
