"""The rows of scheduler items and agent waits, with the state rules (first match wins).

A scheduler item whose owner is `agent:<id>` is an agent's wait: it and the daemon's wait
for it make one row (key `wait:<id>`). A wait whose item is gone is an ended row.
"""

from collections.abc import Mapping
from typing import Any

from signal_console.server.tool_pages.schedule._rows.capabilities import (
    scheduler_caps,
    wait_caps,
)
from signal_console.server.tool_pages.schedule._rows.other_rows import SOURCE_LABELS, blank_row

AGENT_PREFIX = "agent:"
NO_NEXT_RUN = "it has no next run"
ITEM_GONE = "its schedule is gone"
BLOCKED_APPROVALS = ("not_approved", "changed")


def checked_words(checked: object) -> str | None:
    """How an event item is checked, in words (null for a time item)."""
    if not isinstance(checked, dict):
        return None
    if checked.get("method") == "poll":
        minutes = checked.get("minutes")
        return f"Checked every {minutes} minute{'' if minutes == 1 else 's'}"
    return "Arrives as it happens"


def item_state(item: Mapping[str, Any], approval_state: str) -> tuple[str, str | None]:
    """The item's state and, for `ended`, why."""
    is_time = (item.get("trigger") or {}).get("kind") == "time"
    if item.get("ended") or (is_time and not item.get("next_run") and not item.get("paused")):
        return "ended", item.get("ended") or NO_NEXT_RUN
    if item.get("paused"):
        return "paused", None
    is_command = (item.get("action") or {}).get("kind") == "tool_command"
    if is_command and approval_state in BLOCKED_APPROVALS:
        return "blocked", None
    if item.get("next_run"):
        return "scheduled", None
    if item.get("checked"):
        return "watching", None
    return "ended", NO_NEXT_RUN


def item_rows(items: list[dict], waits: list[dict], approval_state: str) -> list[dict[str, Any]]:
    """One row per scheduler item (an agent item joined to its wait), and an ended row for
    each wait whose item is gone."""
    waits_by_item = {wait["item_id"]: wait for wait in waits if wait.get("item_id")}
    known = {item.get("id") for item in items}
    rows = [_row(item, waits_by_item.get(item.get("id")), approval_state) for item in items]
    rows += [_gone_row(wait) for wait in waits if wait.get("item_id") not in known]
    return rows


def _row(item: dict, wait: dict | None, approval_state: str) -> dict[str, Any]:
    state, ended = item_state(item, approval_state)
    owner = str(item.get("owner") or "")
    words = str(item.get("trigger_words") or "")
    shared = {
        "item_id": item.get("id"),
        "trigger_words": words,
        "next_run": item.get("next_run"),
        "checked_words": checked_words(item.get("checked")),
        "last_run": item.get("last_run"),
        "state": state,
        "ended_words": ended,
        "item": item,
    }
    if not owner.startswith(AGENT_PREFIX):
        return blank_row(
            key=f"scheduler:{item.get('id')}",
            source="scheduler",
            source_label=SOURCE_LABELS["scheduler"],
            id=item.get("id"),
            name=str(item.get("name") or ""),
            can_pause=True,
            can_run_now=True,
            **scheduler_caps(),
            **shared,
        )
    agent = (wait or {}).get("agent") or owner.removeprefix(AGENT_PREFIX)
    what = (wait or {}).get("what") or words
    return blank_row(
        key=f"wait:{wait['id']}" if wait else f"scheduler:{item.get('id')}",
        source="agent",
        source_label=agent,
        id=(wait or item)["id"],
        agent=agent,
        name=f"Waiting for: {what}",
        since=(wait or {}).get("since"),
        **wait_caps(
            is_ended=state == "ended",
            is_gone=False,
            is_event=(item.get("trigger") or {}).get("kind") != "time",
        ),
        **shared,
    )


def _gone_row(wait: dict) -> dict[str, Any]:
    return blank_row(
        key=f"wait:{wait.get('id')}",
        source="agent",
        source_label=str(wait.get("agent")),
        id=wait.get("id"),
        agent=wait.get("agent"),
        name=f"Waiting for: {wait.get('what')}",
        since=wait.get("since"),
        state="ended",
        ended_words=ITEM_GONE,
        **wait_caps(is_ended=True, is_gone=True, is_event=False),
    )
