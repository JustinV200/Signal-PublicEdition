"""Run a setup call at low priority, so a refresh nobody waits on never slows the machine."""

import shutil
import subprocess
import sys

# Windows only (the attribute doesn't exist elsewhere, where it is never used).
BELOW_NORMAL = getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0)
NICE_LEVEL = "10"


def low_priority(
    argv: list[str], is_background: bool, platform: str = sys.platform
) -> tuple[list[str], dict[str, int]]:
    """The argv and extra `create_subprocess_exec` keywords to run `argv` at low priority.

    Not a background call: unchanged. Windows: the below-normal priority class, which uv,
    python and every verify child inherit when they give none. Elsewhere: `nice -n 10` in
    front of the program, when `nice` exists.
    """
    if not is_background:
        return argv, {}
    if platform == "win32":
        return argv, {"creationflags": BELOW_NORMAL}
    nice = shutil.which("nice")
    return ([nice, "-n", NICE_LEVEL, *argv] if nice else argv), {}
