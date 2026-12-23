"""A fake `scheduler` CLI for the agent-wait tests (daemon.waits.SchedulerLink's run_cli).

It keeps items and run records in memory and answers the way the real CLI's --json does:
{"ok": true, ...} or {"ok": false, "error": words}. Writes need the token, as the real
CLI's do, so a test sees the daemon passing it. `fire` stands in for the scheduler daemon
running a wait's item.
"""

from datetime import datetime
from typing import Any

WRITE_COMMANDS = frozenset({"add", "edit", "pause", "resume", "delete", "run"})
ITEM_ID_FORMAT = "s-{:08x}"


class FakeSchedulerCli:
    """Answers scheduler commands from memory; records every argv in `calls`."""

    def __init__(self, token: str) -> None:
        self.token = token
        self.items: dict[str, dict[str, Any]] = {}
        self.runs: list[dict[str, Any]] = []
        self.calls: list[list[str]] = []
        self.edit_refusal: str | None = None  # Set to make `edit` refuse with these words.
        self._next_id = 1

    async def __call__(self, argv: list[str], stdin: Any, token: str | None) -> dict[str, Any]:
        self.calls.append(argv)
        command = argv[0]
        if command in WRITE_COMMANDS and token != self.token:
            return {"ok": False, "error": "Refused: the token doesn't match the scheduler's."}
        if command == "add":
            return self._add(stdin, argv[argv.index("--creator") + 1])
        if command == "edit":
            return self._edit(argv[1], stdin)
        if command == "show":
            return self._show(argv[1])
        if command == "delete":
            item = self.items.pop(argv[1], None)
            return {"ok": True, "item": item} if item else _unknown(argv[1])
        if command == "list":
            return {"ok": True, "items": list(self.items.values())}
        if command == "history":
            return {"ok": True, "runs": list(self.runs)}
        raise AssertionError(f"the fake scheduler doesn't do {argv}")

    def fire(self, item_id: str, result: str = "ran", reason: str = "") -> dict[str, Any]:
        """Record one run of the item, as the scheduler daemon does; returns the item."""
        self.runs.append({"item_id": item_id, "result": result, "reason": reason})
        return self.items[item_id]

    def _add(self, fields: dict[str, Any], creator: str) -> dict[str, Any]:
        item_id = ITEM_ID_FORMAT.format(self._next_id)
        self._next_id += 1
        self.items[item_id] = {**fields, "id": item_id, "created_by": creator}
        return {"ok": True, "item": self.items[item_id]}

    def _edit(self, item_id: str, fields: dict[str, Any]) -> dict[str, Any]:
        if self.edit_refusal:
            return {"ok": False, "error": self.edit_refusal}
        if item_id not in self.items:
            return _unknown(item_id)
        self.items[item_id].update(fields)
        return {"ok": True, "item": self.items[item_id]}

    def _show(self, item_id: str) -> dict[str, Any]:
        item = self.items.get(item_id)
        if item is None:
            return _unknown(item_id)
        trigger = item["trigger"]
        at = trigger.get("at") if trigger.get("schedule") == "once" else None
        next_runs = [datetime.fromisoformat(at).astimezone().isoformat()] if at else []
        return {"ok": True, "item": item, "next_runs": next_runs}


def _unknown(item_id: str) -> dict[str, Any]:
    return {"ok": False, "error": f"No item has the id {item_id}."}
