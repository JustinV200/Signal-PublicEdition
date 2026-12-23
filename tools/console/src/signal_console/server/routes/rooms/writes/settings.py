"""POST /api/rooms/settings: relays (through the rooms CLI) and the typing and receipt switches.

The one place the console runs the rooms CLI; the daemon has no route for relays.
"""

from typing import Any

from signal_console.rooms import RoomsError, bad_request, choice_field, flag_field, only_fields
from signal_console.rooms.actions import Action, Call, unreadable
from signal_console.rooms.errors import daemon_error, daemon_timeout, error_for
from signal_console.rooms.power import NoAnswer
from signal_console.rooms.reads import read_settings
from signal_console.server.routes.rooms.writes.common import action_route
from signal_console.server.tool_pages.frame import ToolReadError, last_line, run_tool_cli, tool_argv

PRESENCE = "/presence/settings"
RELAY_MODES = ("public", "public_then_custom", "custom")
MAX_URLS, MAX_URL_CHARS = 8, 256
# The console's name -> the daemon's.
SWITCHES = {"sendTyping": "typing", "sendReceipts": "receipts"}
# How the CLI words its own check of the relays, which runs before it saves anything.
CLI_CHECKS = (
    "relay mode must",
    "relay urls must",
    "relay url ",
    "the public mode ",
    "the custom mode ",
    "the public_then_custom mode ",
)


def _relay_args(relays: object) -> list[str]:
    """`rooms relays set` arguments, checked (the URLs can't pass for options)."""
    if not isinstance(relays, dict):
        raise bad_request("relays must be {mode, urls}")
    only_fields(relays, ("mode", "urls"))
    mode, urls = choice_field(relays, "mode", RELAY_MODES), relays.get("urls")
    is_url = lambda url: (  # noqa: E731
        isinstance(url, str)
        and url.startswith("https://")
        and len(url) <= MAX_URL_CHARS
        and url.isprintable()
    )
    fewest = 0 if mode == "public" else 1
    if (
        not isinstance(urls, list)
        or not fewest <= len(urls) <= MAX_URLS
        or not all(map(is_url, urls))
    ):
        raise bad_request(f"urls must be {fewest} to {MAX_URLS} https addresses")
    return ["--mode", mode, *(part for url in urls for part in ("--url", url))]


async def _set_relays(args: list[str]) -> None:
    try:
        result = await run_tool_cli(tool_argv("rooms", "rooms", "relays", "set", *args))
    except ToolReadError:  # it didn't answer: it may have saved
        raise NoAnswer("relays", daemon_timeout()) from None
    if result.code:
        words = last_line(result.stderr) or last_line(result.stdout)
        if words.startswith(CLI_CHECKS):
            # As a daemon refusal: its words cleaned, and hidden when they show a file.
            raise error_for(PRESENCE, 400, words)
        # It saves before it reloads the daemon, so any other failure may have saved.
        raise NoAnswer("relays", daemon_error())


def _half_saved(failed: RoomsError) -> RoomsError:
    """For relays that saved and switches that didn't, or may not have.

    The code is never an uncertain one (the page would hide the words) nor `refused`.
    """
    switches = (
        "Couldn't tell whether the typing and receipt switches were."
        if isinstance(failed, NoAnswer)
        else "The typing and receipt switches weren't."
    )
    words = f"The relays were saved. {switches}"
    return RoomsError(409, "conflict", words, fix=failed.fix, command=failed.command)


async def _settings(call: Call) -> dict[str, Any]:
    body = call.body
    if not body:
        raise bad_request("nothing to change")
    args = _relay_args(body["relays"]) if "relays" in body else None
    switches = {theirs: flag_field(body, ours) for ours, theirs in SWITCHES.items() if ours in body}
    if args is not None:
        await _set_relays(args)
    if switches:
        try:
            await call.write(PRESENCE, switches)
        except RoomsError as failed:
            if args is None:
                raise
            call.service.changed(None, "settings")  # the relays did change
            raise _half_saved(failed) from None
    try:
        return {"settings": await read_settings(call.service)}
    except RoomsError:  # saved, but we can't show it: don't answer as if it had failed
        raise unreadable(PRESENCE) from None


SETTINGS = Action("settings", frozenset({"relays", *SWITCHES}), _settings, ("settings",))
ROUTES = (action_route(SETTINGS),)
