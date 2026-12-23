"""The networked commands: `rooms relays|daemon|status|hello|peers`.

`relays` edits relays.json (and reloads a running daemon); the rest talk to the daemon over its
loopback API, except `daemon`, which is the daemon.
"""

import argparse

from signal_rooms.cli.common import print_json, reload_if_running
from signal_rooms.daemon import DaemonClient, run_daemon
from signal_rooms.paths import state_dir
from signal_rooms.relays import MODES, load_relays, save_relays, validate_relays


def register(commands: argparse._SubParsersAction) -> None:
    """Add the relay and daemon commands to the CLI."""
    relays = commands.add_parser("relays", help="which relays this install uses").add_subparsers(
        dest="relays_command", required=True
    )
    relays.add_parser("show", help="the relay list").set_defaults(handler=_relays_show)
    change = relays.add_parser("set", help="change the relay list")
    change.add_argument("--mode", required=True, help=f"one of: {', '.join(MODES)}")
    change.add_argument("--url", action="append", default=[], help="a relay https url (repeat)")
    change.set_defaults(handler=_relays_set)

    daemon = commands.add_parser("daemon", help="run the rooms daemon (blocks)")
    daemon.add_argument(
        "--relay-only", action="store_true", help="diagnostic: no direct paths, relays only"
    )
    daemon.set_defaults(handler=_daemon)

    commands.add_parser("status", help="the daemon's status").set_defaults(handler=_status)
    hello = commands.add_parser("hello", help="meet another install by its node id")
    hello.add_argument("node_id", metavar="NODE_ID")
    hello.add_argument("--relay-url", help="a relay the peer can be reached through")
    hello.add_argument("--addr", action="append", default=[], help="IP:PORT to try (repeat)")
    hello.set_defaults(handler=_hello)
    commands.add_parser("peers", help="installs that have greeted this one").set_defaults(
        handler=_peers
    )


def _relays_show(_args: argparse.Namespace) -> int:
    print_json(load_relays(state_dir()).to_json())
    return 0


def _relays_set(args: argparse.Namespace) -> int:
    config = validate_relays(args.mode, args.url)
    save_relays(state_dir(), config)
    print_json({**config.to_json(), **reload_if_running()})
    return 0


def _daemon(args: argparse.Namespace) -> int:
    return run_daemon(state_dir(), args.relay_only)


def _status(_args: argparse.Namespace) -> int:
    print_json(DaemonClient(state_dir()).status())
    return 0


def _hello(args: argparse.Namespace) -> int:
    print_json(DaemonClient(state_dir()).hello(args.node_id, args.relay_url, args.addr))
    return 0


def _peers(_args: argparse.Namespace) -> int:
    print_json(DaemonClient(state_dir()).peers())
    return 0
