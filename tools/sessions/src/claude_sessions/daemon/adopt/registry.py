"""Reads Claude Code's live-session registry: which sessions are open, and their inbox keys.

Every open Claude Code session (VS Code, a terminal, or a headless CLI,
including the daemon's own) writes `<config dir>/sessions/<pid>.json` with its
session id, folder, status ("busy"/"idle") and inbox address, and next to it
`<pid>.<sha256>.key` with the peer token a sender authenticates with. Files
outlive crashed processes and pids get reused, so an entry only counts when
its process is alive with the recorded start time (liveness.py). These files
are undocumented Claude Code internals;
`peerProtocol` is checked so a format change fails clearly instead of guessing.
"""

import json
import logging
import re
import sys
import uuid
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

from claude_sessions.daemon.adopt.errors import AdoptError
from claude_sessions.daemon.adopt.liveness import is_same_process
from claude_sessions.repos import default_projects_dir

logger = logging.getLogger(__name__)

# The registry lives beside the transcripts' projects/ folder, in the Claude config folder.
SESSIONS_DIR_NAME = "sessions"
ENTRY_SUFFIX = ".json"
SUPPORTED_PEER_PROTOCOL = 1
# The key file names the start time procStartFt on Windows and procStart on Linux
# (seen on Claude Code 2.1.341 and 2.1.347).
KEY_START_FIELDS = ("procStartFt", "procStart")
ENCODING = "utf-8"
# The only inbox a peer may open on Windows: a local named pipe. A `\\host\pipe\x`
# address would open an SMB connection and hand the peer token to that host.
# Claude Code uses `\\.\pipe\LOCAL\cc-msg-<hex>`, so a name may have several
# segments, but none may be `/`-split, hold a control character (a NUL makes the
# pipe open raise), or be exactly `.` or `..`: Windows resolves
# `\\.\pipe\..\UNC\host\pipe\x` to the remote `\\host\pipe\x`.
LOCAL_PIPE_PATTERN = re.compile(r"\\\\\.\\pipe(?:\\[^\\/\x00-\x1f]+)+")
PIPE_ROOT_SEGMENTS = 4  # "", "", ".", "pipe" before the pipe's own name.
DOT_SEGMENTS = frozenset({".", ".."})


@dataclass(frozen=True)
class LiveSession:
    """One registry entry: a Claude Code session open in some process.

    Attributes:
        pid: Its process id; with proc_start, what identifies it (pids get reused).
        proc_start: Its process start time as Claude Code records it (see liveness.py).
        session_id: Its current Claude session id (a /clear changes it).
        cwd: The folder it runs in.
        name: Its title, or "".
        status: "busy" while a turn runs, "idle" otherwise.
        entrypoint: What started it ("claude-vscode", "sdk-cli", ...).
        socket_path: Its inbox (a named pipe on Windows, a Unix socket on Linux).
        peer_protocol: The inbox protocol version it speaks.
    """

    pid: int
    proc_start: int
    session_id: str
    cwd: str
    name: str
    status: str
    entrypoint: str
    socket_path: str
    peer_protocol: int


def live_summary(live: LiveSession) -> dict[str, Any]:
    """What callers see of a live session (list_live): no inbox address or start time."""
    return {
        "pid": live.pid,
        "claude_session_id": live.session_id,
        "cwd": live.cwd,
        "name": live.name,
        "status": live.status,
        "entrypoint": live.entrypoint,
    }


def default_sessions_dir() -> Path:
    """The registry folder: $CLAUDE_CONFIG_DIR/sessions, or ~/.claude/sessions."""
    return default_projects_dir().parent / SESSIONS_DIR_NAME


def entry_path(sessions_dir: Path, pid: int) -> Path:
    """Where the session in process pid keeps its registry entry."""
    return sessions_dir / f"{pid}{ENTRY_SUFFIX}"


def read_entry(path: Path) -> LiveSession | None:
    """Parse one registry file, without checking that its process is alive.

    Args:
        path: A `<pid>.json` file.

    Returns:
        The entry, or None when the file doesn't exist (the session closed).

    Raises:
        ValueError: The file is malformed, or empty because it is mid-write; read it again later.
    """
    try:
        data = json.loads(path.read_text(encoding=ENCODING))
    except FileNotFoundError:
        return None
    except OSError as error:
        raise ValueError(f"can't read {path.name}: {error}") from error
    return _parse_entry(data, path.name)


def list_live_sessions(sessions_dir: Path) -> list[LiveSession]:
    """Every registry entry whose process is alive with the recorded start time.

    Unreadable, half-written and stale entries are skipped.

    Args:
        sessions_dir: The registry folder (default_sessions_dir()).

    Returns:
        The live sessions, in pid order.
    """
    live: list[LiveSession] = []
    for path in sorted(sessions_dir.glob(f"*{ENTRY_SUFFIX}")):
        try:
            entry = read_entry(path)
        except ValueError as error:
            logger.debug("Skipping registry file: %s", error)
            continue
        if entry is not None and is_same_process(entry.pid, entry.proc_start):
            live.append(entry)
    return sorted(live, key=lambda entry: entry.pid)


