"""SubagentRegistry: each agent's subagents for the tree, read-only (spec 7.2, 7.16).

Live steps and status come from the bus (the background service feeds apply());
history after a daemon restart comes from the session's saved subagent
transcripts, read once per Claude session. Steps are whole messages and tool
calls, because the SDK can't stream a subagent token by token. Everything is
bounded (newest subagents, newest steps, shortened text) so the tree fits an
IPC line. Nothing here sends to a subagent.
"""

import time
from collections import deque
from collections.abc import Callable, Collection
from typing import Any

from claude_sessions.daemon.session import ManagedSession, model_label
from claude_sessions.repos import (
    MAX_SUBAGENT_STEPS,
    MAX_SUBAGENTS,
    SUBAGENT_TOOLS,
    read_subagent_transcripts,
    shrink_step,
)
from claude_sessions.text import truncate

STATE_RUNNING = "running"
STATE_DONE = "done"
# The agent's own status word for a subagent that finished well.
STATUS_COMPLETED = "completed"
UNKNOWN_KIND = "agent"
UNNAMED_MODEL_LABEL = "model not named"
MAX_PROGRESS_CHARS = 120


class SubagentRegistry:
    """The subagents of every agent: one entry per parent tool call that started one."""

    def __init__(self, clock: Callable[[], float] = time.time) -> None:
        """Start empty.

        Args:
            clock: Seconds since the epoch; stamps each entry's "seen_at".
        """
        self._clock = clock
        # agent id -> tool_use_id -> entry; entries keep the order they appeared in.
        self._entries: dict[str, dict[str, dict[str, Any]]] = {}
        # agent id -> the Claude session whose saved subagents were already loaded.
        self._loaded: dict[str, str] = {}

    def apply(self, event: dict[str, Any]) -> None:
        """Take one bus event: a subagent-starting tool call, a step, or a status.

        Args:
            event: Any bus event; other kinds are ignored.
        """
        agent_id = event["agent"]
        if event["type"] == "tool_use" and event["name"] in SUBAGENT_TOOLS:
            tool_input = event["input"]
            entry = self._entry(agent_id, event["tool_use_id"])
            entry.update(
                kind=tool_input.get("subagent_type") or UNKNOWN_KIND,
                description=tool_input.get("description", ""),
                seen_at=self._clock(),
                **_model_fields(tool_input.get("model")),
            )
        elif event["type"] == "subagent":
            entry = self._entry(agent_id, event["parent_tool_use_id"])
            entry["steps"].append(shrink_step(event["event"]))
            entry["seen_at"] = self._clock()
        elif event["type"] == "subagent_status":
            # Only update a known subagent: a background Bash task sends the same
            # task_* notices (task_type "local_bash") and must not show as one.
            entry = self._entries.get(agent_id, {}).get(event["tool_use_id"])
            if entry is None:
                return
            entry["progress"] = truncate(event["summary"], MAX_PROGRESS_CHARS)
            entry["state"] = _state_of(event["status"])
            entry["seen_at"] = self._clock()

    def nodes(self, session: ManagedSession) -> list[dict[str, Any]]:
        """The agent's subagents as tree nodes, oldest first.

        Args:
            session: The agent. Its saved subagents are read the first time, and
                again after a clear gives it a new Claude session.

        Returns:
            Each: {"id", "kind", "description", "state", "progress", "steps", "model",
            "model_label"}; both model fields are None when it isn't known (read from disk).
        """
        agent_id, claude_id = session.record.id, session.record.claude_session_id
        if self._loaded.get(agent_id) != claude_id:
            if agent_id in self._loaded:
                # A clear gave the agent a new Claude session; the old one's subagents are gone.
                self._entries.pop(agent_id, None)
            self._load_saved(agent_id, claude_id)
        return [
            {**entry, "steps": list(entry["steps"])}
            for entry in self._entries.get(agent_id, {}).values()
        ]

    def retain(self, agent_ids: Collection[str]) -> None:
        """Forget every agent not in agent_ids (removed agents)."""
        for agent_id in set(self._entries) | set(self._loaded):
            if agent_id not in agent_ids:
                self._entries.pop(agent_id, None)
                self._loaded.pop(agent_id, None)

    def reload(self) -> None:
        """Drop everything seen live; the next nodes() reads it back from disk.

        For a service that missed events, so the steps it missed come back.
        """
        self._entries.clear()
        self._loaded.clear()

    def _entry(self, agent_id: str, tool_use_id: str) -> dict[str, Any]:
        """The entry for a parent tool call, created as running when it's new."""
        entries = self._entries.setdefault(agent_id, {})
        if tool_use_id not in entries:
            entries[tool_use_id] = _new_entry(tool_use_id, self._clock())
            if len(entries) > MAX_SUBAGENTS:
                del entries[next(iter(entries))]  # The oldest.
        return entries[tool_use_id]

    def _load_saved(self, agent_id: str, claude_id: str) -> None:
        """Fill in subagents saved on disk, merging into ones already seen live.

        A live entry made only from steps (after a reload) lacks its kind and
        description, so those come from disk; its steps become the saved ones
        first, then any live step the disk doesn't have yet. The order is saved
        subagents (oldest first), then live-only ones; the newest are kept.
        """
        self._loaded[agent_id] = claude_id
        live = self._entries.get(agent_id, {})
        merged: dict[str, dict[str, Any]] = {}
        for saved in read_subagent_transcripts(claude_id):
            entry = live.get(saved.tool_use_id) or _new_entry(saved.tool_use_id, saved.modified_at)
            merged[saved.tool_use_id] = entry
            entry["seen_at"] = max(entry["seen_at"], saved.modified_at)
            if entry["kind"] == UNKNOWN_KIND:
                entry["kind"] = saved.kind
            if not entry["description"]:
                entry["description"] = saved.description
            if saved.is_finished and entry["state"] == STATE_RUNNING:
                entry["state"] = STATE_DONE  # A live "failed" or "stopped" stays as it is.
            saved_keys = {_step_key(step) for step in saved.steps}
            newer = [step for step in entry["steps"] if _step_key(step) not in saved_keys]
            entry["steps"].clear()
            entry["steps"].extend([*saved.steps, *newer][-MAX_SUBAGENT_STEPS:])
        merged.update({key: entry for key, entry in live.items() if key not in merged})
        self._entries[agent_id] = dict(list(merged.items())[-MAX_SUBAGENTS:])


