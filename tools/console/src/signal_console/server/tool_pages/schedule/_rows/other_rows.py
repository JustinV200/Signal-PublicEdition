"""The rows that aren't scheduler items: tool schedules, setup's tasks and error rows.

Also the one row builder (`blank_row`) every row module fills in, so every row has every key.
"""

from typing import Any

from signal_console.server.tool_pages.schedule._rows.capabilities import (
    MAX_WORDS_CHARS,
    contract_caps,
    setup_caps,
)

SETUP_TRIGGER_WORDS = {
    "logon": "At logon",
    "daily": "Daily (Task Scheduler)",
    "interval": "Repeating (Task Scheduler)",
}
LINUX_TIMER_WORDS = "systemd timer"
OWN_TIMER_WORDS = "its own timer"
LOGON = "logon"
SOURCE_LABELS = {"scheduler": "Scheduler", "agent": "Agents", "setup": "Setup"}


def blank_row(**fields: Any) -> dict[str, Any]:
    """A row with every key present (null or empty), then `fields` over it."""
    row: dict[str, Any] = {
        "kind": "row",
        "key": "",
        "source": "",
        "source_label": "",
        "id": "",
        "item_id": None,
        "agent": None,
        "tool": None,
        "tool_name": "",
        "name": "",
        "trigger_words": "",
        "checked_words": None,
        "next_run": None,
        "since": None,
        "last_run": None,
        "state": "ended",
        "ended_words": None,
        "can_pause": False,
        "can_run_now": False,
        "can_remove": False,
        "can_edit": False,
        "can_restore": False,
        "is_protected": False,
        "why_not": {"pause": None, "run": None, "remove": None, "edit": None},
        "when": None,
        "options": [],
        "remove_impact": None,
        "is_logon": False,
        "changed_outside": None,
        "item": None,
    }
    return {**row, **fields}


def error_row(source: str, source_id: str, label: str, words: str) -> dict[str, Any]:
    """The one row a failed source shows."""
    return {
        "kind": "error",
        "key": f"error:{source_id}",
        "source": source,
        "source_label": label,
        "error": words,
    }


def contract_rows(tool: str, name: str, schedules: list[dict]) -> list[dict[str, Any]]:
    """The rows of one tool's `schedules --json` (the schedules contract)."""
    rows = []
    for schedule in schedules:
        schedule_id = schedule.get("id")
        if not isinstance(schedule_id, str):
            continue
        paused = bool(schedule.get("paused"))
        next_run = None if paused else _text_or_none(schedule.get("next_run"))
        state = "paused" if paused else ("scheduled" if next_run else "not_running")
        rows.append(
            blank_row(
                key=f"tool:{tool}:{schedule_id}",
                source="tool",
                source_label=name,
                id=schedule_id,
                tool=tool,
                name=str(schedule.get("name") or ""),
                trigger_words=_text_or_none(schedule.get("words")) or OWN_TIMER_WORDS,
                next_run=next_run,
                last_run=_contract_last_run(schedule),
                state=state,
                changed_outside=_capped(schedule.get("changed_outside")),
                **contract_caps(schedule, name),
            )
        )
    return rows


def _text_or_none(value: object) -> str | None:
    """`value` when it is non-empty text (a tool's output is untrusted), else None."""
    return value if isinstance(value, str) and value else None


def _capped(value: object) -> str | None:
    """`value` when it is non-empty text (a tool's output is untrusted), cut to the words cap."""
    return value[:MAX_WORDS_CHARS] if isinstance(value, str) and value else None


def _contract_last_run(schedule: dict) -> dict[str, Any] | None:
    if not _text_or_none(schedule.get("last_run")):
        return None
    return {
        "at": schedule["last_run"],
        "result": schedule.get("last_result"),
        "reason": schedule.get("last_detail") or "",
        "link": None,
    }


def setup_rows(tasks: list[dict], platform: str) -> list[dict[str, Any]]:
    """The rows of setup's scheduled tasks (`setup autostart`)."""
    rows = []
    for task in tasks:
        tool = task.get("tool")
        if not isinstance(tool, str):
            continue
        trigger = task.get("trigger")
        is_logon = trigger == LOGON
        words = SETUP_TRIGGER_WORDS.get(trigger, str(trigger))
        if platform == "linux" and not is_logon:
            words = LINUX_TIMER_WORDS
        next_run = task.get("next_run") if task.get("state") == "on" else None
        rows.append(
            blank_row(
                key=f"setup:{tool}",
                source="setup",
                source_label=SOURCE_LABELS["setup"],
                id=tool,
                tool=tool,
                tool_name=str(task.get("name") or "")[:MAX_WORDS_CHARS],
                name=str(task.get("task") or ""),
                trigger_words=words,
                next_run=next_run,
                last_run=_setup_last_run(task, is_logon),
                state=_setup_state(task, is_logon, next_run),
                is_logon=is_logon,
                changed_outside=_capped(task.get("outside")),
                **setup_caps(task, platform),
            )
        )
    return rows


def _setup_state(task: dict, is_logon: bool, next_run: object) -> str:
    raw = task.get("state")
    if raw == "missing":
        return "missing"
    if raw == "off":
        return "paused"
    if is_logon:
        return "on" if task.get("running") else "not_running"
    return "scheduled" if next_run else "not_running"


def _setup_last_run(task: dict, is_logon: bool) -> dict[str, Any] | None:
    if is_logon or not task.get("last_run"):
        return None
    return {"at": task["last_run"], "result": task.get("last_result"), "reason": "", "link": None}
