"""pdeathsig_cli_path: the cli_path that makes claude die with the sessions daemon (POSIX).

The SDK runs cli_path as the executable, so this writes a tiny sh launcher
into the state folder that runs pdeathsig_exec.py, which arms the kernel's
parent-death signal and execs the real claude. The daemon's pid travels in an
environment variable (see pdeathsig_exec.py), set by build_options, so the wrapper can
detect a daemon that died before it armed the signal.
"""

import shlex
import sys
from pathlib import Path

from claude_agent_sdk._internal.transport.subprocess_cli import SubprocessCLITransport
from claude_agent_sdk.types import ClaudeAgentOptions

from claude_sessions.config.paths import DEFAULT_STATE_DIR

EXEC_SCRIPT = Path(__file__).with_name("pdeathsig_exec.py")
LAUNCHER_NAME = "claude-pdeathsig.sh"
LAUNCHER_MODE = 0o700


def pdeathsig_cli_path(state_dir: Path = DEFAULT_STATE_DIR) -> str | None:
    """Write (if changed) the launcher and return its path.

    Args:
        state_dir: Where the launcher lives (the tool's gitignored state folder).

    Returns:
        The launcher path, or None off Linux (Windows uses a job object; macOS has no prctl).

    Raises:
        CLINotFoundError: The real claude can't be found.
        OSError: The launcher can't be written.
    """
    if not sys.platform.startswith("linux"):
        return None
    # shortcut: _find_cli is the SDK's private lookup; replace it with our own
    # search if a new SDK version renames it.
    real_cli = SubprocessCLITransport("", ClaudeAgentOptions())._find_cli()
    script = (
        "#!/bin/sh\n"
        f"exec {shlex.quote(sys.executable)} -I {shlex.quote(str(EXEC_SCRIPT))} "
        f'{shlex.quote(real_cli)} "$@"\n'
    )
    path = state_dir / LAUNCHER_NAME
    if not path.exists() or path.read_text(encoding="utf-8") != script:
        state_dir.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix(".tmp")
        temp.write_text(script, encoding="utf-8")
        temp.chmod(LAUNCHER_MODE)
        temp.replace(path)  # atomic: a session starting now never sees a half-written file
    return str(path)
