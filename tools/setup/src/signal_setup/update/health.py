"""After the restart: is everything that ran before running again, and not crash-looping?"""

import time
from pathlib import Path

from signal_setup.update.deps import POLL_S, Deps, UpdateError
from signal_setup.update.services import Restart, active


def trouble(root: Path, deps: Deps, unit: str) -> str | None:
    """Why `unit` isn't well (waiting to restart, or restarted since it was started), or None."""
    code, out = deps.run(
        ("systemctl", "--user", "show", "--property=SubState,NRestarts", unit), root, False
    )
    values = dict(line.split("=", 1) for line in out.splitlines() if "=" in line)
    if code != 0 or not values:
        return None  # The unit's running state is checked on its own.
    if values.get("SubState") == "auto-restart":
        return f"{unit} keeps failing and is waiting to restart"
    # Started by hand just now, so any restart since then is a crash.
    if values.get("NRestarts", "0") not in ("0", ""):
        return f"{unit} has crashed and restarted {values['NRestarts']} time(s)"
    return None


def _wait_until_running(root: Path, units: list[str], deps: Deps) -> None:
    """Return once every one of `units` is up, or when settle_s is over."""
    deadline = time.monotonic() + deps.settle_s
    while set(units) - set(active(root, deps)) and time.monotonic() < deadline:
        time.sleep(POLL_S)


def report(root: Path, restart: Restart, failure: UpdateError | None, deps: Deps) -> int:
    """Say whether everything that ran before runs again, whether or not a step failed.

    Args:
        restart: What was started again, and what went wrong with that (already shown).
        failure: The step that stopped the update, or None.

    Raises:
        UpdateError: A step failed, something isn't running or keeps failing, or the restart had
            a problem. The words name each.
    """
    up: list[str] = []
    if restart.units:
        _wait_until_running(root, restart.units, deps)
        time.sleep(deps.steady_s)
        up = active(root, deps)  # again: one that came up may have died since
    issues, bad_units = list(restart.problems), []
    for name in restart.units:
        if name not in up:
            issues.append(f"{name} didn't start")
        elif found := trouble(root, deps, name):
            issues.append(found)
        else:
            continue
        bad_units.append(name)
    hint = f" See `journalctl --user -u {bad_units[0]}`." if bad_units else ""
    if failure and issues:
        raise UpdateError(f"{failure}\nAnd after the restart: {'; '.join(issues)}.{hint}")
    if failure:
        raise failure
    if issues:
        raise UpdateError(f"updated, but: {'; '.join(issues)}.{hint}")
    deps.say("Signal is up to date.")
    return 0
