"""The Audio hub page's data: where its files are, the device list and the voice list on request.

`view` returns `{}` on purpose: the state row and the voice feed come from the shell's SSE
state, and the frame polls `view` every 10 s, which would start `audiohub devices` (a process
with a slow import) that often. The devices block asks `devices` itself, on open and on
Refresh only (route: `routes/tool_pages/hardware.py`). `choices["voices"]` is the voice
Select's list (`audiohub voices --json`), read when the settings field opens. `advanced` is the
hub log, the config and the last start the console recorded.
"""

import json
import re
from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import Any

from signal_console.hub import read_hub_record
from signal_console.paths import HUB_LOG_FILE, REPO_ROOT, STATE_DIR
from signal_console.server.tool_pages.frame import (
    ProviderContext,
    ToolReadError,
    last_line,
    run_tool_cli,
    tool_argv,
)

PROJECT = "audiohub"
CONFIG_PATH = "tools/audiohub/audiohub.toml"
DEVICES_FIX = "Check that the audio service is running, then Refresh devices."
VOICES_TIMEOUT_S = 10.0  # a cold uv start plus a zip read; past this the field falls back to text
VOICE_ID = re.compile(r"^[a-z]{2}_[a-z0-9]{1,30}$")
VOICES_FIX = "Check that Voice is set up, then reopen this page."
NOT_INSTALLED = "not installed"
NOT_DOWNLOADED = "Voice hasn't downloaded its voices yet. Start voice once, then reopen this page."
NO_VOICES = "The voice file lists no voices."


class AudiohubProvider:
    """Provides the Audio hub page."""

    tool = PROJECT

    async def view(self, ctx: ProviderContext) -> dict[str, Any]:
        """Nothing: the page reads the shell's voice state, and the devices on request."""
        return {}

    @property
    def choices(self) -> dict[str, Callable[[ProviderContext], Awaitable[dict[str, Any]]]]:
        """The Select lists this page's settings read: the voices."""
        return {"voices": self.voices}

    async def advanced(self, ctx: ProviderContext) -> dict[str, Any]:
        """`{hub_log, config, last_start}`: repo-relative paths and the hub record's start time."""
        record = read_hub_record(STATE_DIR)
        started = datetime.fromtimestamp(record.create_time).isoformat() if record else None
        return {
            "hub_log": (STATE_DIR / HUB_LOG_FILE).relative_to(REPO_ROOT).as_posix(),
            "config": CONFIG_PATH,
            "last_start": started,
        }

    async def devices(self, ctx: ProviderContext) -> dict[str, Any]:
        """`audiohub devices --json`'s object as printed (an unresolved device is data in it).

        Raises:
            ToolReadError: The command failed, timed out or printed no JSON object.
        """
        result = await run_tool_cli(tool_argv(PROJECT, PROJECT, "devices", "--json"))
        if result.code != 0:
            words = last_line(result.stderr) or "it printed nothing"
            raise ToolReadError(
                f"the device list couldn't be read: audiohub devices exited {result.code}: {words}",
                DEVICES_FIX,
            )
        try:
            data = json.loads(result.stdout)
        except ValueError:
            data = None
        if not isinstance(data, dict):
            raise ToolReadError(
                "the device list couldn't be read: audiohub devices printed no device list",
                DEVICES_FIX,
            )
        return data

    async def voices(self, ctx: ProviderContext) -> dict[str, Any]:
        """`audiohub voices --json` as Select options, grouped by accent.

        Raises:
            ToolReadError: The command failed, timed out or printed no voice list.
        """
        result = await run_tool_cli(
            tool_argv(PROJECT, PROJECT, "voices", "--json"), timeout_s=VOICES_TIMEOUT_S
        )
        if result.code != 0:
            words = last_line(result.stderr) or "it printed nothing"
            raise ToolReadError(
                f"the voice list couldn't be read: audiohub voices exited {result.code}: {words}",
                VOICES_FIX,
            )
        try:
            data = json.loads(result.stdout)
        except ValueError:
            data = None
        if not isinstance(data, dict) or not isinstance(data.get("voices"), list):
            raise ToolReadError(
                "the voice list couldn't be read: audiohub voices printed no voice list",
                VOICES_FIX,
            )
        options = _voice_options(data["voices"])
        empty = "" if options else (NO_VOICES if data.get("voices_file_found") else NOT_DOWNLOADED)
        return {"options": options, "missing": NOT_INSTALLED, "empty": empty}


def _voice_options(rows: list[Any]) -> list[dict[str, str]]:
    """Select options for the CLI's voice rows, in its order; a row with a bad id is dropped."""
    options = []
    for row in rows:
        if not isinstance(row, dict) or not VOICE_ID.match(str(row.get("id", ""))):
            continue
        voice_id, gender = row["id"], row.get("gender")
        name = row["name"] if isinstance(row.get("name"), str) and row["name"] else voice_id
        accent = row.get("accent")
        label = f"{name}, {gender} ({voice_id})" if gender else f"{name} ({voice_id})"
        group = accent if isinstance(accent, str) and accent else "Other"
        options.append({"value": voice_id, "label": label, "group": group})
    return options


PROVIDER = AudiohubProvider()
