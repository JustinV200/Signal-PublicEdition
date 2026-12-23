"""Where skills live (repo, user, installed plugins) and reading each into catalog rows."""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from signal_console.skills.catalog.frontmatter import (
    clean_description,
    parse_frontmatter,
    plain_line,
    skill_summary,
    strip_tags,
)

SKILL_FILE = "SKILL.md"
# A SKILL.md is read up to this size; the rest is ignored (a 5 MB file can't stall the list).
MAX_READ_BYTES = 64 * 1024
# A raw name is cut to this before any check (a valid name is at most 64), and its
# cleaned display text to MAX_DISPLAY_NAME, so a hostile name can't flood the page.
MAX_RAW_NAME = 200
MAX_DISPLAY_NAME = 80
REPO_SOURCE = "repo"
USER_SOURCE = "user"


@dataclass(frozen=True)
class SkillSource:
    """One folder of skills: `root/<skill>/SKILL.md`. `label` is the source in text."""

    label: str
    root: Path


def default_sources(repo_root: Path, home: Path) -> list[SkillSource]:
    """The repo's, the user's and every installed plugin's skills folders."""
    sources = [
        SkillSource(REPO_SOURCE, repo_root / ".claude" / "skills"),
        SkillSource(USER_SOURCE, home / ".claude" / "skills"),
    ]
    index = home / ".claude" / "plugins" / "installed_plugins.json"
    return sources + _plugin_sources(index, home / ".claude" / "settings.json")


def read_source(source: SkillSource) -> list[dict[str, Any]]:
    """Rows (name, description, source, path) for each skill folder under the source."""
    try:
        folders = sorted(p for p in source.root.iterdir() if p.is_dir() and not _is_link(p))
    except OSError:
        return []
    rows = []
    for folder in folders:
        row = _read_skill(folder, source.label)
        if row:
            rows.append(row)
    return rows


def _read_skill(folder: Path, label: str) -> dict[str, Any] | None:
    """One row, or None when the folder has no readable SKILL.md."""
    skill_file = folder / SKILL_FILE
    try:
        if _is_link(skill_file):
            return None
        with skill_file.open("rb") as handle:
            text = handle.read(MAX_READ_BYTES).decode("utf-8", errors="replace")
    except OSError:
        return None
    fields = parse_frontmatter(text)
    raw_name = (fields.get("name") or folder.name)[:MAX_RAW_NAME]
    summary, from_description = skill_summary(fields)
    return {
        # `name` is cleaned for display only; names.mark_names checks `raw_name` and drops it.
        "name": plain_line(strip_tags(raw_name))[:MAX_DISPLAY_NAME],
        "raw_name": raw_name,
        "description": clean_description(fields.get("description", "")),
        "summary": summary,
        "summaryFromDescription": from_description,
        "source": label,
        "path": str(folder),
    }


def _is_link(path: Path) -> bool:
    """A symlink or a Windows junction (neither is followed: it could point anywhere)."""
    return path.is_symlink() or path.is_junction()


def _disabled_plugins(settings: Path) -> set[str]:
    """Plugin ids `enabledPlugins` in the user's settings.json sets to false (none if absent)."""
    try:
        enabled = json.loads(settings.read_text(encoding="utf-8")).get("enabledPlugins", {})
    except (OSError, ValueError, AttributeError):
        return set()
    return {k for k, v in enabled.items() if v is False} if isinstance(enabled, dict) else set()


def _plugin_sources(index: Path, settings: Path) -> list[SkillSource]:
    """A source per enabled installed plugin, from Claude Code's installed_plugins.json."""
    try:
        plugins = json.loads(index.read_text(encoding="utf-8")).get("plugins", {})
    except (OSError, ValueError, AttributeError):
        return []
    disabled = _disabled_plugins(settings)
    sources = []
    for plugin_id, installs in plugins.items() if isinstance(plugins, dict) else []:
        if plugin_id in disabled:
            continue
        if isinstance(installs, dict):  # a single install, not a list
            installs = [installs]
        for install in installs if isinstance(installs, list) else []:
            path = install.get("installPath") if isinstance(install, dict) else None
            if isinstance(path, str):
                sources.append(SkillSource(f"plugin {plugin_id}", Path(path) / "skills"))
    return sources
