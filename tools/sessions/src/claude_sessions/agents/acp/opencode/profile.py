"""OpenCodeProfile: the facts about OpenCode 2.x behind the generic ACP adapter.

How it is started (config.py, launch_env.py), what its updates mean, and which calls its
permission requests stand for (calls.py). The answerer puts those to the ToolGate.
"""

import json
import logging
import re
from collections.abc import Mapping
from pathlib import Path

from claude_sessions.agents.acp.opencode.calls import to_call
from claude_sessions.agents.acp.opencode.config import (
    MAIN_MIN_CONTEXT,
    MIN_CONTEXT,
    PROVIDER,
    config_for,
    is_big_enough,
)
from claude_sessions.agents.acp.opencode.launch_env import (
    PRIVATE_FOLDERS,
    mcp_env,
    process_env,
    without_marker,
    write_shell,
)
from claude_sessions.agents.acp.opencode.role_text import role_text
from claude_sessions.agents.acp.profile import Launched
from claude_sessions.agents.acp.watch import MODEL_GONE
from claude_sessions.agents.adapter import CallLogger, LaunchSpec, ToolCallDecider
from claude_sessions.agents.local import EndpointDown, check_endpoint, list_local
from claude_sessions.agents.mcp_servers import room_mcp_servers, signal_mcp_servers
from claude_sessions.agents.tool_gate import ToolGate
from claude_sessions.config import local_agent_dir, read_only_file
from claude_sessions.daemon.session.errors import SessionError
from claude_sessions.models import ModelRefused, load_choices, parse_ref
from claude_sessions.models.abliterated.limits import limits_now
from claude_sessions.models.pins import checks
from claude_sessions.read_only import ListedCommands, listed_text
from claude_sessions.roles import (
    CARD_FREE_TOOLS,
    HELPER_ROLES,
    MAIN_ROLE,
    ROOM_ROLES,
    RoleLimits,
    limits_of_room,
    limits_outside_claude,
    private_limits,
)

logger = logging.getLogger(__name__)

# Which of Signal's MCP servers a local agent gets. Few on purpose: every tool's description
# is in every request, and a local model's context is small.
MAIN_SERVERS = ("sessions", "brief", "audiohub")
AGENT_SERVERS = ("sessions",)
# What a local manager is offered of the sessions server (main keeps all of it); being offered
# doesn't make a tool card-free, so moving a job off its local model asks.
LOCAL_MANAGER_TOOLS = (*CARD_FREE_TOOLS, "move_off_local")
# Where OpenCode saves a command's output when it is too long for the model, under the
# agent's own folder.
_SHELL_OUTPUT = "data/opencode/shell"
_SESSION_ID = re.compile(r"ses_[A-Za-z0-9]+")
# A model server that is gone, as OpenCode's error reply reports it.
_SERVER_DOWN = (502, 503, 504)
TOO_SMALL = (
    "{model} holds {context:,} tokens of context, or the server doesn't say how much. Local "
    f"agents need at least {MIN_CONTEXT:,}: load it with more, then try again."
)
MAIN_TOO_SMALL = (
    "{model} isn't loaded with enough context for main. Main on a local model needs it loaded "
    f"with at least {MAIN_MIN_CONTEXT:,} tokens: load it that way in the server, then try again."
)
NOT_LOADED = (
    f"{{model}} isn't loaded yet, so the first reply is slow. If it loads with under "
    f"{MIN_CONTEXT:,} tokens of context it can't work: load it in the server with more."
)


def offered_tools(role: str | None) -> dict[str, tuple[str, ...]]:
    """The servers a role gets only some tools of, with those tools."""
    is_whole = role == MAIN_ROLE or role in (*ROOM_ROLES, *HELPER_ROLES)
    return {} if is_whole else {"sessions": LOCAL_MANAGER_TOOLS}


def _limits(spec: LaunchSpec) -> RoleLimits:
    if spec.private is not None:
        return private_limits(spec.private.allow)
    if spec.role in ROOM_ROLES:
        return limits_of_room(spec.room)
    return limits_outside_claude(spec.role)


