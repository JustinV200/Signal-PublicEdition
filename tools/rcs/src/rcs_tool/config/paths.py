"""StatePaths: where rcs keeps its state, under tools/rcs/.state/ (gitignored).

The tool folder comes from this file's place in the repo
(tools/rcs/src/rcs_tool/config/paths.py), which holds because uv installs the
project in editable mode. Tests pass their own StatePaths.
"""

from dataclasses import dataclass
from pathlib import Path

# parents: [0] config, [1] rcs_tool, [2] src, [3] tools/rcs
TOOL_ROOT: Path = Path(__file__).resolve().parents[3]
# The repo root: the fast path's working directory, and where main_link finds tools/sessions.
REPO_ROOT: Path = TOOL_ROOT.parents[1]
DEFAULT_STATE_DIR: Path = TOOL_ROOT / ".state"


@dataclass(frozen=True)
class StatePaths:
    """Every file rcs reads or writes.

    Attributes:
        state_dir: The folder holding them all.
    """

    state_dir: Path = DEFAULT_STATE_DIR

    @property
    def config(self) -> Path:
        """Per-machine settings (optional; defaults apply without it)."""
        return self.state_dir / "rcs.toml"

    @property
    def store(self) -> Path:
        """gmcli's --store: the Google session, the SQLite archive and media. Owner-only ACL."""
        return self.state_dir / "gmcli"

    @property
    def session(self) -> Path:
        """gmcli's pairing (Google cookies and keys). rcs only checks that it exists."""
        return self.store / "session.json"

    @property
    def database(self) -> Path:
        """gmcli's SQLite archive, read directly (read-only) by the daemon's watcher."""
        return self.store / "gmcli.db"

    @property
    def sync_log(self) -> Path:
        """`gmcli sync --follow` output from its latest start. Inside the store for its ACL."""
        return self.store / "sync.log"

    @property
    def watermark(self) -> Path:
        """The archive position of the newest message the watcher has handled."""
        return self.state_dir / "watermark.json"

    @property
    def health(self) -> Path:
        """Which health alerts are raised, and since when the phone has been unreachable."""
        return self.state_dir / "health.json"

    @property
    def heartbeat(self) -> Path:
        """The running daemon's pid and last beat, for status."""
        return self.state_dir / "daemon.json"

    @property
    def daemon_log(self) -> Path:
        """Supervisor and watcher events, never message text."""
        return self.state_dir / "daemon.log"

    @property
    def owner(self) -> Path:
        """The owner channel's conversation id, set by `rcs owner set-channel`."""
        return self.state_dir / "owner.json"

    @property
    def sent_ids(self) -> Path:
        """The sent-ids ledger: every rcs send, before and after its echo."""
        return self.state_dir / "sent_ids.jsonl"

    @property
    def sends(self) -> Path:
        """Every rcs_send / rcs_send_new attempt: masked recipient, capped copy, result."""
        return self.state_dir / "sends.jsonl"

    @property
    def owner_inbox(self) -> Path:
        """Owner commands waiting for an answer, kept across daemon restarts."""
        return self.state_dir / "owner_inbox.json"

    @property
    def notify(self) -> Path:
        """`rcs notify`'s state: the hourly send times, the merge buffer, the held count."""
        return self.state_dir / "notify.json"

    @property
    def jobs(self) -> Path:
        """Live `[Signal text]` job ids and their expiry (rcs_notify reply=True)."""
        return self.state_dir / "jobs.json"

    @property
    def lock(self) -> Path:
        """The one writer lock for rcs state: the watermark, owner.json, the ledger, the
        inbox, notify.json and jobs.json."""
        return self.state_dir / "rcs.lock"

    @property
    def daemon_lock(self) -> Path:
        """Held for the daemon's lifetime, so a second daemon refuses to start."""
        return self.state_dir / "daemon.lock"
