"""Running other programs: no shell, no window, and nothing of their input or output in errors."""

import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from signal_fleet.errors import FleetError


@dataclass(frozen=True)
class Done:
    """A finished program: its exit code, raw stdout and stderr as text."""

    code: int
    out: bytes
    err: str


def run_program(
    argv: Sequence[str],
    *,
    stdin: bytes | None = None,
    cwd: Path | None = None,
    timeout_s: float,
) -> Done:
    """Run `argv` to its end. `stdin` may be a secret; None connects stdin to nothing.

    Raises:
        FleetError: the program is missing or didn't finish in `timeout_s`. The message holds
            the program's name only, never its input or output.
    """
    feed = {"stdin": subprocess.DEVNULL} if stdin is None else {"input": stdin}
    try:
        result = subprocess.run(
            list(argv),
            **feed,
            cwd=cwd,
            capture_output=True,
            timeout=timeout_s,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            check=False,
        )
    except subprocess.TimeoutExpired:
        # `from None`: the original error carries the captured output.
        raise FleetError(f"{argv[0]} didn't finish in {timeout_s:.0f} seconds") from None
    except OSError as error:
        raise FleetError(f"couldn't run {argv[0]}: {error.strerror}") from None
    return Done(result.returncode, result.stdout, result.stderr.decode("utf-8", "replace"))


def tool_argv(root: Path, tool: str, *args: str) -> list[str]:
    """The command line that runs another Signal tool of the checkout at `root`."""
    return ["uv", "run", "--project", str(root / "tools" / tool), "--frozen", tool, *args]