def servers_for(spec: LaunchSpec) -> dict[str, dict]:
    """The MCP server configs of one launch, always from this Signal checkout."""
    if spec.private is not None:  # No Signal tools: only mail, and only when ticked.
        return signal_mcp_servers(("mail",)) if "mail" in spec.private.allow else {}
    if spec.role in ROOM_ROLES:
        return room_mcp_servers(spec.room)
    if spec.role in HELPER_ROLES:  # A helper is refused the sessions server.
        return {}
    return signal_mcp_servers(MAIN_SERVERS if spec.role == MAIN_ROLE else AGENT_SERVERS)


class OpenCodeAnswerer:
    """One session's permission requests.

    A path outside the folder is asked about twice for one call, with nothing to tell the
    two apart: the second gets the first's answer. A new call forgets it.
    """

    def __init__(
        self, gate: ToolGate, mcp_names: tuple[str, ...], folder: Path, is_private: bool = False
    ) -> None:
        self._is_private = is_private
        self._gate = gate
        self._mcp_names = mcp_names
        self._folder = folder
        self._answered: dict[str, tuple[str, bool]] = {}  # call id -> (the call, the answer)

    def see(self, update: Mapping) -> None:
        """A `tool_call` update starts a call, whatever an earlier one under its id got."""
        if update.get("sessionUpdate") == "tool_call":
            self._answered.pop(str(update.get("toolCallId")), None)

    async def allows(self, tool_call: Mapping) -> bool:
        """Whether this request's call may run."""
        converted = to_call(tool_call, self._mcp_names, self._folder)
        if converted is None:
            name = "(private)" if self._is_private else tool_call.get("name")
            logger.info("Refused a call Signal doesn't know: %r", name)
            return False
        call_id = str(tool_call.get("toolCallId"))
        asked = json.dumps([tool_call.get("name"), tool_call.get("rawInput")], sort_keys=True)
        if call_id in self._answered:
            first, answer = self._answered[call_id]
            return answer and first == asked
        answer = await self._gate.allows(*converted)
        self._answered[call_id] = (asked, answer)
        return answer

    def why_refused(self, tool_call: Mapping) -> str:
        """Words for the model about a call allows() refused, or ""."""
        try:
            converted = to_call(tool_call, self._mcp_names, self._folder)
        except Exception:  # "~nosuchuser/x" can't be expanded; the turn must not die.
            logger.error("Can't say why a call was refused", exc_info=not self._is_private)
            return ""
        return "" if converted is None else self._gate.why_refused(*converted)


