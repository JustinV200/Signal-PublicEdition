"""config: OpenCode's whole config for one agent, passed in OPENCODE_CONFIG_CONTENT.

It denies everything, then asks for a short list, so every read, edit, command and MCP
call comes to Signal's gate. The one provider is the local server Signal checked.
"""

from collections.abc import Collection, Mapping, Sequence
from pathlib import Path
from urllib.parse import quote

from claude_sessions.agents.adapter import LaunchSpec
from claude_sessions.agents.local import LocalModel
from claude_sessions.agents.secret_paths import is_secret_path
from claude_sessions.roles import RoleLimits

PROVIDER = "signal-local"
# The least context an agent can work in: its first request alone is about 5,000 tokens,
# and a compaction needs room for the reply, the margin and what it keeps.
MIN_CONTEXT = 24_000
# Main's prompt and tools are much larger, so it needs more, and loaded that way.
MAIN_MIN_CONTEXT = 48_000
# What an LM Studio model that isn't loaded is sized by: it only reports its maximum.
UNLOADED_CONTEXT = 32_768
MAX_OUTPUT = 8192
COMPACT_MARGIN = 2048
MAX_KEPT_TOKENS = 15_000
ASKED = ("read", "glob", "edit", "shell", "external_directory")
# What each of those is in a role's limits, which use Claude's names.
TOOL_NAMES = {
    "read": "Read",
    "glob": "Glob",
    "edit": "Edit",
    "shell": "Bash",
    "external_directory": "Read",
}
PROJECT_RULES = "AGENTS.md"
# On every request to the local server, so that a program in front of it can show which agent
# asks, and keep no words of a private one. A server that knows neither ignores them.
AGENT_HEADER, PRIVATE_HEADER = "X-Signal-Agent", "X-Signal-Private"
MAX_NAME = 60


def is_big_enough(model: LocalModel, least: int = MIN_CONTEXT) -> bool:
    """False when the server says, or may be saying, the context is too small for an agent.

    Args:
        model: As the server lists it.
        least: MIN_CONTEXT, or MAIN_MIN_CONTEXT, which only a loaded context can meet.
    """
    if model.is_loaded is False:
        return least <= MIN_CONTEXT
    return model.context >= least


def config_for(
    model: str,
    models: Sequence[LocalModel],
    endpoint: str,
    agent_dir: Path,
    cwd: Path,
    mcp_names: Collection[str],
    only: Mapping[str, Sequence[str]] | None = None,
    least: int = MIN_CONTEXT,
    limits: RoleLimits | None = None,
    asker: LaunchSpec | None = None,
) -> dict:
    """The config of one agent.

    Args:
        model: The model it starts on.
        models: Every model the server lists; a live switch only works inside them.
        endpoint: The checked address, "http://<loopback host>:<port>".
        agent_dir: The agent's own folder (role.md, signal-shell).
        cwd: The repo folder, for its AGENTS.md.
        mcp_names: The MCP servers passed with the session.
        only: Servers of which just these tools are wanted. OpenCode leaves the others
            out of its requests and refuses a call to them.
        least: The smallest context this agent works in (is_big_enough).
        limits: An abliterated model's cut limits: only their tools are asked for, so the
            others stay denied. None asks for them all.
        asker: The agent, which every request to the server names (_headers).
    """
    listed = {m.id: _limit(m) for m in models if is_big_enough(m, least)}
    limit = listed[model]
    only = only or {}
    actions = [a for a in ASKED if limits is None or limits.is_allowed(TOOL_NAMES[a])]
    asked = (*actions, *(f"{name}_{tool}" for name in mcp_names for tool in only.get(name, "*")))
    return {
        "update": "disable",
        "shell": str(agent_dir / "signal-shell"),
        "model": f"{PROVIDER}/{model}",
        # Its title request would hold the server's one slot for thousands of tokens.
        "agents": {"title": {"disabled": True}},
        # Its defaults suit big contexts, and background compaction sends a second full
        # request beside the first.
        "compaction": {
            "auto": True,
            "background": False,
            "buffer": limit["output"] + COMPACT_MARGIN,
            "keep": {"tokens": min(MAX_KEPT_TOKENS, limit["context"] // 6)},
        },
        "providers": {
            PROVIDER: {
                "name": "Local",
                "package": "@opencode/ai/providers/openai-compatible",
                "settings": {"baseURL": f"{endpoint}/v1", "headers": _headers(asker)},
                "models": {
                    name: {"name": name, "limit": size, "capabilities": {"tools": True}}
                    for name, size in listed.items()
                },
            }
        },
        "instructions": _instructions(agent_dir, cwd),
        "policies": [
            _policy("provider.use", "*", "deny"),
            _policy("provider.use", PROVIDER, "allow"),
            _policy("tool.use", "webfetch:*", "deny"),
            _policy("tool.use", "execute:*", "deny"),
            _policy("skill.use", "*", "deny"),
            _policy("plugin.use", "*", "deny"),
        ],
        # The last matching rule wins, so deny-all comes first.
        "permissions": [
            _rule("*", "deny"),
            _rule("question", "allow"),
            *(_rule(action, "ask") for action in asked),
        ],
    }


def _headers(asker: LaunchSpec | None) -> dict[str, str]:
    """Which agent asks, for the local server. A private agent's name stays out of it."""
    if asker is None:
        return {}
    if asker.private is not None:
        return {AGENT_HEADER: "private", PRIVATE_HEADER: "1"}
    name = (asker.name or asker.role or "agent")[:MAX_NAME]
    # Percent-encoded: a header holds plain letters only, and OpenCode would expand {env:X} or
    # {file:X} in it, so never leave braces as they are. A lone surrogate becomes "?".
    return {AGENT_HEADER: quote(name, errors="replace")}


def _limit(model: LocalModel) -> dict[str, int]:
    context = model.context
    if model.is_loaded is False:
        context = min(context, UNLOADED_CONTEXT)
    return {"context": context, "output": min(context // 4, MAX_OUTPUT)}


def _instructions(agent_dir: Path, cwd: Path) -> list[str]:
    """The role text, and the repo's AGENTS.md when it is a plain file of the repo's own:
    OpenCode reads these unasked, so a link must not lead it to another file."""
    rules = cwd / PROJECT_RULES
    is_own = (
        rules.is_file()
        and rules.resolve().is_relative_to(cwd.resolve())
        and not is_secret_path(rules)
    )
    return [str(agent_dir / "role.md"), *([str(rules)] if is_own else [])]


def _policy(action: str, resource: str, effect: str) -> dict[str, str]:
    return {"action": action, "resource": resource, "effect": effect}


def _rule(action: str, effect: str) -> dict[str, str]:
    return {"action": action, "resource": "*", "effect": effect}
