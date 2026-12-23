"""popen_detached on Linux: start the command as a systemd user unit of its own.

A child started from the keeper's unit would die with the unit, so a background daemon
(the whiteboard) gets its own transient unit instead.
"""

import shutil
import uuid
from pathlib import Path
from typing import BinaryIO

from sleepmode.shared.units import run_unit


def popen_detached(
    command: list[str], flags: int, cwd: Path, output: BinaryIO | None = None
) -> None:
    """Start command as its own transient unit.

    Args:
        command: An argv list; command[0] is looked up on PATH.
        flags: Windows creation flags; ignored here.
        cwd: The working directory.
        output: An open binary file the unit appends stdout and stderr to (by its name);
            None discards them.

    Raises:
        OSError: The program isn't on PATH, or systemd-run refused.
    """
    program = shutil.which(command[0])
    if program is None:
        raise FileNotFoundError(f"{command[0]} isn't on PATH")
    target = "null" if output is None else f"append:{output.name}"
    run_unit(
        f"signal-detached-{Path(program).name}-{uuid.uuid4().hex[:8]}",
        [program, *command[1:]],
        cwd=cwd,
        properties=(f"StandardOutput={target}", f"StandardError={target}"),
    )
