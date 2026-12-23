"""`console desktop enable|disable|status`: let a desktop shell connect, from a terminal.

A shell is a bar, panel or launcher that shows Signal outside the console's page. `enable` is
the owner's own step (agents never run it): it makes .state/desktop-key, which the shell reads.
A running server sees the change at once. The key itself is never printed.
"""

import argparse

from signal_console.desktop import DesktopKey
from signal_console.paths import STATE_DIR


def add_desktop_parser(commands: argparse._SubParsersAction) -> None:
    """Register `console desktop` and its actions on the top-level subparsers."""
    desktop = commands.add_parser("desktop", help="let a desktop shell connect (off by default)")
    actions = desktop.add_subparsers(required=True, metavar="action")
    for name, run, words in (
        ("enable", _run_enable, "make the key a shell connects with (run it yourself)"),
        ("disable", _run_disable, "delete the key and cut the shell off"),
        ("status", _run_status, "say whether a shell may connect"),
    ):
        actions.add_parser(name, help=words).set_defaults(run=run)


def _run_enable(args: argparse.Namespace) -> int:
    key = DesktopKey(STATE_DIR)
    key.enable()
    print(f"A desktop shell may connect. Its key is in {key.path}")
    print("While it's connected, Allow requests show there instead of in Signal's own dialogs.")
    return 0


def _run_disable(args: argparse.Namespace) -> int:
    was_on = DesktopKey(STATE_DIR).disable()
    print("Desktop access is off." if was_on else "Desktop access was already off.")
    return 0


def _run_status(args: argparse.Namespace) -> int:
    print(f"Desktop access: {'on' if DesktopKey(STATE_DIR).is_on else 'off'}")
    return 0
