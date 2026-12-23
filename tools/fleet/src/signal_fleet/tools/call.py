"""Running another Signal tool of this checkout, for the modules beside this one."""

from pathlib import Path

from signal_fleet.machine.switches import Run
from signal_fleet.proc import Done, tool_argv

TIMEOUT_S = 600


def run_tool(
    root: Path,
    run: Run,
    tool: str,
    *args: str,
    stdin: bytes | None = None,
    timeout_s: float = TIMEOUT_S,
) -> Done:
    """Run `tool args` in the checkout at `root`. `stdin` may hold secrets.

    Raises:
        FleetError: uv is missing or the tool didn't finish in time.
    """
    return run(tool_argv(root, tool, *args), stdin=stdin, cwd=root, timeout_s=timeout_s)


def is_set_up(root: Path, tool: str) -> bool:
    """Whether the tool was installed here (it has a virtualenv)."""
    return (root / "tools" / tool / ".venv").is_dir()


def last_words(done: Done) -> str:
    """The end of what a failed tool said on stderr (never its stdout, which may hold secrets)."""
    return done.err.strip()[-500:] or f"exit {done.code}"
