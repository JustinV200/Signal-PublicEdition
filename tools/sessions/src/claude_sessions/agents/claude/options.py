"""build_options: the ClaudeAgentOptions for one managed session.

Managed sessions run in the owner's own repos and should behave like their
normal Claude Code sessions: the claude_code system prompt preset, and user,
project and local settings (CLAUDE.md, permission rules, MCP servers, model
defaults). Room sessions are the exception: other people steer them, so they load
no settings files and get the owner's guards in code (rooms/).
Four things differ on purpose: every prompt goes to can_use_tool (the owner's
approval dialog), bypassPermissions is refused here and also
disabled through flag settings, so no settings file can switch it on, the
flag settings also deny reads and writes of the owner's secrets
(secret_rules.py), and SIGNAL_BRIEF_SURFACE=managed keeps the brief from
counting it as the owner's.
The agent's role (main, manager) adds its prompt and tool limits (role_options.py),
its ask rules to the flag settings, and its role and id to the CLI's environment.
It also turns on token streaming and subagent text, which the Claude adapter
translates into TextDelta and SubagentEvent events.
"""

import json
import logging
import os
from pathlib import Path

from claude_agent_sdk import CanUseTool, ClaudeAgentOptions, SettingSource

from claude_sessions.agents.adapter import CallLogger, LaunchSpec
from claude_sessions.agents.claude.cli_wrapper import pdeathsig_cli_path
from claude_sessions.agents.claude.pdeathsig_exec import DAEMON_PID_ENV
from claude_sessions.agents.claude.role_options import role_option_fields
from claude_sessions.agents.claude.rooms import read_owner_settings, room_env, rule_folder
from claude_sessions.agents.claude.secret_rules import SECRET_DENY_RULES
from claude_sessions.agents.mcp_servers import room_mcp_servers, worktree_mcp_servers
from claude_sessions.approvals import validate_permission_mode
from claude_sessions.models import cap_for_launch
from claude_sessions.processes import RUN_MARKER_ENV
from claude_sessions.read_only import listed_text
from claude_sessions.roles import ROOM_ROLES, limits_for, role_env

logger = logging.getLogger(__name__)

SETTING_SOURCES: tuple[SettingSource, ...] = ("user", "project", "local")
# The longest JSON line accepted from the CLI. The SDK's default is 1 MB and a longer
# line ends the session, which one big tool result or screenshot is enough to do.
MAX_MESSAGE_BYTES = 32 * 1024 * 1024
# AGENTS.md: no co-author line, "generated with" line or session link.
NO_ATTRIBUTION = {"commit": "", "pr": "", "sessionUrl": False}


# Flag settings outrank every settings file except managed settings:
# - disableBypassPermissionsMode: bypassPermissions stays unavailable even if
#   a repo's settings or a mode switch asks for it.
# - disableAllHooks false: no settings file can switch off hooks, main's limit hook included.
# - deny: the secret rules. A JSON list carries each rule, spaces and all, as
#   it is; --disallowedTools would pass them comma-joined for the CLI to split.
# - ask: the role's tools that always show the owner's dialog (an ask rule beats
#   every allow rule, .claude/settings.local.json's "mcp__sessions" included).
# A room session loads no settings files, so these also carry what it needs from the owner's:
# their own guards (rooms/), and no AI attribution in commits and PRs.
def flag_settings(
    ask_rules: tuple[str, ...], is_room: bool = False, folder: str | None = None
) -> str:
    """The flag settings JSON for a session whose role asks the owner about ask_rules.

    folder is a room session's folder: its log/ is denied to the file tools, which also
    keeps it out of Glob and Grep results.

    Raises:
        ValueError: is_room, and the owner's settings can't be read (see read_owner_settings),
            or folder can't be written in a rule.
    """
    permissions: dict[str, object] = {
        "disableBypassPermissionsMode": "disable",
        "deny": list(SECRET_DENY_RULES),
    }
    settings: dict[str, object] = {"disableAllHooks": False, "permissions": permissions}
    if is_room:
        owner = read_owner_settings()
        # Signal's own values win over the owner's switches.
        settings = {**owner.switches, **settings}
        permissions |= owner.permission_switches
        permissions["deny"] = [*SECRET_DENY_RULES, *owner.deny]
        if folder:
            try:
                log = f"{rule_folder(Path(folder))}/log/**"
            except ValueError:
                # Without the path: a run's error reaches other members.
                raise ValueError(FOLDER_PATTERN_WORDS) from None
            permissions["deny"] += [f"Read({log})", f"Edit({log})"]
        ask_rules = (*ask_rules, *owner.ask)
        if owner.sandbox:
            settings["sandbox"] = owner.sandbox
        settings["attribution"] = NO_ATTRIBUTION
    if ask_rules:
        permissions["ask"] = list(ask_rules)
    return json.dumps(settings)


