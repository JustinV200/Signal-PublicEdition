"""How `codex app-server` is started and what every thread is told: the same for start,
resume and clear. check_reply holds Codex to it, since an unknown field is ignored
without a word.
"""

import os
from collections.abc import Mapping
from pathlib import Path

from claude_sessions.agents.adapter import LaunchSpec
from claude_sessions.agents.agent_process import marker_env
from claude_sessions.agents.claude.secret_rules import SECRET_DIRS, SECRET_NAME_PATTERNS
from claude_sessions.daemon.session.errors import SessionError
from claude_sessions.read_only import listed_text
from claude_sessions.roles import role_env, role_prompt

FLAGS = (
    "app-server",
    *(
        part
        for feature in (
            "unified_exec_tty",  # write_stdin types into an approved shell unasked
            "plugins",
            "apps",
            "hooks",
            "goals",
            "multi_agent",
            "view_image",  # reads a file without an ask
            "shell_snapshot",
        )
        for part in ("--disable", feature)
    ),
    "--enable",
    "default_mode_request_user_input",
)
POLICY = "untrusted"
REVIEWER = "user"
PROFILE = "signal"
MAX_AGENTS_MD_BYTES = 64 * 1024
UNSAFE_WORDS = (
    "This Codex version ({version}) doesn't follow Signal's safety settings, so the agent "
    "wasn't started."
)
_KEPT = ("PATH", "HOME", "LANG", "TERM", "TMPDIR", "USER", "SHELL", "SSH_AUTH_SOCK")
_SESSION_ENV = {"SIGNAL_BRIEF_SURFACE": "managed"}


def base_env(home: Path, environ: Mapping[str, str] = os.environ) -> dict[str, str]:
    """An allowlist of the daemon's environment, and Signal's Codex home."""
    env = {k: v for k, v in environ.items() if k in _KEPT or k.startswith("LC_")}
    return env | {"CODEX_HOME": str(home)}


def process_env(spec: LaunchSpec, agent_id: str, home: Path) -> dict[str, str]:
    """app-server's whole environment."""
    return base_env(home) | marker_env(agent_id) | identity_env(spec) | _SESSION_ENV


def identity_env(spec: LaunchSpec) -> dict[str, str]:
    """Which agent this is, for the CLI and its MCP servers."""
    return role_env(spec.role, spec.agent_id)


def thread_params(
    spec: LaunchSpec, model: str | None, rules: Mapping, servers: Mapping[str, Mapping]
) -> dict:
    """The parameters of thread/start and thread/resume.

    Args:
        spec: The launch.
        model: The model to run, or None for Codex's default.
        rules: profile.filesystem_rules for the agent.
        servers: Signal's MCP servers for it.
    """
    cwd = str(spec.cwd.resolve())
    config: dict = {
        # Nested, not dotted: the dotted form was ignored and the repo's rules loaded.
        "projects": {cwd: {"trust_level": "untrusted"}},
        "agents": {"enabled": False},
        "web_search": "disabled",
        "default_permissions": PROFILE,
        f"permissions.{PROFILE}.filesystem": rules,
    }
    for name, server in servers.items():
        # Codex hands a server nothing but its own env: without this it wouldn't know
        # which agent calls. No run marker, so a shared daemon it starts can outlive us.
        env = {**server.get("env", {}), **identity_env(spec), **_SESSION_ENV}
        config[f"mcp_servers.{name}"] = {
            "command": server["command"],
            "args": list(server.get("args", [])),
            "env": env,
            "default_tools_approval_mode": "prompt",
        }
    params = {
        "cwd": cwd,
        "approvalPolicy": POLICY,
        "approvalsReviewer": REVIEWER,
        "developerInstructions": _instructions(spec),
        "config": config,
    }
    return params if model is None else params | {"model": model}


def check_reply(reply: object, params: Mapping, version: str) -> str:
    """The thread's id, after checking that Codex took Signal's settings.

    Raises:
        SessionError: Any of them is missing or different.
    """
    reply = reply if isinstance(reply, Mapping) else {}
    profile, sandbox = reply.get("activePermissionProfile"), reply.get("sandbox")
    thread = reply.get("thread")
    thread_id = thread.get("id") if isinstance(thread, Mapping) else None
    is_safe = (
        reply.get("approvalPolicy") == POLICY
        and reply.get("approvalsReviewer") == REVIEWER
        and isinstance(profile, Mapping)
        and profile.get("id") == PROFILE
        and isinstance(sandbox, Mapping)
        and sandbox.get("networkAccess") is False
        and reply.get("cwd") == params["cwd"]
        and reply.get("instructionSources") == []
    )
    if not is_safe or not isinstance(thread_id, str) or not thread_id:
        raise SessionError(UNSAFE_WORDS.format(version=version))
    return thread_id


def _instructions(spec: LaunchSpec) -> str:
    """The role prompt and the owner's read-only commands, then the repo's AGENTS.md (an
    untrusted folder's isn't read)."""
    listed = listed_text(spec.listed_commands)
    role = role_prompt(spec.role, spec.agent_id, spec.instructions)
    parts = (role, listed, _agents_md(spec.cwd.resolve()))
    return "\n\n".join(filter(None, parts))


def _agents_md(cwd: Path) -> str:
    """The folder's AGENTS.md, at most MAX_AGENTS_MD_BYTES. A link that leads out of the
    folder or to a secret file isn't followed: the text goes to OpenAI."""
    path = cwd / "AGENTS.md"
    try:
        real = path.resolve()
        if not real.is_file() or not real.is_relative_to(cwd):
            return ""
        parts = real.relative_to(cwd).parts
        is_secret = any(part in SECRET_DIRS for part in parts) or any(
            real.match(pattern) for pattern in SECRET_NAME_PATTERNS
        )
        if is_secret:
            return ""
        with real.open("rb") as file:
            return file.read(MAX_AGENTS_MD_BYTES).decode(errors="replace")
    except (OSError, RuntimeError):
        return ""
