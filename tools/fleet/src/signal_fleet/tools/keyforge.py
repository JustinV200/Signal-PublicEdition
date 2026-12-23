"""Where KeyForge's model is on this PC, as `keyforge check` says it."""

import json
from pathlib import Path

from signal_fleet.machine.switches import Run
from signal_fleet.payload import KeyforgeDirs
from signal_fleet.tools.call import is_set_up, run_tool


def keyforge_dirs(root: Path, run: Run) -> KeyforgeDirs | None:
    """The model and adapter folders, or None when KeyForge isn't set up or won't say.

    Raises:
        FleetError: the command didn't run or didn't finish.
    """
    if not is_set_up(root, "keyforge"):
        return None
    done = run_tool(root, run, "keyforge", "check")
    lines = done.out.decode("utf-8", "replace").strip().splitlines()
    try:
        # Exit 1 means no model yet; the folders are named either way, if the config loads.
        summary = json.loads(lines[-1])
        return KeyforgeDirs(str(summary["model_dir"]), str(summary["users_dir"]))
    except (IndexError, ValueError, KeyError, TypeError):
        return None
