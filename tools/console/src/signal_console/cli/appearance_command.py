"""`console appearance set <theme> [--high-contrast on|off]`: save the console's look (plan D14).

Setup's console step runs it to save the theme and High contrast picked
there; open pages follow within about a second (the state carries the look).
It writes .state/appearance.json through signal_console.appearance, so a theme
the server doesn't know is refused here the same way (one line, exit 1, from
cli/main.py).
"""

import argparse

from signal_console.appearance import APPEARANCE_FILE, THEMES, save_appearance
from signal_console.paths import STATE_DIR

# The switch's words on the command line, and what each saves.
HIGH_CONTRAST_WORDS = {"on": True, "off": False}


def add_appearance_parser(commands: argparse._SubParsersAction) -> None:
    """Register `console appearance set` on the top-level subparsers."""
    appearance = commands.add_parser("appearance", help="set the console's theme and High contrast")
    actions = appearance.add_subparsers(required=True, metavar="action")
    set_parser = actions.add_parser("set", help="save the theme (and High contrast)")
    # No `choices=`: save_appearance checks the theme, so the CLI and the server refuse alike.
    set_parser.add_argument("theme", help=f"one of {', '.join(THEMES)}")
    set_parser.add_argument(
        "--high-contrast",
        choices=list(HIGH_CONTRAST_WORDS),
        help="turn High contrast on or off (left as saved when not given)",
    )
    set_parser.set_defaults(run=_run_set)


def _run_set(args: argparse.Namespace) -> int:
    """Save the look; an unknown theme raises AppearanceError (a ValueError) for main to print."""
    body: dict[str, object] = {"theme": args.theme}
    if args.high_contrast is not None:
        body["highContrast"] = HIGH_CONTRAST_WORDS[args.high_contrast]
    saved = save_appearance(STATE_DIR / APPEARANCE_FILE, body)
    contrast = "on" if saved["highContrast"] else "off"
    print(f"Theme {saved['theme']}, High contrast {contrast}.")
    return 0
