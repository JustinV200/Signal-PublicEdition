"""Writes the activity rows the feed's events imply: page chats, approvals, manager changes.

`ActivityRecorder.observe` is an EventHub observer (it sees every published event, kept
or not, and is no listener, so it never counts as a viewer). The routes write their own
rows (`saved`, `setup`, `cancelled`, `switched`); this covers what happens elsewhere:

- a message sent from a tool's page: `sent`, then `reply` once when main answers it;
- an agent's tool approval: `asked`, then `allowed` or `denied`, under every tool that owns
  the MCP server and under `sessions` (all approvals);
- the agent tree: a manager started, removed or reporting a new percent, under `sessions`.

`observe` runs synchronously inside `publish`, and each row reads and appends its file on the
event loop. That is fine at a handful of rows a minute; move it to a thread if the feed gets busy.
"""

from collections import OrderedDict
from typing import Any

from signal_console.agents import PAGE_VIA_PREFIX
from signal_console.server.tool_pages.frame.activity import ActivityLog

SESSIONS_TOOL = "sessions"
MAX_REMEMBERED = 200
MAX_QUOTED_CHARS = 120
MCP_PREFIX = "mcp__"
UNKNOWN_AGENT = "an agent"
MAIN_LABEL = "Main"


def _cut(text: Any) -> str:
    return str(text or "")[:MAX_QUOTED_CHARS]


class BoundedMemory(OrderedDict[str, Any]):
    """A dict that forgets its oldest entries past MAX_REMEMBERED."""

    def remember(self, key: str, value: Any) -> None:
        self[key] = value
        while len(self) > MAX_REMEMBERED:
            self.popitem(last=False)


class ActivityRecorder:
    """Turns feed events into activity rows."""

    def __init__(self, activity_log: ActivityLog, servers_to_tools: dict[str, list[str]]) -> None:
        """
        Args:
            activity_log: Where rows go.
            servers_to_tools: Each MCP server name mapped to the tools that own it.
        """
        self._log, self._owners = activity_log, servers_to_tools
        self._message_tool = BoundedMemory()  # page message id -> tool
        self._turn_tool = BoundedMemory()  # turn id of a page message -> tool, until main replies
        self._approval_tools = BoundedMemory()  # approval id -> tools the rows went under
        self._names = BoundedMemory()  # agent id -> label, from the tree
        self._managers: dict[str, dict[str, Any]] | None = None  # None until the first tree

    def observe(self, name: str, data: dict[str, Any]) -> None:
        """Handle one published event (EventHub's observer signature)."""
        handler = {
            "message": self._message,
            "delivery": self._delivery,
            "approval": self._approval,
            "approval_resolved": self._resolved,
            "tree": self._tree,
        }.get(name)
        if handler is not None:
            handler(data)

    def _message(self, data: dict[str, Any]) -> None:
        via = data.get("via")
        if isinstance(via, str) and via.startswith(PAGE_VIA_PREFIX):
            tool = via[len(PAGE_VIA_PREFIX) :]
            self._message_tool.remember(str(data.get("id")), tool)
            self._log.append(tool, "sent", f'"{_cut(data.get("text"))}"')
        elif data.get("role") == "claude":
            tool = self._turn_tool.pop(str(data.get("turnId")), None)
            if tool is not None:  # popped, so only the first part of a reply writes a row
                self._log.append(tool, "reply", "Main answered (open in Home)")

    def _delivery(self, data: dict[str, Any]) -> None:
        tool = self._message_tool.get(str(data.get("messageId")))
        if tool is not None and data.get("turnId"):
            self._turn_tool.remember(str(data["turnId"]), tool)

    def _approval(self, data: dict[str, Any]) -> None:
        tool_name = str(data.get("tool") or "")
        tools = [SESSIONS_TOOL]
        if tool_name.startswith(MCP_PREFIX):
            server, _, tool_name = tool_name[len(MCP_PREFIX) :].partition("__")
            tools = [*self._owners.get(server, []), *tools]
        tools = list(dict.fromkeys(tools))  # sessions' own server is not doubled
        self._approval_tools.remember(str(data.get("id")), tools)
        agent = self._names.get(str(data.get("agent")), UNKNOWN_AGENT)
        text = f'{agent} asked to use {tool_name}: "{_cut(data.get("description"))}"'
        for tool in tools:
            self._log.append(tool, "asked", text)

    def _resolved(self, data: dict[str, Any]) -> None:
        tools = self._approval_tools.get(str(data.get("approvalId")), [])
        kind, text = ("allowed", "you allowed it")
        if not data.get("allow"):
            kind, text = "denied", f"denied: {data.get('outcome')}"
        for tool in tools:
            self._log.append(tool, kind, text)

    def _tree(self, data: dict[str, Any]) -> None:
        tree = data.get("tree")
        if not isinstance(tree, dict):
            return
        main = tree.get("main")
        if isinstance(main, dict):
            self._names.remember(str(main.get("id")), MAIN_LABEL)
        managers = {
            str(node.get("id")): node
            for node in tree.get("managers") or []
            if isinstance(node, dict)
        }
        for manager_id, node in managers.items():
            self._names.remember(manager_id, str(node.get("name") or manager_id))
        before, self._managers = self._managers, managers
        if before is None:  # the first tree is the baseline, not news
            return
        for manager_id, node in managers.items():
            self._manager_rows(node, before.get(manager_id))
        for manager_id, node in before.items():
            if manager_id not in managers:
                self._log.append(SESSIONS_TOOL, "removed", f"manager removed: {node.get('name')}")

    def _manager_rows(self, node: dict[str, Any], old: dict[str, Any] | None) -> None:
        """Rows for one manager: new, or a new percent."""
        if old is None:
            text = f"manager started: {node.get('name')} ({node.get('model')})"
            self._log.append(SESSIONS_TOOL, "started", text)
            return
        pct = node.get("progress_pct")
        if pct is not None and pct != old.get("progress_pct"):
            text = f"{node.get('name')} reported {pct}%"
            if node.get("next_step"):
                text += f": {node['next_step']}"
            self._log.append(SESSIONS_TOOL, "progress", text)
