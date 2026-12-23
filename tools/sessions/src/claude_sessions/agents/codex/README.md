# agents.codex

Agents on `codex app-server` (measured on 0.179.0), over JSON-RPC. Linux only, and off unless the Codex model source is switched on.

- `adapter.py`, `session.py`: `CodexAdapter` and `CodexSession`. `own_turns.py` has compact, clear and shutdown.
- `conversation.py`, `turn.py`: one turn at a time, including a Stop that arrives before Codex says the turn started.
- `stopping.py`: a Stop or a clear also ends the thread's running commands; if Codex doesn't confirm, it's closed.
- `connect.py`, `threads.py`: sign-in check, model list, starting and resuming threads. `launch.check_reply` compares Codex's answer with what Signal asked for; if they differ, the agent doesn't start.
- `launch.py`, `profile.py`, `home.py`: the flags, environment, permission profile and a separate Codex home whose config file Signal writes whole.
- `requests.py`, `calls.py`, `questions.py`: approvals. A request that doesn't match the open turn, or has a shape Signal doesn't know, is declined.
- `translate.py`, `words.py`, `status.py`: events, the sentences the owner reads, and the signed-in and model reading for Settings.
- `seams.py`: the shared tool gate and MCP server list, imported when an agent starts.

What the sandbox does: commands have no network, and secrets and the Codex home are unreadable. A command the owner allows to leave the sandbox can write outside the project folder, and the approval card says so.

Depends on: `agents` (events, jsonrpc, agent_process), `roles`, `models`.