class OpenCodeProfile:
    """AcpProfile for `opencode acp` (see agents/acp/profile.py for each method)."""

    name = "opencode"
    does_refusal_end_turn = True
    # Its ToolGate asks limits_now() on every call and prepare() awaits checks.require().
    guards_abliterated = True

    def __init__(self, state_dir: Path, command: str) -> None:
        """Keep each agent's files under state_dir; command is the opencode program."""
        # Resolved once: the gate compares real paths with it, so a folder swapped for a
        # link later matches nothing.
        self._state_dir = state_dir.resolve()
        self._command = command
        self._listed = ListedCommands(read_only_file(self._state_dir))

    async def prepare(self, spec: LaunchSpec) -> Launched:
        """Check the model server, write the agent's folder and say how to start.

        Raises:
            SessionError: The server or the model can't run an agent, or a file can't
                be written.
        """
        try:
            endpoint = check_endpoint(load_choices().local.base_url)
            models = await list_local(endpoint)
        except (ModelRefused, EndpointDown) as error:
            raise SessionError(str(error)) from error
        model = next((m for m in models if m.id == spec.model), None)
        if model is None:
            raise SessionError(f"The local server has no model {spec.model} that can use tools.")
        least = MAIN_MIN_CONTEXT if spec.role == MAIN_ROLE else MIN_CONTEXT
        if not is_big_enough(model, least):
            words = MAIN_TOO_SMALL if spec.role == MAIN_ROLE else TOO_SMALL
            raise SessionError(words.format(model=model.id, context=model.context))
        await _check_file(spec.model)
        base = _limits(spec)
        limits = limits_now(spec, base)
        # An abliterated model cut to reading gets no MCP server and is asked for less.
        is_cut = limits is not base
        servers = {} if is_cut else servers_for(spec)
        is_private = spec.private is not None
        told = "" if is_cut else listed_text(spec.listed_commands)
        try:
            agent_dir = self._write_folder(spec, told)
        except (OSError, ValueError) as error:
            raise SessionError(f"The agent's folder couldn't be written: {error}") from error
        config = config_for(
            model.id,
            models,
            endpoint,
            agent_dir,
            spec.cwd,
            tuple(servers),
            offered_tools(spec.role),
            least,
            limits if is_cut else None,
            spec,
        )
        return Launched(
            (self._command, "acp"),
            process_env(agent_dir, spec.role, spec.agent_id, config, is_private=is_private),
            _acp_servers(servers, is_private),
            NOT_LOADED.format(model=model.id) if model.is_loaded is False else "",
        )

    def is_session_id(self, text: str) -> bool:
        return _SESSION_ID.fullmatch(text) is not None

    def answerer(
        self, spec: LaunchSpec, decide: ToolCallDecider, log_call: CallLogger | None
    ) -> OpenCodeAnswerer:
        output = None
        if spec.agent_id:
            output = self._folder_of(spec) / _SHELL_OUTPUT
        gate = ToolGate(spec, _limits(spec), decide, log_call, output, self._listed)
        return OpenCodeAnswerer(gate, tuple(servers_for(spec)), spec.cwd, spec.private is not None)

    def overrun_pid(self, update: Mapping) -> int | None:
        output = update.get("rawOutput")
        metadata = output.get("metadata") if isinstance(output, Mapping) else None
        if not isinstance(metadata, Mapping) or metadata.get("status") != "running":
            return None
        pid = metadata.get("pid")
        return pid if type(pid) is int and pid > 0 else 0

    def is_retry(self, update: Mapping) -> bool:
        # Null between attempts.
        return _meta(update, "opencode/retry") is not None

    def compaction(self, update: Mapping) -> str | None:
        notice = _meta(update, "opencode/compaction")
        status = notice.get("status") if isinstance(notice, Mapping) else None
        return status if status in ("completed", "failed") else None

    def error_words(self, data: object) -> str | None:
        status = data.get("status") if isinstance(data, Mapping) else None
        return MODEL_GONE if status in _SERVER_DOWN else None

    def model_value(self, model: str) -> str:
        return f"{PROVIDER}/{model}"

    def _folder_of(self, spec: LaunchSpec) -> Path:
        """Where the CLI keeps everything it writes for this agent."""
        if spec.private is not None:  # Its own data folder, which goes when the agent does.
            return spec.private.folder.resolve()
        return local_agent_dir(self._state_dir, spec.agent_id)

    def _write_folder(self, spec: LaunchSpec, listed: str) -> Path:
        agent_dir = self._folder_of(spec)
        is_private = spec.private is not None
        (agent_dir / "config").mkdir(mode=0o700, parents=True, exist_ok=True)
        agent_dir.chmod(0o700)
        if is_private:
            for name in PRIVATE_FOLDERS:
                (agent_dir / name).mkdir(mode=0o700, exist_ok=True)
        text = role_text(spec.role, spec.agent_id, is_private, listed, spec.instructions)
        (agent_dir / "role.md").write_text(text, encoding="utf-8")
        write_shell(agent_dir, is_private=is_private)
        return agent_dir


async def _check_file(model: str) -> None:
    """The last thing before a local agent starts: its file is the one the owner pinned, or,
    for a normal name, not an abliterated one.

    Raises:
        SessionError: It fails the check.
    """
    try:
        await checks.require(parse_ref(f"local/{model}"), load_choices())
    except (ModelRefused, OSError) as error:
        raise SessionError(str(error)) from error


def _meta(update: Mapping, key: str) -> object:
    meta = update.get("_meta")
    return meta.get(key) if isinstance(meta, Mapping) else None


def _acp_servers(servers: Mapping[str, dict], is_private: bool) -> tuple[dict, ...]:
    """.mcp.json's server configs as ACP McpServer entries."""
    entries = []
    for name, server in servers.items():
        command, args = without_marker(server["command"], list(server.get("args", [])))
        env = {**server.get("env", {}), **mcp_env(is_private=is_private)}
        pairs = [{"name": key, "value": value} for key, value in env.items()]
        entries.append({"name": name, "command": command, "args": args, "env": pairs})
    return tuple(entries)
