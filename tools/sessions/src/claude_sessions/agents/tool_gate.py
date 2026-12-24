"""ToolGate: whether an agent's tool call may run, for CLIs that only ask (OpenCode, Codex).

Claude has its limits built into the CLI (claude/role_options.py, its deny rules and
acceptEdits). Another CLI is told to ask for everything, and every ask comes here. The
call is given in Claude's terms (Bash, Read, Edit with file_path, mcp__server__tool).
The order of the checks is the point: role limits, then room rules, then secrets, then
the permission mode, then what runs unasked (a file read or accepted edit inside the
folder, an auto-approved MCP tool), and only then the owner. Any error refuses. One
read comes before the secrets check: the agent's own saved command output. A command that
only reads (read_only, local/readers.py) runs unasked in every mode, and is the one kind
of command a private job without the shell may still run.
"""

import asyncio
import dataclasses
import logging
import os
from pathlib import Path

from claude_sessions.agents.adapter import CallLogger, LaunchSpec, ToolCall, ToolCallDecider
from claude_sessions.agents.claude.rooms.room_calls import room_input_refusal
from claude_sessions.agents.local import is_reader
from claude_sessions.agents.secret_paths import (
    is_private_path,
    is_private_spelled,
    is_secret_path,
    secret_word,
)
from claude_sessions.models.abliterated.limits import limits_now
from claude_sessions.read_only import ListedCommands
from claude_sessions.roles import READ_ONLY_AGENT, ROOM_ROLES, RoleLimits

logger = logging.getLogger(__name__)

READ_TOOLS = ("Read", "Glob")
EDIT_TOOLS = ("Edit", "Write")
_WRITING_TOOLS = (*EDIT_TOOLS, "Bash")
# Files that change what some program runs or is told: an edit of one asks even in
# acceptEdits. Folders (anywhere in the path), then file names; both in lower case.
ASKED_FOLDERS = frozenset({".git", ".claude", ".opencode", ".codex", ".agents"})
ASKED_FILES = frozenset(
    {
        "agents.md",
        "agents.override.md",
        "claude.md",
        "claude.local.md",
        ".mcp.json",
        "opencode.json",
        "opencode.jsonc",
        ".envrc",
        ".profile",
        ".bashrc",
        ".bash_profile",
        ".bash_login",
        ".bash_logout",
        ".zshrc",
        ".zshenv",
        ".zprofile",
        ".zlogin",
    }
)
SECRET_REFUSED = "Commands that name a secret file are refused. Use plain rg."


