"""Whether the container browser's image is built, from `docker image inspect` (4 s cap).

Only asked when `docker` is on PATH. Reads one line of output (the image's created time);
nothing is started, pulled or built.
"""

import shutil
from typing import Any

from signal_console.server.tool_pages.frame import ToolReadError, last_line, run_tool_cli

IMAGE = "signal-browser:latest"
INSPECT_TIMEOUT_S = 4.0
NOT_RUNNING_MARKERS = ("error during connect", "Cannot connect", "pipe")
NOT_RUNNING_WORDS = "Docker Desktop isn't running, so the image can't be checked"


def _state(image: str, detail: str | None = None, built_at: str | None = None) -> dict[str, Any]:
    return {"image": image, "built_at": built_at, "detail": detail}


async def image_state() -> dict[str, Any]:
    """`{image, built_at, detail}`; `image` is a short state word (built, not built, ...)."""
    if shutil.which("docker") is None:
        return _state("no docker", "Docker not found")
    argv = ["docker", "image", "inspect", IMAGE, "--format", "{{.Created}}"]
    try:
        result = await run_tool_cli(argv, timeout_s=INSPECT_TIMEOUT_S)
    except ToolReadError as error:
        return _state("unknown", error.words)
    if result.code == 0:
        return _state("built", built_at=result.stdout.strip() or None)
    if "No such image" in result.stderr:
        return _state("not built")
    if any(marker in result.stderr for marker in NOT_RUNNING_MARKERS):
        return _state("docker not running", NOT_RUNNING_WORDS)
    return _state("unknown", last_line(result.stderr) or "docker image inspect failed")
