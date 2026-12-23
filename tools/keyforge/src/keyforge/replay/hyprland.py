"""What replay needs to know from Hyprland: where keys would go, and the key-repeat delay."""

import json
import subprocess
from collections.abc import Collection
from dataclasses import dataclass

_HYPRCTL_TIMEOUT_S = 5
# Hyprland's own default for input:repeat_delay, in ms.
_DEFAULT_REPEAT_DELAY_MS = 600
# The layer-shell levels drawn over windows ("top" and "overlay"), where launchers, menus
# and lock screens live.
_OVER_WINDOW_LEVELS = ("2", "3")
_BAD_REPLY = "stopped: hyprctl's reply wasn't as expected"


class TypingUnavailable(OSError):
    """KeyForge can't type here, or had to stop; the message says why in words.

    An OSError so `keyforge`'s top-level handler prints it as one line.
    """


@dataclass(frozen=True)
class Window:
    """The focused window.

    Attributes:
        address: Hyprland's id for the window.
        xwayland: True for an X11 program running under XWayland.
        title: The window's title.
    """

    address: str
    xwayland: bool
    title: str


def active_window(passive_layers: Collection[str]) -> Window:
    """The window that keys would reach now.

    `activewindow` keeps naming a window while a launcher or lock screen over it holds the
    keyboard, so this also refuses for a locked session and for any surface over the
    windows that isn't known to leave the keyboard alone. All three come from one hyprctl.

    Args:
        passive_layers: Layer namespaces that never take the keyboard (bars, notifications).

    Raises:
        TypingUnavailable: This isn't Hyprland, no window has focus, the screen is locked,
            another layer is open, or Hyprland's reply couldn't be read.
    """
    window, lock, layers = _hyprctl("activewindow", "locked", "layers")
    try:
        if lock["locked"] is True:
            raise TypingUnavailable("stopped: the screen is locked")
        if lock["locked"] is not False:
            raise TypingUnavailable(_BAD_REPLY)
        _refuse_open_layers(layers, passive_layers)
        if not window:
            raise TypingUnavailable("no window has focus")
        return Window(window["address"], bool(window["xwayland"]), window.get("title", ""))
    except (KeyError, TypeError, AttributeError) as error:
        raise TypingUnavailable(_BAD_REPLY) from error


def require_focus(window: Window, now: Window) -> None:
    """Raise TypingUnavailable unless the focused window is still the one typing started in."""
    if now.address != window.address:
        raise TypingUnavailable("stopped: the focus moved to another window")


def repeat_delay_ms() -> int:
    """How long a key must be held before it starts repeating, in ms."""
    try:
        (option,) = _hyprctl("getoption input:repeat_delay")
        return int(option["int"])
    except (TypingUnavailable, KeyError, TypeError, ValueError):
        return _DEFAULT_REPEAT_DELAY_MS


def _refuse_open_layers(layers: dict, passive_layers: Collection[str]) -> None:
    """Raise if any monitor shows a surface over the windows that may hold the keyboard."""
    if not layers:
        raise TypingUnavailable(_BAD_REPLY)
    for monitor in layers.values():
        for level in _OVER_WINDOW_LEVELS:
            for surface in monitor["levels"][level]:
                name = surface["namespace"]
                if name not in passive_layers:
                    raise TypingUnavailable(
                        f"stopped: {name!r} is open over the windows and may have the "
                        "keyboard. If it never does, add it to passive_layers in "
                        "tools/keyforge/.state/keyforge.toml"
                    )


def _hyprctl(*queries: str) -> list[dict]:
    """Each query's JSON reply, from one hyprctl process.

    Raises:
        TypingUnavailable: hyprctl is missing or failed, or a reply isn't a JSON object.
    """
    batch = " ; ".join(f"j/{query}" for query in queries)
    try:
        done = subprocess.run(
            ["hyprctl", "--batch", batch],
            capture_output=True,
            text=True,
            check=True,
            timeout=_HYPRCTL_TIMEOUT_S,
        )
        # The replies come back to back with blank lines between.
        rest, replies = done.stdout.strip(), []
        for _ in queries:
            reply, end = json.JSONDecoder().raw_decode(rest)
            replies.append(reply)
            rest = rest[end:].lstrip()
    except (OSError, subprocess.SubprocessError, ValueError) as error:
        # A missing hyprctl, but also a timeout on a real Hyprland desktop.
        raise TypingUnavailable(
            "couldn't ask Hyprland where the keys would go (KeyForge types only under Hyprland)"
        ) from error
    if rest or not all(isinstance(reply, dict) for reply in replies):
        raise TypingUnavailable(_BAD_REPLY)
    return replies
