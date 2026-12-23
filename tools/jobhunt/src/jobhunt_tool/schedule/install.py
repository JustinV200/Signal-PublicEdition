"""Setup's schedule step on Linux (install-schedule.ps1's counterpart).

Writes the drop-in that hides the vault from a run, installs the unit through setup, then sets
the timer to the configured times.
"""

import os
import shutil
import subprocess
from pathlib import Path

from jobhunt_tool import paths
from jobhunt_tool.schedule import timer
from jobhunt_tool.schedule.plan import plan_for
from jobhunt_tool.settings import load_settings

# The wait for a desktop (180 min), the start (28) and the run (165).
_START_LIMIT = "375min"
_STOP_LIMIT = "20"
_INSTALL_UNIT = ["uv", "run", "--project", "tools/setup", "--frozen", "--no-sync", "python"]
_INSTALL_UNIT += ["-m", "signal_setup.autostart.install_unit", "jobhunt"]


def drop_in_text(folders: list[Path]) -> str:
    """The service's extra settings. systemd expands %, and "-" allows an absent folder."""
    lines = ["[Service]"]
    for folder in folders:
        quoted = str(folder).replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%")
        lines.append(f'InaccessiblePaths=-"{quoted}"')
    lines += [f"TimeoutStartSec={_START_LIMIT}", f"TimeoutStopSec={_STOP_LIMIT}"]
    return "\n".join(lines) + "\n"


def install_schedule() -> str:
    """Register the scheduled run. Returns the words to print.

    Raises TaskError, OSError, or ConfigError when a step fails.
    """
    # Imported here: run imports this package.
    from jobhunt_tool.run import vault_folders

    settings = load_settings(paths.CONFIG_PATH)
    browser_config = paths.REPO_ROOT / "tools" / "browser" / "browser-jobs.toml"
    if not browser_config.exists():
        shutil.copyfile(paths.TOOL_DIR / "browser-jobs.example.toml", browser_config)
    # Setup writes only the .service and .timer, so installing the unit again keeps this. It
    # goes first: with it missing, a run finds the vault readable and refuses.
    drop_in = timer.UNIT_DIR / f"{timer.SERVICE}.d" / "jobhunt.conf"
    drop_in.parent.mkdir(parents=True, exist_ok=True)
    drop_in.write_text(drop_in_text(vault_folders(os.environ, Path.home())), encoding="utf-8")
    _forget_last_run()
    done = subprocess.run(_INSTALL_UNIT, cwd=paths.REPO_ROOT, capture_output=True, text=True)
    if done.returncode != 0:
        raise timer.TaskError(f"installing the unit failed: {done.stderr.strip()}")
    if timer.apply_plan(plan_for(settings.schedule)) == "missing":
        raise timer.TaskError("the timer wasn't written")
    return done.stdout.strip()


def _forget_last_run() -> None:
    """Stop the timer and mark it as just run, so enabling it again doesn't fire a missed one."""
    if (timer.UNIT_DIR / timer.TIMER).exists():
        timer.run_program(["systemctl", "--user", "stop", timer.TIMER], 30.0)
    timer.skip_missed()
