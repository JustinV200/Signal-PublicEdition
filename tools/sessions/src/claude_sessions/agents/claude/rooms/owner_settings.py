"""read_owner_settings: the parts of the owner's user settings that protect them, for room sessions.

A room session answers other people, so it never loads the owner's user settings
(role_options.py). build_options (options.py) puts the parts that protect the owner in the room
session's flag settings: the permission rules that refuse a tool call or force a dialog, the
shell sandbox (sandbox.py), and the switches in restrictions.py. Everything else stays behind.

Flag settings don't live in the owner's config folder, so a path in them that is relative to
that folder would point somewhere else and guard nothing. Those are made absolute here.
"""

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from claude_sessions.agents.claude.rooms.restrictions import (
    permission_restrictions,
    restrictions,
)
from claude_sessions.agents.claude.rooms.sandbox import room_sandbox
from claude_sessions.agents.claude.rooms.values import json_object, rule_folder, strings

# The CLI's own override for where ~/.claude is.
CONFIG_DIR_ENV = "CLAUDE_CONFIG_DIR"
# A file rule whose path starts with one slash: relative to the settings file's folder. Two
# slashes, "~/" and a drive are absolute, and a bare path is relative to the session's cwd.
# Other tools' rules (Bash(/usr/bin/x *)) hold a command, not a path.
_ROOTED_RULE = re.compile(r"(Read|Edit|Write|NotebookEdit|Glob|Grep)\([/\\](?![/\\])(.*)\)", re.S)


@dataclass(frozen=True)
class OwnerSettings:
    """What a room session carries over from the owner's user settings.

    Attributes:
        deny: Permission rules that refuse a call.
        ask: Permission rules that always show the owner's dialog.
        sandbox: The `sandbox` object; empty when the owner has none.
        permission_switches: The other restricting keys of `permissions`.
        switches: The restricting top-level settings.
    """

    deny: list[str] = field(default_factory=list)
    ask: list[str] = field(default_factory=list)
    sandbox: dict[str, Any] = field(default_factory=dict)
    permission_switches: dict[str, Any] = field(default_factory=dict)
    switches: dict[str, Any] = field(default_factory=dict)


def read_owner_settings() -> OwnerSettings:
    """The owner's own guards, from their user settings file.

    A missing or blank file counts as no settings, as it does for the CLI.

    Raises:
        ValueError: The file can't be read or is malformed. The room session then mustn't
            start, because a guard the owner relies on might be missing.
    """
    folder = Path(os.environ.get(CONFIG_DIR_ENV) or Path.home() / ".claude").absolute()
    path = folder / "settings.json"
    try:
        text = path.read_text(encoding="utf-8-sig")
        settings = json.loads(text) if text.strip() else {}
    except FileNotFoundError:
        return OwnerSettings()
    except (OSError, ValueError) as error:
        raise ValueError(f"can't read {path}: {error}") from error
    settings = json_object(settings, "the settings", path)
    permissions = json_object(settings.get("permissions", {}), "permissions", path)
    sandbox = json_object(settings.get("sandbox", {}), "sandbox", path)
    try:
        switches = restrictions(settings)
    except ValueError as error:
        raise ValueError(f"{path}: {error}") from error
    return OwnerSettings(
        deny=[_absolute_rule(rule, folder) for rule in _rules(permissions, "deny", path)],
        ask=[_absolute_rule(rule, folder) for rule in _rules(permissions, "ask", path)],
        sandbox=room_sandbox(sandbox, folder, path),
        permission_switches=permission_restrictions(permissions),
        switches=switches,
    )


def _rules(permissions: dict[str, Any], kind: str, path: Path) -> list[str]:
    """One kind's rules; ValueError when they aren't a list of strings."""
    return strings(permissions.get(kind, []), f"permissions.{kind}", path)


def _absolute_rule(rule: str, folder: Path) -> str:
    """The rule, with a path relative to the config folder made absolute ("//" + path)."""
    rooted = _ROOTED_RULE.fullmatch(rule)
    if rooted is None:
        return rule
    return f"{rooted[1]}({rule_folder(folder)}/{rooted[2]})"
