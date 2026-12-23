"""Start a background process that outlives its starter: no window, own group, clean environment.

Used to start the console server (`console open`) and the voice hub
(`console hub start`). Both are often run from the orchestrator's Bash tool,
whose job object and Claude Code variables they must not inherit.

On POSIX it starts the child in its own session (start_new_session) and the flags below
are unused; under a systemd user service the child also gets a scope of its own.

Process flags as in tools/sessions' ipc/launcher.py: CREATE_NO_WINDOW |
CREATE_NEW_PROCESS_GROUP, trying CREATE_BREAKAWAY_FROM_JOB first so the child
leaves the starter's job object (which may kill the tree when the starter
exits); jobs that forbid breakaway refuse it, and then it starts without.
"""

import logging
import os
import shutil
import subprocess
from collections.abc import Mapping
from pathlib import Path
from typing import BinaryIO

CREATE_NEW_PROCESS_GROUP = 0x00000200
CREATE_BREAKAWAY_FROM_JOB = 0x01000000
CREATE_NO_WINDOW = 0x08000000
DETACHED_FLAGS = CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP
SCOPE_PROBE_TIMEOUT_S = 5.0

# Variables a parent Claude Code session sets for its children (as in tools/mail-digest's
# child_env.py). Passed on, they make the child act as that session's child: its inbox
# token, its session id. TODO: share one copy in packages/ with mail-digest.
INHERITED_SESSION_VARS = ("CLAUDECODE", "CLAUDE_PID", "MCP_CONNECTION_NONBLOCKING")
INHERITED_SESSION_PREFIXES = ("CLAUDE_CODE_", "CLAUDE_AGENT_SDK_")

log = logging.getLogger(__name__)


def clean_env(environ: Mapping[str, str]) -> dict[str, str]:
    """A copy of environ without a parent Claude session's variables."""
    return {
        name: value
        for name, value in environ.items()
        if name not in INHERITED_SESSION_VARS and not name.startswith(INHERITED_SESSION_PREFIXES)
    }


def spawn_detached(
    command: list[str],
    cwd: Path,
    log_file: BinaryIO,
    env: Mapping[str, str],
    *,
    require_scope: bool = False,
) -> subprocess.Popen[bytes]:
    """Start `command` in the background with stdout and stderr going to `log_file`.

    Args:
        command: The program and its arguments (no shell).
        cwd: Its working folder.
        log_file: An open binary file for its output.
        env: Its environment (usually clean_env(os.environ) plus extras).
        require_scope: Off Windows, start it only in a systemd scope of its own, for a child
            that must outlive this service. Without it a failed scope starts it plainly.

    Returns:
        The started process.

    Raises:
        OSError: It couldn't be started, or `require_scope` and no scope could be made.
    """
    if os.name != "nt":
        scoped = _own_scope(command, env)
        if require_scope and scoped == command:
            raise OSError(f"no systemd scope could be made, so {command[0]} wasn't started")
        # POSIX: a new session leaves the starter's process group and terminal.
        return _popen(scoped, cwd, log_file, env, 0)
    try:
        return _popen(command, cwd, log_file, env, DETACHED_FLAGS | CREATE_BREAKAWAY_FROM_JOB)
    except PermissionError:
        log.info("Job object refused breakaway; starting %s inside it", command[0])
        return _popen(command, cwd, log_file, env, DETACHED_FLAGS)


def _own_scope(command: list[str], env: Mapping[str, str]) -> list[str]:
    """`command`, in a systemd scope of its own when we run under a systemd user service.

    A child otherwise stays in the service's cgroup, so restarting the console stops it (the
    voice hub, say). `systemd-run --scope` execs the command, so the pid is the command's.
    A program that isn't there is left alone, so Popen still raises for it. When systemd-run
    can't make a scope (no user bus), the command is started plainly and that is logged.
    """
    systemd_run = shutil.which("systemd-run")
    if not os.environ.get("INVOCATION_ID") or systemd_run is None or not shutil.which(command[0]):
        return command
    scope = [systemd_run, "--user", "--scope", "--quiet", "--collect", "--"]
    if not _can_scope(scope, env):
        log.warning("systemd-run can't make a scope; starting %s without one", command[0])
        return command
    return [*scope, *command]


def _can_scope(scope: list[str], env: Mapping[str, str]) -> bool:
    """Try the scope on `true` first: a failing systemd-run would swallow the real command."""
    try:
        probe = subprocess.run(
            [*scope, "true"],
            env=dict(env),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=SCOPE_PROBE_TIMEOUT_S,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return probe.returncode == 0


def _popen(
    command: list[str], cwd: Path, log_file: BinaryIO, env: Mapping[str, str], flags: int
) -> subprocess.Popen[bytes]:
    return subprocess.Popen(
        command,
        cwd=cwd,
        env=dict(env),
        stdin=subprocess.DEVNULL,
        stdout=log_file,
        stderr=subprocess.STDOUT,
        # Nonzero creationflags raise ValueError on POSIX, which has start_new_session instead.
        **({"creationflags": flags} if os.name == "nt" else {"start_new_session": True}),
        close_fds=True,
    )