def _new_entry(tool_use_id: str, seen_at: float) -> dict[str, Any]:
    """A running subagent with nothing known yet, last heard from at seen_at."""
    return {
        "id": tool_use_id,
        "kind": UNKNOWN_KIND,
        "description": "",
        "state": STATE_RUNNING,
        "progress": "",
        # Only the live tool call says which model: saved transcripts don't.
        "model": None,
        "model_label": None,
        "seen_at": seen_at,
        "steps": deque(maxlen=MAX_SUBAGENT_STEPS),
    }


def _model_fields(asked: object) -> dict[str, str | None]:
    """A subagent call's `model` input as its entry's two fields."""
    if not isinstance(asked, str) or not asked.strip():
        return {"model": None, "model_label": UNNAMED_MODEL_LABEL}
    return {"model": asked, "model_label": model_label(asked)}


def _step_key(step: dict[str, Any]) -> tuple[str, Any]:
    """What identifies a step: its message id or tool call id."""
    return (step["type"], step.get("message_id") or step.get("tool_use_id"))


def _state_of(status: str) -> str:
    """The tree's state for an agent's status word: running, done, or what it ended as."""
    if status == STATUS_COMPLETED:
        return STATE_DONE
    return status or STATE_RUNNING


# TODO: add a tree-wide size budget. The caps are per agent, so about 23 busy agents
# would push the tree past the 1 MB IPC line cap (each agent is up to ~44 KB).

# The daemon's one registry. It is a module global only because build_tree(sessions) is
# called from SessionManager.tree() with no way to pass one in, and this task may not edit
# manager.py. Tests build their own SubagentRegistry.
# TODO: make the manager own it (create in manager.py, pass to build_tree and the service)
# once manager.py is next owned, and drop this global.
REGISTRY = SubagentRegistry()
