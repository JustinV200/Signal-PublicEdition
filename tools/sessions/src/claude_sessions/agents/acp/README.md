# agents.acp

The generic half of an agent driven over ACP (Agent Client Protocol, JSON-RPC on stdio).
One CLI is one `AcpProfile` (how to start it, what its messages mean). Nothing here relies
on the agent behaving. OpenCode's profile is `opencode/`; the daemon registers it on Linux
when `opencode` is installed.

Public API: `AcpAdapter(profile)`, `AcpProfile`, `Answerer`, `Launched`.

| File | Holds |
|---|---|
| `session.py` | the AgentSession: the process and the commands |
| `conversation.py` | the turns: prompts out, everything back |
| `turn.py` | when a turn ends (pure) |
| `approvals.py` | permission requests and open cards |
| `connect.py` | the timed control calls |
| `watch.py` | dead model server, commands past their time limit |
| `translate.py`, `questions.py` | updates to events, elicitations to questions |

Depends on `agents.jsonrpc`, `agents.agent_process`, `processes`, `approvals` and
`daemon.session.errors`.
