"""Model-facing text for the sessions MCP server itself, and the live-sessions note tools share."""

SERVER_INSTRUCTIONS = (
    "sessions starts and drives headless Claude Code sessions in the owner's local git "
    "repos (under the configured repo roots) through a background daemon, and lists past "
    "Claude Code sessions so they can be resumed. Use it to hand work to a separate Claude "
    "Code session in another repo. For a session that is already open live (VS Code, a "
    "terminal, Remote Control or the cloud), use the built-in ListAgents and SendMessage "
    "tools instead: these tools only drive sessions this daemon runs, unless you adopt one "
    "with adopt_session. Signal's main agent runs its managers with list_tree, "
    "create_manager, message_agent, stop_and_send, compact_agent, clear_agent and "
    "remove_manager, and relays the owner's chat answers with answer_approval. A manager "
    "shows its job's progress with report_progress. Managed "
    "sessions load the owner's normal settings, ask the owner to approve risky tool calls "
    "(in the console or a dialog on the PC; denied after 120 s), and announce finished "
    "turns through the voice hub."
)

LIVE_SESSIONS_NOTE = (
    "Not for sessions open live in VS Code, a terminal, Remote Control or the cloud: reach "
    "those with the built-in ListAgents and SendMessage tools."
)
