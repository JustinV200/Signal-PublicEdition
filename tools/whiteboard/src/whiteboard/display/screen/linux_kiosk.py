"""The Linux half of the kiosk: find a Chromium-family browser and open it on the projector.

Used by kiosk.py on non-Windows. The browser is started by Hyprland (`hyprctl dispatch
exec_cmd`) on the projector's active workspace, so it gets the session's environment,
opens fullscreen there without taking focus, and outlives the daemon. Needs Hyprland's
Lua config (the old `dispatch exec` syntax is refused).
"""

import json
import shlex
import shutil
from pathlib import Path

from signal_displays import hyprctl

# Arch and Debian names, most specific first; the board works in any of them.
LINUX_BROWSERS = (
    "microsoft-edge-stable",
    "microsoft-edge",
    "google-chrome-stable",
    "google-chrome",
    "chromium",
    "chromium-browser",
    "brave-browser",
)
_REFUSED = "Hyprland refused to open the board (it needs Hyprland's Lua config)"


def find_linux_browser() -> Path | None:
    """Return the first Chromium-family browser on PATH, or None."""
    for name in LINUX_BROWSERS:
        found = shutil.which(name)
        if found:
            return Path(found)
    return None


def linux_kiosk_command(browser: Path, url: str, profile_dir: Path) -> list[str]:
    """Build the browser command line for a fullscreen kiosk window.

    The URL goes last: it carries the daemon token, and Hyprland's error text quotes
    the start of a command.
    """
    return [
        str(browser),
        "--kiosk",
        f"--user-data-dir={profile_dir}",
        "--ozone-platform=wayland",
        "--class=signal-whiteboard",
        "--no-first-run",
        "--no-default-browser-check",
        # A forced kill otherwise brings up "restore pages?" on the projector next time.
        "--hide-crash-restore-bubble",
        "--disable-features=Translate",
        # Without this Chromium can stop at a keyring password prompt.
        "--password-store=basic",
        url,
    ]


def open_on_projector(command: list[str], device_name: str) -> None:
    """Have Hyprland start `command` on the workspace showing on output `device_name`.

    Raises:
        OSError: The output is gone, there is no Hyprland session, or Hyprland refused.
            The message never holds the command (it carries the token).
    """
    workspace = _workspace_selector(device_name)
    dispatch = (
        f"hl.dsp.exec_cmd({_lua_string(shlex.join(command))}, "
        f"{{ workspace = {_lua_string(workspace + ' silent')} }})"
    )
    try:
        reply = hyprctl("dispatch", dispatch)
    except OSError:
        # hyprctl's error quotes the command, so it's dropped rather than chained.
        raise OSError(_REFUSED) from None
    # A dispatch that did nothing can exit 0 with "warning: ...", so only "ok" counts.
    if reply != "ok":
        raise OSError(_REFUSED)


def _workspace_selector(device_name: str) -> str:
    """The exec rule naming the active workspace of output `device_name`."""
    reply = hyprctl("monitors", "-j")
    try:
        for monitor in json.loads(reply):
            if monitor["name"] == device_name:
                workspace = monitor["activeWorkspace"]
                # A named workspace has no positive id.
                if workspace.get("id", 0) > 0:
                    return str(workspace["id"])
                return f"name:{workspace['name']}"
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        raise OSError(f"hyprctl gave an unreadable monitor list: {error!r}") from error
    raise OSError(f"the projector output {device_name} is gone")


def _lua_string(text: str) -> str:
    """Quote `text` as a Lua string literal (JSON's quoting, keeping non-ASCII as is)."""
    return json.dumps(text, ensure_ascii=False)
