"""Runs `setup update` for test_kills.py as a process of its own, which kills itself or git.

Arguments: the checkout, the file with the fake units, a step (-1 for no kill), and what is
killed there: "update" (before that command) or "git" (the first git from there on), or
"checkout" (the git that moves the checkout, whatever the step). A git gets the number of
milliseconds given last before it's killed.
"""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

from signal_setup.autostart.scheduler import TaskState
from signal_setup.update import command

root, units_file = Path(sys.argv[1]), Path(sys.argv[2])
step, victim, delay_ms = int(sys.argv[3]), sys.argv[4], int(sys.argv[5])
steps_done = 0


def read_units() -> dict[str, str]:
    return json.loads(units_file.read_text())


def systemctl(argv: tuple[str, ...]) -> tuple[int, str]:
    """systemd, with its units in a file, so they outlive a killed update."""
    units = read_units()
    names = [name for name in argv[3:] if name in units]
    if argv[2] == "list-units":
        return 0, "\n".join(f"{name} loaded {state} x  A" for name, state in units.items())
    if argv[2] in ("stop", "start"):
        state = "active" if argv[2] == "start" else "inactive"
        units_file.write_text(json.dumps(units | dict.fromkeys(names, state)))
    return 0, ""


def killed_git(argv: tuple[str, ...], cwd: Path) -> tuple[int, str]:
    child = subprocess.Popen(argv, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    time.sleep(delay_ms / 1000)
    child.kill()
    out = child.communicate()[0]
    return child.returncode, out.decode()


def run(argv, cwd, is_shown):
    global steps_done
    steps_done += 1
    if victim == "update" and steps_done == step:
        os._exit(9)  # like `kill -9`: no `finally` runs
    if argv[0] == "systemctl":
        return systemctl(argv)
    is_next_git = victim == "git" and 0 < step <= steps_done
    if is_next_git or argv[1] == victim:
        steps_done = -sys.maxsize  # only this one
        return killed_git(argv, cwd)
    return command.run_command(argv, cwd, is_shown) if argv[0] == "git" else (0, "")


class Units:
    """The scheduler's view of the same units."""

    def states(self) -> dict[str, TaskState]:
        return {name: TaskState(True, state == "active") for name, state in read_units().items()}


command.platforms.current = lambda: "linux"
deps = command.Deps(run=run, scheduler=Units(), sync=lambda _root, _name: 0)
deps.is_inside, deps.settle_s, deps.steady_s, deps.stop_wait_s = (lambda: False), 0, 0, 0
sys.exit(command.run_update(root, False, True, deps))