class ToolGate:
    """The gate of one session."""

    def __init__(
        self,
        spec: LaunchSpec,
        limits: RoleLimits,
        decide: ToolCallDecider,
        log_call: CallLogger | None,
        own_output: Path | None = None,
        listed: ListedCommands | None = None,
    ) -> None:
        """Hold the session's launch, its role's limits, and how to ask and record.

        own_output is this agent's folder of saved command output, with no links in it.
        listed is the owner's list of read-only commands. Given only by a CLI that has no
        sandbox or read-only commands of its own, and that says so in the call's title when
        a command doesn't run in the agent's folder itself.
        """
        self._listed = listed
        self._own_output = own_output
        self._spec = spec
        self._limits = limits
        self._decide = decide
        self._log_call = log_call

    async def allows(self, call: ToolCall, paths: tuple[Path, ...]) -> bool:
        """Whether this call may run.

        Args:
            call: The call in Claude's names.
            paths: Every file or folder it names, absolute or relative to the cwd.

        Returns:
            False also when anything goes wrong while judging it.
        """
        try:
            return await self._allows(call, paths)
        except Exception:
            self._log_failure("Judging a %s call failed; refusing", call)
            return False

    def _log_failure(self, words: str, call: ToolCall) -> None:
        """Log the error being handled; a private agent's may quote its text, so it's left out."""
        logger.error(words, call.tool_name, exc_info=self._spec.private is None)

    async def _allows(self, call: ToolCall, paths: tuple[Path, ...]) -> bool:
        name = call.tool_name
        # Asked per call: turning an abliterated model's opt-in off reaches a running agent.
        limits = limits_now(self._spec, self._limits)
        folder = self._spec.cwd.resolve()
        # Not for a room's agent, nor for a model whose tools are cut to reading (limits_now).
        may_read = name == "Bash" and limits is self._limits and self._spec.role not in ROOM_ROLES
        is_reading = may_read and await self._only_reads(call, folder)
        if not limits.is_allowed(name) and not (is_reading and self._spec.private is not None):
            return False
        if self._spec.role in ROOM_ROLES and not self._passes_room(call):
            return False
        named = [folder / path for path in paths]
        if name == "Read" and named and all(map(self._is_own_output, named)):
            return True
        if any(map(is_secret_path, named)) or _spelled_secret(call) is not None:
            return False
        # A private job's worktree holds text no other agent may read, a cloud one above all.
        if self._spec.private is None and _reaches_private(call, named):
            return False
        if is_reading:
            return True
        mode = self._spec.permission_mode
        if mode == "plan" and name in _WRITING_TOOLS:
            return False
        resolved = [path.resolve() for path in named]
        is_inside = bool(resolved) and all(path.is_relative_to(folder) for path in resolved)
        if is_inside and name in READ_TOOLS:
            return True
        is_accepted = is_inside and mode == "acceptEdits" and name in EDIT_TOOLS
        # Both spellings: a link may carry such a name, or lead to such a file.
        if is_accepted and not any(_is_asked_file(p, folder) for p in (*named, *resolved)):
            return True
        # Signal's own tools run without a card, as the CLI's allow rules let Claude's.
        if name.startswith("mcp__") and limits.is_auto_approved(name):
            return True
        return await self._decide(_shown(call, resolved)) is True

    async def _only_reads(self, call: ToolCall, folder: Path) -> bool:
        """Whether a shell command is on the owner's list or only reads files of the folder."""
        if self._listed is None:
            return False
        is_private = self._spec.private is not None
        if self._listed.allows(call.tool_name, call.tool_input, folder, is_private):
            return True
        if call.title is not None:
            return False
        return await asyncio.to_thread(is_reader, str(call.tool_input.get("command", "")), folder)

    def why_refused(self, call: ToolCall, paths: tuple[Path, ...]) -> str:
        """Words for the model about a refused call, or "" when there is nothing to add."""
        try:
            folder = self._spec.cwd.resolve()
            word = _spelled_secret(call)
            is_secret = word is not None or any(is_secret_path(folder / p) for p in paths)
        except Exception:
            self._log_failure("Can't say why a %s call was refused", call)
            return ""
        if word is not None:
            return f"{SECRET_REFUSED} Matched: {word}"
        return SECRET_REFUSED if is_secret else ""

    def _is_own_output(self, path: Path) -> bool:
        """Whether path is a command output OpenCode saved for this agent (under .state,
        which is otherwise refused). A link, symbolic or hard, is not."""
        real = path.resolve()
        if self._own_output is None or not real.is_relative_to(self._own_output):
            return False
        return real.suffix == ".out" and real.is_file() and real.stat().st_nlink == 1

    def _passes_room(self, call: ToolCall) -> bool:
        """A room role's rules; records the call under room full auto, before any allow."""
        room = self._spec.room
        is_offered = call.tool_name in READ_TOOLS or call.tool_name.startswith("mcp__")
        if room is None or not is_offered:
            return False
        if room_input_refusal(call.tool_name, call.tool_input, room.folder) is not None:
            return False
        if room.full_auto and room.mode != READ_ONLY_AGENT:
            if self._log_call is None:
                return False
            self._log_call(call)  # Raises when it can't record, which refuses.
        return True


def _is_asked_file(path: Path, folder: Path) -> bool:
    """Whether path, inside folder, is one of ASKED_FOLDERS or ASKED_FILES. The folder's
    own place doesn't count: a worktree may well live under .claude."""
    inner = Path(os.path.normpath(path))
    parts = [part.casefold() for part in inner.parts[len(folder.parts) :]]
    return bool(parts) and (parts[-1] in ASKED_FILES or not ASKED_FOLDERS.isdisjoint(parts))


def _reaches_private(call: ToolCall, named: list[Path]) -> bool:
    """Whether a call names a private job's worktree, by path, command or pattern."""
    key = {"Bash": "command", "Glob": "pattern"}.get(call.tool_name)
    is_spelled = key is not None and is_private_spelled(str(call.tool_input.get(key, "")))
    return is_spelled or any(map(is_private_path, named))


def _spelled_secret(call: ToolCall) -> str | None:
    """The secret file's name a command or a glob pattern spells, or None."""
    key = {"Bash": "command", "Glob": "pattern"}.get(call.tool_name)
    return None if key is None else secret_word(str(call.tool_input.get(key, "")))


def _shown(call: ToolCall, resolved: list[Path]) -> ToolCall:
    """The call as the owner's card should show it: a file by where it really is."""
    if call.tool_name not in ("Read", *EDIT_TOOLS) or len(resolved) != 1:
        return call
    return dataclasses.replace(call, tool_input={**call.tool_input, "file_path": str(resolved[0])})
