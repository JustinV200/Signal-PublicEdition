"""The Browser page's data: `browser-rules show`, `browser.toml`, the downloads and cookie files.

`view` says what Claude may open (the rules in force and the config check, from one `show`) and
what it saved. It reads the downloads' names, sizes and times and the cookie file's size and
time: never a file's bytes, and nothing is opened. Each read after the first writes a row for
every new download and for a changed cookie file.
"""

import asyncio
from pathlib import Path
from typing import Any

from signal_console.server.tool_pages.desk._shared import (
    iso_mtime,
    list_files,
    repo_path,
    size_words,
)
from signal_console.server.tool_pages.desk.browser.config import DEFAULTS, read_config
from signal_console.server.tool_pages.desk.browser.docker import image_state
from signal_console.server.tool_pages.desk.browser.rules import show_rules
from signal_console.server.tool_pages.frame import ProviderContext, ToolReadError
from signal_console.server.tool_pages.read_cache import MinuteCache

TOOL = "browser"
DESKTOP_PROFILE = "desktop"
BROWSER_DIR = ("tools", "browser")
CONFIG_NAME = "browser.toml"
DOCKER_CONFIG_NAME = "browser-docker.toml"
MAX_DOWNLOADS = 200
MAX_ACTIVITY_ROWS = 10
# (folder, what it is for), in the order Advanced shows them.
PROFILES = (
    (".profile", "desktop"),
    (".profile-jobs", "jobs runner"),
    (".profile-checker", "visit checker"),
)


async def _show_desktop() -> dict[str, Any]:
    """`browser-rules show` for the desktop profile (the rules, what's held back, the check)."""
    return await show_rules(DESKTOP_PROFILE)


def _stat_facts(path: Path) -> dict[str, Any] | None:
    """The size and modified time of a file (never its bytes); None when it isn't there."""
    try:
        size = path.stat().st_size
    except OSError:
        return None
    return {"bytes": size, "modified": iso_mtime(path)}


class BrowserProvider:
    """Provides the Browser page."""

    tool = TOOL

    def __init__(self) -> None:
        # (name, modified) of each download last served, and the cookie file's time then;
        # `_seen` is None until the first read (the baseline).
        self._seen: set[tuple[str, str]] | None = None
        self._cookie_modified: str | None = None
        # `browser-rules show` once a minute, shared by the page poll and the tab badge.
        self._rules_cache: MinuteCache[dict[str, Any]] = MinuteCache()

    def invalidate_rules(self) -> None:
        """Drop the held `show`: a write must not hide behind S6's minute cache."""
        self._rules_cache = MinuteCache()

    async def _read_rules(
        self, ctx: ProviderContext
    ) -> tuple[dict[str, Any] | None, dict[str, Any]]:
        """(the show JSON or None, the check): a failed `show` reads as not ok with no rules."""
        try:
            shown = await self._rules_cache.get(ctx.now(), _show_desktop)
        except ToolReadError as error:
            return None, {"ok": False, "words": error.words, "fix": None}
        return shown, shown["check"]

    async def view(self, ctx: ProviderContext) -> dict[str, Any]:
        """The 2.4 view."""
        browser_dir = ctx.repo_root.joinpath(*BROWSER_DIR)
        (rules, check), (config, _) = await asyncio.gather(
            self._read_rules(ctx),
            asyncio.to_thread(read_config, browser_dir / CONFIG_NAME),
        )
        shown = config or DEFAULTS
        folder = browser_dir / shown["downloads"]["folder"]
        files, total = await asyncio.to_thread(list_files, folder, None, MAX_DOWNLOADS)
        cookies = _stat_facts(browser_dir / shown["browser"]["cookie_file"])
        self._record(ctx, files, cookies)
        return {
            "check": check,
            "rules": rules,
            "downloads": {
                "enabled": config and config["downloads"]["enabled"],
                "folder": repo_path(ctx.repo_root, folder),
                "total": total,
                "files": files,
            },
            "cookies": cookies,
        }

    async def advanced(self, ctx: ProviderContext) -> dict[str, Any]:
        """The 2.4 advanced part: the rest of the config, the profiles, the container image."""
        browser_dir = ctx.repo_root.joinpath(*BROWSER_DIR)
        config, _ = await asyncio.to_thread(read_config, browser_dir / CONFIG_NAME)
        shown = config or DEFAULTS
        docker = await image_state()
        cookie_path = browser_dir / shown["browser"]["cookie_file"]
        return {
            "duo": config and dict(config["duo"]),
            "profiles": [
                {
                    "folder": repo_path(ctx.repo_root, browser_dir / name),
                    "use": use,
                    "present": (browser_dir / name).is_dir(),
                }
                for name, use in PROFILES
            ],
            "cookie_file": repo_path(ctx.repo_root, cookie_path),
            "cookies": _stat_facts(cookie_path),
            "docker": {
                "config_present": (browser_dir / DOCKER_CONFIG_NAME).is_file(),
                **docker,
            },
            "config_file": repo_path(ctx.repo_root, browser_dir / CONFIG_NAME),
            "downloads_folder": repo_path(
                ctx.repo_root, browser_dir / shown["downloads"]["folder"]
            ),
        }

    def _record(
        self, ctx: ProviderContext, files: list[dict[str, Any]], cookies: dict[str, Any] | None
    ) -> None:
        """Write rows for new downloads and a changed cookie file (the first read is a baseline)."""
        cookie_modified = cookies["modified"] if cookies else None
        if self._seen is not None:
            fresh = [f for f in files if (f["name"], f["modified"]) not in self._seen]
            for file in fresh[:MAX_ACTIVITY_ROWS]:
                ctx.activity.record(
                    "download", f"saved {file['name']} ({size_words(file['bytes'])})"
                )
            if cookie_modified and cookie_modified != self._cookie_modified:
                ctx.activity.record("cookies", "saved cookies written on a clean close")
        self._seen = {(f["name"], f["modified"]) for f in files}
        self._cookie_modified = cookie_modified


PROVIDER = BrowserProvider()
