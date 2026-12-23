"""Where everything is: the checkout, the home folder and the backup's own state.

Worked out from this file's place, so the tool backs up the checkout it runs from. Two
variables point it somewhere else, for tests and the restore drill.
"""

import os
import sys
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT_VARIABLE = "SIGNAL_BACKUP_REPO_ROOT"
HOME_VARIABLE = "SIGNAL_BACKUP_HOME"
# <repo>/tools/backup/src/signal_backup/paths.py
_PARENTS_TO_REPO = 4


@dataclass(frozen=True)
class BackupPaths:
    """The three folders everything else hangs off.

    Attributes:
        repo_root: The Signal checkout.
        home: The user's home folder.
        local_data: %LOCALAPPDATA%, or the XDG data home.
    """

    repo_root: Path
    home: Path
    local_data: Path

    @property
    def tool_dir(self) -> Path:
        """tools/backup in the checkout."""
        return self.repo_root / "tools" / "backup"

    @property
    def settings_file(self) -> Path:
        """backup.toml."""
        return self.tool_dir / "backup.toml"

    @property
    def state_dir(self) -> Path:
        """The owner-only folder with everything below."""
        return self.tool_dir / ".state"

    @property
    def repo(self) -> Path:
        """The local restic repo."""
        return self.state_dir / "repo"

    @property
    def bin_dir(self) -> Path:
        """The pinned programs."""
        return self.state_dir / "bin"

    @property
    def key_file(self) -> Path:
        """The repo's key."""
        return self.state_dir / "key.txt"

    @property
    def staging(self) -> Path:
        """Files built fresh for each snapshot."""
        return self.state_dir / "staging"

    @property
    def status_file(self) -> Path:
        """status.json, which the brief reads."""
        return self.state_dir / "status.json"

    @property
    def status_lock(self) -> Path:
        """Held around every read-then-write of status.json."""
        return self.state_dir / "status.lock"

    @property
    def run_state_file(self) -> Path:
        """run-state.json."""
        return self.state_dir / "run-state.json"

    @property
    def delivered_file(self) -> Path:
        """The manifest of the last snapshot that reached the target."""
        return self.state_dir / "delivered.json"

    @property
    def forgotten_file(self) -> Path:
        """Snapshot ids our retention named."""
        return self.state_dir / "forgotten.json"

    @property
    def readback_file(self) -> Path:
        """When each target file was last read back."""
        return self.state_dir / "readback.json"

    @property
    def sizes_file(self) -> Path:
        """Bytes per folder in the last run."""
        return self.state_dir / "sizes.json"

    @property
    def left_out_file(self) -> Path:
        """What the last snapshot left out, by reason."""
        return self.state_dir / "left-out.json"

    @property
    def lock_file(self) -> Path:
        """One run or restore at a time."""
        return self.state_dir / "backup.lock"

    @property
    def fetched_dir(self) -> Path:
        """Repos downloaded from the target."""
        return self.state_dir / "fetched"

    @property
    def restored_dir(self) -> Path:
        """Restored files."""
        return self.state_dir / "restored"

    @property
    def log_file(self) -> Path:
        """backup.log."""
        return self.state_dir / "backup.log"


def default_paths() -> BackupPaths:
    """The paths of this checkout and user, or of the folders the two variables name."""
    repo = os.environ.get(REPO_ROOT_VARIABLE)
    home = os.environ.get(HOME_VARIABLE)
    repo_root = Path(repo) if repo else Path(__file__).resolve().parents[_PARENTS_TO_REPO]
    home_dir = Path(home) if home else Path.home()
    return BackupPaths(repo_root, home_dir, _local_data(home_dir, overridden=bool(home)))


def _local_data(home: Path, overridden: bool) -> Path:
    """The per-user data folder. An overridden home brings its own, so tests never reach ours."""
    if sys.platform == "win32":
        variable, fallback = "LOCALAPPDATA", home / "AppData" / "Local"
    else:
        variable, fallback = "XDG_DATA_HOME", home / ".local" / "share"
    value = "" if overridden else os.environ.get(variable, "")
    return Path(value) if value else fallback


def is_unasked_worktree(paths: BackupPaths) -> bool:
    """Whether this is a linked git worktree nobody pointed us at: it isn't what to back up."""
    return not os.environ.get(REPO_ROOT_VARIABLE) and (paths.repo_root / ".git").is_file()
