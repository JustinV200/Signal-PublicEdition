"""`console phone enable|disable|status|pair|link|revoke`: the phone door, from a terminal.

`enable` and `disable` are the owner's own steps (agents never run `enable`):
they write or delete .state/remote.json, then ask a running server to re-read it,
so the door opens or shuts at once (else at the next server start). `pair`
and `link` need the running server with the door open, since their one-time
keys live in its memory; `--link-only` prints just the link, for a script to
text or paste. `revoke` goes through the running server (which also signs out
every phone page) or, with the server down, edits the files itself.
"""

import argparse
import time

from signal_console.local_api import (
    PHONE_LOCAL_PATH,
    ConsoleNotRunningError,
    post_local,
    refusal_words,
    server_port,
)
from signal_console.paths import (
    PHONE_DEVICES_FILE,
    PHONE_LISTEN_PORT,
    REMOTE_CONFIG_FILE,
    STATE_DIR,
)
from signal_console.phone import (
    PhoneDevices,
    days_ago,
    load_remote_config,
    paired_ago,
    parse_remote_config,
    phone_status_words,
    save_remote_config,
)

LOCAL_TIMEOUT_S = 10.0
DEFAULT_LABEL = "Phone"


def add_phone_parser(commands: argparse._SubParsersAction) -> None:
    """Register `console phone` and its actions on the top-level subparsers."""
    phone = commands.add_parser("phone", help="phone access over Tailscale (off by default)")
    actions = phone.add_subparsers(required=True, metavar="action")

    enable = actions.add_parser("enable", help="turn phone access on (run it yourself)")
    enable.add_argument("--host", required=True, help="the PC's name, pc.<tailnet>.ts.net")
    enable.add_argument("--login", required=True, help="your Tailscale login")
    enable.add_argument("--port", type=int, default=PHONE_LISTEN_PORT, help="local port to bind")
    enable.set_defaults(run=_run_enable)

    disable = actions.add_parser("disable", help="turn phone access off")
    disable.set_defaults(run=_run_disable)

    status = actions.add_parser("status", help="say whether phone access is on, and list phones")
    status.set_defaults(run=_run_status)

    pair = actions.add_parser("pair", help="print a one-time, 10-minute link that pairs a phone")
    pair.add_argument("--label", default=DEFAULT_LABEL, help="a name for the phone")
    pair.add_argument("--link-only", action="store_true", help="print only the link")
    pair.set_defaults(run=_run_pair)

    link = actions.add_parser("link", help="print a one-time link to the phone page")
    link.add_argument("--link-only", action="store_true", help="print only the link")
    link.set_defaults(run=_run_link)

    revoke = actions.add_parser("revoke", help="unpair a phone and sign out every phone page")
    which = revoke.add_mutually_exclusive_group(required=True)
    which.add_argument("label", nargs="?", help="the phone's label")
    which.add_argument("--all", action="store_true", help="unpair every phone")
    revoke.set_defaults(run=_run_revoke)


def _run_enable(args: argparse.Namespace) -> int:
    payload = {"host": args.host.strip().lower(), "login": args.login.strip()}
    config = parse_remote_config(payload | {"listenPort": args.port})
    save_remote_config(STATE_DIR / REMOTE_CONFIG_FILE, config)
    print(f"Phone access is set up for {config.host} (local port {config.listen_port}).")
    _announce_reload()
    print("To publish it to your tailnet (never Funnel), run once:")
    print(
        f"  tailscale serve --bg --https={config.public_port} http://127.0.0.1:{config.listen_port}"
    )
    return 0


def _run_disable(args: argparse.Namespace) -> int:
    path = STATE_DIR / REMOTE_CONFIG_FILE
    was_on = path.exists()
    path.unlink(missing_ok=True)
    print("Phone access is off." if was_on else "Phone access was already off.")
    _announce_reload()
    print("Paired phones stay paired; console phone revoke --all unpairs them.")
    return 0


def _run_status(args: argparse.Namespace) -> int:
    config = load_remote_config(STATE_DIR / REMOTE_CONFIG_FILE)
    devices = PhoneDevices(STATE_DIR / PHONE_DEVICES_FILE).devices()
    print(f"Phone access: {phone_status_words(config, len(devices))}")
    now = time.time()
    for device in devices:
        used = days_ago(device.last_used_at, now)
        print(f'  "{device.label}": {paired_ago(device.paired_at, now)}, last used {used}')
    return 0


def _run_pair(args: argparse.Namespace) -> int:
    link = _ask_server({"op": "pair", "label": args.label})["link"]
    lead = f'Open this on the phone within 10 minutes to pair "{args.label}":'
    _print_link(link, args.link_only, lead)
    return 0


def _run_link(args: argparse.Namespace) -> int:
    link = _ask_server({"op": "link"})["link"]
    lead = "Open this in the phone's browser within 10 minutes (it works once):"
    _print_link(link, args.link_only, lead)
    return 0


def _run_revoke(args: argparse.Namespace) -> int:
    label = None if args.all else args.label
    if server_port(STATE_DIR) is not None:
        body = {"op": "revoke", **({"all": True} if label is None else {"label": label})}
        revoked = _ask_server(body)["revoked"]
    else:
        # With the server down there are no phone page sessions (they live in its memory).
        revoked = PhoneDevices(STATE_DIR / PHONE_DEVICES_FILE).revoke(label)
    if revoked:
        print("Unpaired " + ", ".join(f'"{name}"' for name in revoked) + ".")
    else:
        print("No paired phone matched." if label else "No phone was paired.")
    print("Every phone page is signed out.")
    return 0


def _ask_server(body: dict[str, object]) -> dict[str, object]:
    # A 409's {error} words reach the owner through cli/main.py's one-line error.
    try:
        return post_local(STATE_DIR, PHONE_LOCAL_PATH, body, LOCAL_TIMEOUT_S)
    except ConsoleNotRunningError as error:
        raise RuntimeError(f"{error}; start it with console open, then try again") from error
    except OSError as error:
        raise RuntimeError(refusal_words(error)) from error


def _announce_reload() -> None:
    if server_port(STATE_DIR) is None:
        print("The console server isn't running; this takes effect when it starts.")
        return
    reply = _ask_server({"op": "reload"})
    print(f"The running console server has phone access {'on' if reply['on'] else 'off'} now.")


def _print_link(link: object, is_link_only: bool, lead: str) -> None:
    if not is_link_only:
        print(lead)
    print(link)
