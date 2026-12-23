"""The three governed browser profiles and where their files and records live.

Only these three config files are governed by the approved-rules record; any other
`--config` path loads as before. RulesFiles takes the tool root so tests use tmp_path.
"""

from dataclasses import dataclass
from pathlib import Path

from browser_tool.config import TOOL_ROOT

PROFILES = {
    "desktop": "browser.toml",
    "jobs": "browser-jobs.toml",
    "docker": "browser-docker.toml",
}
# Shown when a profile's file doesn't exist and can't be created from the page.
NOT_SET_UP_WORDS = {
    "jobs": "Not set up yet: the job runner's setup creates browser-jobs.toml",
    "docker": "Not set up yet: set up the container browser first (Settings > Tools > Browser)",
}
DESKTOP_PROFILE = "desktop"


@dataclass(frozen=True)
class RulesFiles:
    """Where the rule files live, under `tool_root` (tools/browser)."""

    tool_root: Path = TOOL_ROOT

    def config_path(self, profile: str) -> Path:
        """The profile's live TOML file."""
        return self.tool_root / PROFILES[profile]

    def record_path(self, profile: str) -> Path:
        """The profile's approved-rules record."""
        return self.tool_root / ".state" / "approved-rules" / f"{profile}.json"

    def lock_path(self) -> Path:
        """The lock every record and config write takes."""
        return self.tool_root / ".state" / "approved-rules" / "write.lock"

    def example_path(self) -> Path:
        """browser.example.toml: the template for a missing desktop file; never written."""
        return self.tool_root / "browser.example.toml"


def profile_for_path(path: Path | None, files: RulesFiles) -> str | None:
    """The profile `path` is, or None when it isn't one of the three governed files.

    Args:
        path: The `--config` value; None means the desktop file. Relative paths
            resolve against the current directory, as the server's argparse path does.
        files: Where the three files are.
    """
    if path is None:
        return DESKTOP_PROFILE
    resolved = Path(path).resolve()
    for profile in PROFILES:
        if resolved == files.config_path(profile).resolve():
            return profile
    return None
