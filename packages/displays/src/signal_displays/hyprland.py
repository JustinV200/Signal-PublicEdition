"""Linux monitor listing through Hyprland's `hyprctl`, plus the `hyprctl` runner itself.

Used by monitors.py and friendly_names.py on non-Windows, and by tools that need to
talk to Hyprland. `--instance 0` picks the live session even from a shell with no (or
a stale) HYPRLAND_INSTANCE_SIGNATURE.
"""

from __future__ import annotations

import json
import subprocess

from signal_displays.monitors import Monitor

HYPRCTL_TIMEOUT_SECONDS = 5
# Hyprland transforms 1, 3, 5 and 7 are quarter turns: the panel's width and height swap.
_QUARTER_TURN_PARITY = 1


def hyprctl(*args: str) -> str:
    """Run `hyprctl --instance 0 <args>` and return its stripped output.

    Raises:
        OSError: hyprctl is missing, there is no Hyprland session, it timed out, or it
            exited non-zero (the message then carries its output).
    """
    try:
        result = subprocess.run(
            ["hyprctl", "--instance", "0", *args],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=HYPRCTL_TIMEOUT_SECONDS,
        )
    except FileNotFoundError:
        raise OSError("this needs Hyprland, and hyprctl isn't installed") from None
    except subprocess.TimeoutExpired:
        raise OSError(f"hyprctl didn't answer within {HYPRCTL_TIMEOUT_SECONDS} s") from None
    if result.returncode != 0:
        output = f"{result.stdout}{result.stderr}".strip()
        if "no such instance" in output:
            raise OSError("no Hyprland session is running")
        raise OSError(f"hyprctl failed (exit {result.returncode}): {output}")
    return result.stdout.strip()


def list_hyprland_monitors() -> list[Monitor]:
    """List every output of the running Hyprland session.

    `x` and `y` are Hyprland layout coordinates (logical, not physical pixels).
    Hyprland has no primary monitor: the one at (0, 0) counts, else the first listed.

    Raises:
        OSError: As hyprctl, or its answer isn't the monitor list we expect.
    """
    reply = hyprctl("monitors", "-j")
    try:
        outputs = json.loads(reply)
        origin = next((i for i, o in enumerate(outputs) if (o["x"], o["y"]) == (0, 0)), 0)
        return [_to_monitor(output, index == origin) for index, output in enumerate(outputs)]
    except (ValueError, KeyError, TypeError) as error:
        raise OSError(f"hyprctl gave an unreadable monitor list: {error!r}") from error


def _to_monitor(output: dict, is_primary: bool) -> Monitor:
    width, height = output["width"], output["height"]
    if output["transform"] % 2 == _QUARTER_TURN_PARITY:
        width, height = height, width
    name = f"{output['make']} {output['model']}".strip() or output["description"]
    return Monitor(
        device_name=output["name"],
        friendly_name=name,
        x=output["x"],
        y=output["y"],
        width=width,
        height=height,
        is_primary=is_primary,
        scale=output["scale"],
    )
