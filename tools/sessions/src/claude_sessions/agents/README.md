# agents

The agent-neutral layer the daemon drives coding agents through (spec 7.17). Each agent's adapter is a subpackage; Claude Code (`claude/`) is the first, and only it imports its SDK.

- `AgentAdapter`: `name`, `capabilities`, and `open(spec, decide, ask) -> AgentSession`.
- `AgentSession`: `start`, `send`, `events()`, `interrupt`, `compact`, `clear`, `set_permission_mode`, `set_model` (the next turn runs on it; an unknown model raises), `commands()`, `close`. New or resumed is decided by the `LaunchSpec`.
- Commands (`commands.py`, D13): `CommandInfo(name, description, kind, supported, reason, aliases)` and `CommandKind` (`session` or `prompt`). `SESSION_COMMANDS` are Signal's own (`clear`, `compact`, `model`, `stop`, `context`, `cost`, `help`), driven by daemon ops or answered from the tree; `session_commands(agent_name, supported)` lists them all, marking the ones an adapter can't do unsupported with a reason in words. Prompt commands come from each adapter; nothing outside it names them.
- `LaunchSpec`: where and how to launch (cwd, model, permission mode, and exactly one of `session_id` and `resume`), plus the agent's `role` and `agent_id`. `ManagedSession.launch` fills those two from the record on every launch, so main always gets its prompt and limits.
- `ToolCall`, `ToolCallDecider`: a tool call the agent wants approved, and the owner's yes/no decider.
- `Question(text, header, options, is_multi_select, recommended)`, `QuestionOption(label, description)`, `QuestionAsker`: the questions of one call to the agent's ask tool (spec 7.5a, D8), and the asker that returns the answers keyed by question text, or None when skipped. Each adapter turns its ask tool into these and the answers back into the tool's result.
- Events (`events.py`): `TextDelta`, `AssistantText`, `ToolUse`, `SubagentEvent(parent_tool_use_id, inner)`, `ContextUsage(tokens, window)`, `Compacted`, `SessionIdentified`, `TurnEnded`; `AgentEvent` is their union. A whole `AssistantText` replaces the `TextDelta`s with its `message_id`.
- `Capability`, `REQUIRED_CAPABILITIES`, `require_capabilities(name, capabilities)`: the six-item minimum (resumable sessions, streaming, MCP tools, approval control, compaction/clear/context usage, interrupts). A missing one raises `AdapterRefusedError` naming it; `SessionDeps` checks this, so a bad adapter fails at daemon start.
- `RoutingAdapter(adapters)` (`router.py`): itself an adapter, over one per `models.Source`. `open()` reads the model string, passes it through `models.check_launch` and opens on that source's adapter with the bare name. `adapter_for(ref)` raises `ModelRefused` for a source without one. The daemon runs on this; the stub agent is used bare.
- `local/`: the local model server's address check and model list (see its README).
- For CLIs that only ask (OpenCode, `acp/opencode/`): `ToolGate(spec, limits, decide, log_call).allows(call, paths)` (`tool_gate.py`) judges every call, and `is_secret_path` / `secret_word` (`secret_paths.py`) are the deny lists Claude gets as rules.
- `signal_mcp_servers(names)`, `room_mcp_servers(room)` (`mcp_servers.py`): Signal's own MCP server configs, for any CLI.
- `codex/`: agents on `codex app-server` (see its README).

Depends on: `models` (the router and `local/`; the `claude/` subpackage has its own list).
