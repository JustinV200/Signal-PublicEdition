"""Public API of claude_sessions.daemon.lifecycle: agent restarts and keeping main up."""

from claude_sessions.daemon.lifecycle.keeper import (
    MainKeeper,
    install_main_keeper,
    reset_main_restarts,
)
from claude_sessions.daemon.lifecycle.leftovers import kill_leftover_agents
from claude_sessions.daemon.lifecycle.reload import RELOAD_PROMPT, reload_agents, send_after_reload
from claude_sessions.daemon.lifecycle.restart import RESTART_PROMPT, restart_agent
from claude_sessions.daemon.lifecycle.return_waiting import return_waiting, start_saved
from claude_sessions.daemon.lifecycle.subagent_model import ask_subagent_model
from claude_sessions.daemon.lifecycle.switch_model import switch_model
from claude_sessions.daemon.lifecycle.switch_options import switch_options

__all__ = [
    "RELOAD_PROMPT",
    "RESTART_PROMPT",
    "MainKeeper",
    "ask_subagent_model",
    "install_main_keeper",
    "kill_leftover_agents",
    "reload_agents",
    "reset_main_restarts",
    "restart_agent",
    "return_waiting",
    "send_after_reload",
    "start_saved",
    "switch_model",
    "switch_options",
]