def find_live_session(
    sessions_dir: Path, pid: int | None = None, session_id: str | None = None
) -> LiveSession:
    """The live session with this pid or Claude session id.

    A session id matches only a live entry, never a stale file that shares it.

    Args:
        sessions_dir: The registry folder.
        pid: Its process id, or None.
        session_id: Its Claude session id, or None (exactly one of the two is given).

    Returns:
        The entry.

    Raises:
        AdoptError: Not exactly one of pid and session_id is given, no live
            session matches, or it speaks an unknown inbox protocol.
    """
    if (pid is None) == (session_id is None):
        raise AdoptError("adopt takes either a pid or a Claude session id.")
    for entry in list_live_sessions(sessions_dir):
        if entry.pid == pid or entry.session_id == session_id:
            if entry.peer_protocol != SUPPORTED_PEER_PROTOCOL:
                raise AdoptError(
                    "adopt: this Claude Code version's inbox changed "
                    f"(peerProtocol {entry.peer_protocol}); adopt needs an update"
                )
            return entry
    wanted = f"pid {pid}" if pid is not None else f"Claude session {session_id!r}"
    raise AdoptError(f"No open Claude Code session with {wanted}; list_live shows them.")


def read_peer_token(sessions_dir: Path, pid: int, proc_start: int) -> str:
    """The peer token for the session in process pid, from its `<pid>.<sha256>.key` file.

    The file's start time must match proc_start, so a stale key from an earlier
    process with the same pid is never used. The token is a secret: never log it.

    Args:
        sessions_dir: The registry folder.
        pid: The session's process id.
        proc_start: Its start time from the registry entry.

    Returns:
        The token.

    Raises:
        AdoptError: No readable key file matches.
    """
    for path in sessions_dir.glob(f"{pid}.*.key"):
        try:
            data = json.loads(path.read_text(encoding=ENCODING))
        except (OSError, ValueError):
            continue
        if not isinstance(data, dict) or _key_start(data) != proc_start:
            continue
        token = data.get("peerToken")
        if isinstance(token, str) and token:
            return token
    raise AdoptError(f"Claude Code session pid {pid} has no usable inbox key.")


def _key_start(data: dict[str, Any]) -> int | None:
    """The start time a key file records, as an int (it is a decimal string)."""
    for field_name in KEY_START_FIELDS:
        value = data.get(field_name)
        if isinstance(value, str) and value.isdigit():
            return int(value)
    return None


def _parse_entry(data: Any, file_name: str) -> LiveSession:
    """Check and convert one decoded registry file (procStart is a decimal string)."""
    if not isinstance(data, dict):
        raise ValueError(f"{file_name} isn't a JSON object")
    proc_start = data.get("procStart")
    texts = [data.get(key) for key in ("sessionId", "cwd", "messagingSocketPath")]
    is_pid_valid = isinstance(data.get("pid"), int) and not isinstance(data.get("pid"), bool)
    if not (is_pid_valid and isinstance(proc_start, str) and proc_start.isdigit()):
        raise ValueError(f"{file_name} has no usable pid or procStart")
    if not all(isinstance(text, str) and text for text in texts):
        raise ValueError(f"{file_name} lacks a session id, cwd or inbox address")
    # The id reaches a transcript glob and resume=, the address a pipe or socket open.
    if not _is_uuid(data["sessionId"]):
        raise ValueError(f"{file_name}'s session id isn't a UUID")
    if not _is_local_inbox(data["messagingSocketPath"]):
        raise ValueError(f"{file_name}'s inbox address isn't a local pipe or socket")
    return LiveSession(
        pid=data["pid"],
        proc_start=int(proc_start),
        session_id=data["sessionId"],
        cwd=data["cwd"],
        name=_text(data.get("name")),
        status=_text(data.get("status")),
        entrypoint=_text(data.get("entrypoint")),
        socket_path=data["messagingSocketPath"],
        peer_protocol=data.get("peerProtocol") if isinstance(data.get("peerProtocol"), int) else 0,
    )


def _is_uuid(value: str) -> bool:
    """True for a UUID in its canonical lowercase form, as Claude Code writes session ids."""
    try:
        return str(uuid.UUID(value)) == value
    except ValueError:
        return False


def _is_local_inbox(address: str) -> bool:
    """True for a local named pipe on Windows, or an absolute socket path elsewhere.

    Neither may hold a `.` or `..` segment, which could walk it somewhere else.
    """
    if sys.platform == "win32":
        is_pipe = LOCAL_PIPE_PATTERN.fullmatch(address)
        name_segments = address.split("\\")[PIPE_ROOT_SEGMENTS:]
        return bool(is_pipe) and DOT_SEGMENTS.isdisjoint(name_segments)
    path = PurePosixPath(address)
    return path.is_absolute() and DOT_SEGMENTS.isdisjoint(address.split("/"))


def _text(value: Any) -> str:
    """value when it is a string, else "" (optional registry fields)."""
    return value if isinstance(value, str) else ""
