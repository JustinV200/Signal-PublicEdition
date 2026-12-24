# agents.acp.opencode

OpenCode 2.x behind the generic ACP adapter, so Signal can run agents on a local model.
This is a security boundary: the agent has a shell. Linux only, registered by
`daemon/serve.py` for `models.Source.LOCAL`.

Public API: `OpenCodeProfile(state_dir, command)`.

| File | Holds |
|---|---|
| `profile.py` | how a launch is prepared, what updates and errors mean, the answerer |
| `calls.py` | a permission request -> the `ToolCall` the gate judges (unknown = refused) |
| `config.py` | the agent's whole config: deny all, then ask; the one local provider |
| `launch_env.py` | the environment allowlist, the MCP servers' and the shell's |
| `role_text.py` | the role prompt |

- A private job (`LaunchSpec.private`) keeps everything OpenCode writes, its temporary and
  config files too, in its own data folder; it has only the ticked tools and no Signal MCP
  server but mail. `tests/daemon/private/test_private_files.py` checks where its text lands.
- Every call the model makes is asked about and judged by `agents/tool_gate.py`. Commands that
  only read run without a card (`read_only/README.md`, `agents/local/readers.py`).
- A local manager is offered only `report_progress`, `wait_for` and `cancel_wait` of the
  sessions server (`LOCAL_MANAGER_TOOLS`), and those need no card. Main gets all of it.
- OpenCode doesn't wait for MCP servers before its first request and reports nothing about
  them over ACP, so a slow server's tools are missing from that one request.
- A long command's full output is saved in the agent's folder, which the gate lets that
  agent read.
- A refused call that names a secret gets a reason, in Signal's next prompt: ACP's
  permission reply carries no words.
- In acceptEdits, edits of settings-like files (`ASKED_FOLDERS`, `ASKED_FILES` in
  `agents/tool_gate.py`) still ask.
- **Known limit:** reading a file in a subfolder makes OpenCode attach that folder's
  `AGENTS.md` or `CLAUDE.md` without asking, even one that is a link to a secret. OpenCode
  has no setting to stop it. Making such a link takes a command the owner approved, or a
  repo that ships it.
- The repo's `.mcp.json` and OpenCode config are never read; MCP servers come from this
  Signal checkout.
- Every request to the local server names the agent (`X-Signal-Agent`, percent-encoded), so a
  program in front of the server can show who asks. A private job sends `private` and
  `X-Signal-Private: 1` instead of its name, and an agent whose name may be a room
  member's words sends its role.
- A model needs 24,000 tokens of context. An unloaded LM Studio model starts with a warning.
- The shell can still read a secret by a route that doesn't name it. The owner's card for
  each command is what stands there; the ones that run without a card refuse the names the Read tool does, no others.

Depends on: `agents` (adapter types, `acp`, `local`, `tool_gate`, `mcp_servers`), `roles`,
`processes`, `models`, `config`, `daemon.session.errors`.
