"""The code commands: `rooms code list|link|unlink|rules`, a room's linked repos.

Each sends one request to the daemon and prints its JSON reply. `link` and `rules` widen what
may leave the machine, so the daemon takes them from the console only (the CLI gets its
"this needs the Signal console" refusal unless the test-signing gate is on).
"""

import argparse
from pathlib import Path
from typing import Any

from signal_rooms.cli.common import print_json
from signal_rooms.daemon import DaemonClient
from signal_rooms.paths import state_dir


def register(commands: argparse._SubParsersAction) -> None:
    """Add `rooms code ...` to the CLI."""
    code = commands.add_parser("code", help="a room's linked repos and sharing rules")
    sub = code.add_subparsers(dest="code_command", required=True)

    listing = sub.add_parser("list", help="the room's linked repos")
    _room(listing).set_defaults(handler=_list)

    link = sub.add_parser("link", help="link a local clone to the room")
    _room(link).add_argument("path", metavar="PATH", help="a folder inside the clone")
    link.add_argument("--remote", default="origin", help="the git remote to key on")
    link.set_defaults(handler=_link)

    unlink = sub.add_parser("unlink", help="stop linking a repo")
    _repo(unlink).set_defaults(handler=_unlink)

    rules = sub.add_parser("rules", help="change what a linked repo shares")
    _repo(rules)
    share = rules.add_mutually_exclusive_group()
    share.add_argument("--share", action="store_true", help="turn sharing on")
    share.add_argument("--no-share", action="store_true", help="turn sharing off")
    for name, noun, reset in (
        ("branch", "branch", "all-branches"),
        ("folder", "folder", "whole-repo"),
    ):
        group = rules.add_mutually_exclusive_group()
        group.add_argument(f"--{name}", action="append", help=f"share only this {noun} (repeat)")
        group.add_argument(f"--{reset}", action="store_true", help=f"remove the {noun} limit")
    drop = rules.add_mutually_exclusive_group()
    drop.add_argument("--exclude", action="append", help="also hide this pattern (repeat)")
    drop.add_argument("--no-excludes", action="store_true", help="clear your own exclude patterns")
    rules.set_defaults(handler=_rules)


def _room(parser: argparse.ArgumentParser) -> argparse.ArgumentParser:
    parser.add_argument("--room", required=True, metavar="ID", help="the room id (64 hex)")
    return parser


def _repo(parser: argparse.ArgumentParser) -> argparse.ArgumentParser:
    _room(parser).add_argument("repo", metavar="REPO", help="the linked repo id (16 hex)")
    return parser


def _call(path: str, body: dict[str, Any]) -> int:
    print_json(DaemonClient(state_dir()).call(path, body))
    return 0


def _list(args: argparse.Namespace) -> int:
    return _call("/code/repos/list", {"room": args.room})


def _link(args: argparse.Namespace) -> int:
    body = {"room": args.room, "path": str(Path(args.path).resolve()), "remote_name": args.remote}
    return _call("/code/repos/link", body)


def _unlink(args: argparse.Namespace) -> int:
    return _call("/code/repos/unlink", {"room": args.room, "repo": args.repo})


def _rules(args: argparse.Namespace) -> int:
    body: dict[str, Any] = {"room": args.room, "repo": args.repo}
    if args.share or args.no_share:
        body["shared"] = args.share
    for key, values, reset in (
        ("branches", args.branch, args.all_branches),
        ("folders", args.folder, args.whole_repo),
    ):
        if values or reset:
            body[key] = values or None  # None lifts the limit
    if args.exclude or args.no_excludes:
        body["exclude"] = args.exclude or []
    return _call("/code/repos/rules", body)