# Tells Signal's brief (tools/brief) that the owner isn't watching this session, so its
# prompt hook and brief tools never mark a brief seen. The CLI passes it on to hooks
# and MCP servers.
SESSION_ENV = {"SIGNAL_BRIEF_SURFACE": "managed"}

# A room folder the CLI's rules can't name.
FOLDER_PATTERN_WORDS = (
    "The room folder's path has characters ([ ] { } * ?) that would be read as wildcards; "
    "the folder has to be moved or renamed."
)


def build_options(
    spec: LaunchSpec, can_use_tool: CanUseTool | None, log_call: CallLogger | None = None
) -> ClaudeAgentOptions:
    """Assemble the options for one session's ClaudeSDKClient.

    Args:
        spec: Where and how to launch.
        can_use_tool: Decides tool calls the CLI would prompt for; None only to look at the
            options.
        log_call: Records the calls a room's full auto allows.

    Returns:
        Options for ClaudeSDKClient.

    Raises:
        PermissionModeError: spec.permission_mode isn't allowed (bypassPermissions never is).
        ValueError: Both or neither of session_id and resume are set, or a room session's
            owner settings can't be read.
    """
    mode = validate_permission_mode(spec.permission_mode)
    if (spec.session_id is None) == (spec.resume is None):
        raise ValueError("set exactly one of session_id (new session) and resume")
    cli_path = pdeathsig_cli_path()
    # A room agent's cwd is a folder synced from other members: never walk it for a planted
    # .git or .mcp.json. Its MCP servers come from this checkout (strict, so none load from
    # elsewhere), and only those its policy picks.
    is_room = spec.role in ROOM_ROLES
    servers = room_mcp_servers(spec.room) if is_room else worktree_mcp_servers(Path(spec.cwd))
    return ClaudeAgentOptions(
        cwd=str(spec.cwd),
        # Backstop for restart, resume and adopt-resume launches: a lowered ceiling applies here.
        model=cap_for_launch(spec.model).model,
        settings=flag_settings(
            limits_for(spec.role).owner_asked, is_room, spec.room.folder if spec.room else None
        ),
        permission_mode=mode,
        can_use_tool=can_use_tool,
        session_id=spec.session_id,
        resume=spec.resume,
        env=_session_env(spec, cli_path),
        stderr=_log_cli_stderr,
        max_buffer_size=MAX_MESSAGE_BYTES,
        # Token deltas for the main agent's replies (TextDelta events).
        include_partial_messages=True,
        # Subagents' own text arrives as tagged messages; without it only their
        # tool calls do (sdk-capabilities item 2).
        forward_subagent_text=True,
        # Linux: claude dies with the daemon (None, the SDK's own lookup, elsewhere).
        cli_path=cli_path,
        # A worktree session gets the main checkout's MCP servers, pinned there (mcp_servers.py).
        # Strict, so the worktree's own .mcp.json (same names, paths that can't work there)
        # doesn't load too: which copy would win isn't documented. Cost: worktree sessions
        # get only the repo's servers, not user-scope ones from ~/.claude.json, and claude.ai
        # connectors may be dropped. Main and non-worktree sessions are unchanged.
        mcp_servers=servers or {},
        strict_mcp_config=servers is not None,
        # The role's system prompt append, allowed/disallowed tools and limit hook.
        # A room agent's own setting_sources replaces the default (no settings files at all).
        **{
            "setting_sources": list(SETTING_SOURCES),
            **role_option_fields(
                spec.role,
                spec.agent_id,
                spec.room,
                log_call,
                listed_text(spec.listed_commands),
                instructions=spec.instructions,
            ),
        },
    )


def _session_env(spec: LaunchSpec, cli_path: str | None) -> dict[str, str]:
    """The CLI's environment: the agent's role and id, and the daemon pid for the wrapper."""
    # First, so nothing Signal sets itself is ever blanked.
    env = room_env(os.environ) if spec.role in ROOM_ROLES else {}
    env |= {**SESSION_ENV, **role_env(spec.role, spec.agent_id)}
    if spec.role in ROOM_ROLES and spec.agent_id:
        # Everything the run starts inherits it, so it can all be found (processes/marked.py).
        env[RUN_MARKER_ENV] = spec.agent_id
    if cli_path is not None:
        env[DAEMON_PID_ENV] = str(os.getpid())
    return env


def _log_cli_stderr(line: str) -> None:
    """Forward the CLI's stderr to the daemon log; it only writes there when something's wrong."""
    logger.warning("claude cli: %s", line.rstrip())
