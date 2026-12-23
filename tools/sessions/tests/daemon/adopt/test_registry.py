"""The live-session registry: only entries whose process is alive with its start time count."""

import os
import sys
from pathlib import Path

import psutil
import pytest
from support.live_claude import PEER_TOKEN, UNUSED_INBOX, LiveEntry, proc_start_of

from claude_sessions.daemon.adopt import AdoptError, list_live_sessions
from claude_sessions.daemon.adopt.registry import entry_path, read_entry, read_peer_token

# Far above any pid Windows or Linux hands out, so nothing runs under it.
DEAD_PID = 4_194_300
HOUR_S = 3600.0
GOOD_SESSION_ID = "0b3f5a52-8a4e-4f7c-9d61-2f0c1e7a9b10"


def test_only_a_live_process_with_its_start_time_is_listed(tmp_path: Path) -> None:
    assert not psutil.pid_exists(DEAD_PID)
    live = LiveEntry(tmp_path, tmp_path, UNUSED_INBOX).write()
    LiveEntry(tmp_path, tmp_path, UNUSED_INBOX, pid=DEAD_PID, proc_start=1).write()
    # A reused pid: the parent process is alive, but its entry is from an earlier process.
    parent = os.getppid()
    LiveEntry(
        tmp_path, tmp_path, UNUSED_INBOX, pid=parent, proc_start=proc_start_of(parent, -HOUR_S)
    ).write()
    (tmp_path / "77.json").write_text("", encoding="utf-8")  # Caught mid-write.

    assert [entry.session_id for entry in list_live_sessions(tmp_path)] == [live.session_id]


def test_the_peer_token_needs_a_key_with_the_same_start_time(tmp_path: Path) -> None:
    entry = LiveEntry(tmp_path, tmp_path, UNUSED_INBOX).write()
    proc_start = proc_start_of(entry.pid)

    assert read_peer_token(tmp_path, entry.pid, proc_start) == PEER_TOKEN
    with pytest.raises(AdoptError, match="no usable inbox key"):
        read_peer_token(tmp_path, entry.pid, proc_start + 1)


ON_WINDOWS = pytest.mark.skipif(sys.platform != "win32", reason="Windows named pipes")
ON_POSIX = pytest.mark.skipif(sys.platform == "win32", reason="POSIX socket paths")


@pytest.mark.parametrize(
    ("session_id", "socket_path", "is_valid"),
    [
        (GOOD_SESSION_ID, UNUSED_INBOX, True),
        # The shape real Claude Code entries use.
        pytest.param(
            GOOD_SESSION_ID,
            r"\\.\pipe\LOCAL\cc-msg-1112fe2514eb629b437d9c86ceb2e50d",
            True,
            marks=ON_WINDOWS,
        ),
        pytest.param(
            GOOD_SESSION_ID,
            "/tmp/claude/cc-msg-1112fe2514eb629b437d9c86ceb2e50d.sock",
            True,
            marks=ON_POSIX,
        ),
        # The id reaches a transcript glob and resume=.
        ("*", UNUSED_INBOX, False),
        ("../../escape", UNUSED_INBOX, False),
        # A remote pipe would send the peer token over SMB; a relative path isn't ours either.
        (GOOD_SESSION_ID, r"\\evil-host\pipe\claude", False),
        # Windows resolves both of these to \\.\UNC\evil-host\pipe\x, a remote pipe.
        (GOOD_SESSION_ID, r"\\.\pipe\..\UNC\evil-host\pipe\x", False),
        (GOOD_SESSION_ID, r"\\.\pipe\../UNC/evil-host/pipe/x", False),
        (GOOD_SESSION_ID, r"\\.\pipe\LOCAL\..\..\UNC\h\s", False),
        # A NUL made the pipe open raise ValueError instead of failing cleanly.
        (GOOD_SESSION_ID, "\\\\.\\pipe\\LOCAL\\cc\x00msg", False),
        (GOOD_SESSION_ID, "relative/inbox.sock", False),
        (GOOD_SESSION_ID, "/tmp/../elsewhere/inbox.sock", False),
    ],
)
def test_an_entry_needs_a_uuid_session_id_and_a_local_inbox(
    tmp_path: Path, session_id: str, socket_path: str, is_valid: bool
) -> None:
    entry = LiveEntry(tmp_path, tmp_path, socket_path, session_id=session_id).write()
    path = entry_path(tmp_path, entry.pid)

    if is_valid:
        assert read_entry(path).session_id == session_id
    else:
        with pytest.raises(ValueError):
            read_entry(path)
