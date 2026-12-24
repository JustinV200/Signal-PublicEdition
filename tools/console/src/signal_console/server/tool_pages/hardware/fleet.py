"""The Fleet page's data: `fleet devices --json` plus which phones are paired with the console.

`view` runs the fleet command through a one-minute cache (the page polls every 10 s and the tab
every 30 s; Tailscale answers no faster than that matters) and adds `phone_access` from the phone
door's own files. A failing phone file is an `error` inside `phone_access`: it never hides the
device list. Nothing private goes out: no digests, tokens, host or login.
"""

import json
from typing import Any

from signal_console.paths import PHONE_DEVICES_FILE, REMOTE_CONFIG_FILE
from signal_console.phone import (
    CONFIG_FILE_FIX,
    DEVICES_FILE_FIX,
    DevicesFileError,
    PhoneDevices,
    RemoteConfigError,
    load_remote_config,
)
from signal_console.server.tool_pages.frame import (
    CliResult,
    ProviderContext,
    ToolReadError,
    last_line,
    run_tool_cli,
    tool_argv,
)
from signal_console.server.tool_pages.read_cache import MinuteCache

TOOL = "fleet"
STATE_FOLDER = ("tools", "console", ".state")
DEVICES_FIX = "Check that Tailscale is installed and signed in, then Check again."
# A failed read is held for a minute like any other (MinuteCache).
HELD_WORDS = "The page can take a minute to notice."
DEVICES_WORDS = "The device list couldn't be read."
CONFIG_ERROR = f"Phone access is shut because its settings file isn't valid. {CONFIG_FILE_FIX}"


def _printed_object(stdout: str) -> dict[str, Any] | None:
    """The JSON object on the last line of `stdout`, or None."""
    try:
        data = json.loads(last_line(stdout))
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def read_devices(result: CliResult) -> list[Any]:
    """The `devices` list of a finished `fleet devices --json`.

    Raises:
        ToolReadError: It failed (with its own words and fix) or printed no device list.
    """
    printed = _printed_object(result.stdout)
    if printed is not None and isinstance(printed.get("devices"), list):
        return printed["devices"]
    if printed is not None and isinstance(printed.get("words"), str):
        fix = printed.get("fix")
        fix = fix if isinstance(fix, str) else DEVICES_FIX
        raise ToolReadError(printed["words"], f"{fix} {HELD_WORDS}")
    # Fixed words: stderr can hold names or paths.
    raise ToolReadError(DEVICES_WORDS, f"{DEVICES_FIX} {HELD_WORDS}")


def read_phone_access(ctx: ProviderContext) -> dict[str, Any]:
    """`{on, phones: [{label, paired_at, last_used_at}]}`, or `{error}` when a file won't read."""
    state = ctx.repo_root.joinpath(*STATE_FOLDER)
    try:
        config = load_remote_config(state / REMOTE_CONFIG_FILE)
        if config is None:
            return {"on": False, "phones": []}
        paired = PhoneDevices(state / PHONE_DEVICES_FILE).devices()
    except RemoteConfigError:
        # Its words can repeat the login typed into it, so they are not passed on.
        return {"error": CONFIG_ERROR}
    except DevicesFileError as error:
        return {"error": f"Phone access can't be read: {error}. {DEVICES_FILE_FIX}"}
    phones = [
        {"label": p.label, "paired_at": p.paired_at, "last_used_at": p.last_used_at} for p in paired
    ]
    return {"on": True, "phones": phones}


class FleetProvider:
    """Provides the Fleet page."""

    tool = TOOL

    def __init__(self) -> None:
        # `fleet devices --json` once a minute, shared by the page poll and the tab badge.
        self._cache: MinuteCache[CliResult] = MinuteCache()

    async def view(self, ctx: ProviderContext) -> dict[str, Any]:
        """`{devices, phone_access}`.

        Raises:
            ToolReadError: `fleet devices` failed or printed no device list.
        """
        result = await self._cache.get(
            ctx.now(), lambda: run_tool_cli(tool_argv(TOOL, TOOL, "devices", "--json"))
        )
        return {"devices": read_devices(result), "phone_access": read_phone_access(ctx)}

    async def advanced(self, ctx: ProviderContext) -> dict[str, Any]:
        """Nothing yet: the page has no Advanced facts."""
        return {}


PROVIDER = FleetProvider()
