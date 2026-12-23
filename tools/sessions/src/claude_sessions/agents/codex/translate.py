"""app-server notifications -> Signal's events. Unknown or malformed ones give none."""

from collections.abc import Mapping

from claude_sessions.agents.codex.turn import CodexTurn
from claude_sessions.agents.events import (
    AgentEvent,
    AssistantText,
    Compacted,
    ContextUsage,
    PlanUsage,
    TextDelta,
    ToolUse,
)

# windowDurationMins -> Signal's window name; others are ignored.
WINDOW_NAMES = {300: "five_hour", 10080: "seven_day"}


def events(method: str, params: Mapping, turn: CodexTurn | None) -> list[AgentEvent]:
    """What one notification of the thread in use stands for.

    Args:
        method: The notification.
        params: Its params.
        turn: The open turn, which takes the reply's text; None between turns.
    """
    if method == "thread/tokenUsage/updated":
        return _context(params.get("tokenUsage"))
    if method == "account/rateLimits/updated":
        return _limits(params.get("rateLimits"))
    if turn is None:
        return []
    if method == "item/agentMessage/delta":
        item_id, delta = params.get("itemId"), params.get("delta")
        is_text = isinstance(item_id, str) and isinstance(delta, str) and delta
        return [TextDelta(item_id, delta)] if is_text else []
    item = params.get("item")
    if not isinstance(item, Mapping) or not isinstance(item.get("id"), str):
        return []
    if method == "item/started":
        return _tool(item)
    return _completed(item, turn) if method == "item/completed" else []


def _completed(item: Mapping, turn: CodexTurn) -> list[AgentEvent]:
    if item.get("type") == "contextCompaction":
        turn.is_compacted = True
        return [Compacted("manual" if turn.is_compaction else "auto")]
    text = item.get("text")
    if item.get("type") != "agentMessage" or not isinstance(text, str) or not text.strip():
        return []
    turn.final_text = text
    return [AssistantText(text, item["id"])]


def _tool(item: Mapping) -> list[AgentEvent]:
    kind = item.get("type")
    if kind == "commandExecution":
        return [ToolUse(item["id"], "Bash", {"command": str(item.get("command", ""))})]
    if kind == "fileChange":
        changes = item.get("changes")
        paths = [str(c.get("path")) for c in changes or [] if isinstance(c, Mapping)]
        return [ToolUse(item["id"], "Edit", {"file_path": ", ".join(paths)})]
    if kind == "mcpToolCall":
        given = item.get("arguments")
        name = f"mcp__{item.get('server')}__{item.get('tool')}"
        return [ToolUse(item["id"], name, given if isinstance(given, Mapping) else {})]
    return []


def _context(usage: object) -> list[AgentEvent]:
    if not isinstance(usage, Mapping) or not isinstance(usage.get("last"), Mapping):
        return []
    used, window = usage["last"].get("totalTokens"), usage.get("modelContextWindow")
    if type(used) is not int or type(window) is not int or used < 0 or window <= 0:
        return []
    return [ContextUsage(used, window)]


def _limits(limits: object) -> list[AgentEvent]:
    """Plan windows; without a sign-in both are null, and nothing is said."""
    windows: dict[str, tuple[float, int]] = {}
    for key in ("primary", "secondary"):
        window = limits.get(key) if isinstance(limits, Mapping) else None
        if not isinstance(window, Mapping):
            continue
        name = WINDOW_NAMES.get(window.get("windowDurationMins"))
        used, resets = window.get("usedPercent"), window.get("resetsAt")
        if name is not None and isinstance(used, int | float):
            windows[name] = (used / 100, resets if type(resets) is int else 0)
    return [PlanUsage(windows, "codex")] if windows else []
