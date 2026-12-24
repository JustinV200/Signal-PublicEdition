"""Turn the sessions daemon's stream lines into the console's SSE events (spec 7.16, plan D8).

Pure functions: one daemon line in, the console events it becomes out, as
(name, data) pairs. What each event looks like is in this package's README.
Lines the page doesn't show (context use, `dropped`, and the tool calls of
all but named managers, see named_events.py) become no events here; the bridge
acts on those itself.

Ids follow the feed's dedupe rule (server/routes/stream.py): a whole message's
id is made from its agent, API message id and part (and whether it was
interrupted), so the same message from a live event and from a later snapshot
dedupes, while an interrupted re-send gets its own id and replaces the part.
"""

import hashlib
import re
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from signal_console.agents.bridge.named_events import tool_events, turn_end_events

Event = tuple[str, dict[str, Any]]
# Tree node keys holding local paths: the phone must never see them, and the page doesn't need them.
LOCAL_PATH_KEYS = frozenset({"repo_path", "worktree", "last_handoff"})
# A model named by its file (llama.cpp), bare or as "local/<path>" or "<path>, local".
MODEL_PATH = re.compile(r"(local/)?((?:[/~\\]|[A-Za-z]:[\\/]).*?)(, local)?")
# An id-less message is keyed by its text's digest, this many hex digits of it.
TEXT_DIGEST_CHARS = 16


def console_events(line: dict[str, Any]) -> list[Event]:
    """The console events one daemon stream line becomes.

    Args:
        line: A snapshot, history or live event line from the `subscribe` op.

    Returns:
        Zero or more (name, data) events, in the order to publish them.
    """
    translator = _TRANSLATORS.get(line.get("type", ""))
    events = translator(line) if translator is not None else []
    if line.get("private") is not True:
        return events
    return [(name, {**data, "private": True}) for name, data in events]


def message_event(agent: str, fields: dict[str, Any], turn_id: str | None) -> Event:
    """A whole agent message as a console `message` event (role "claude").

    Args:
        agent: The agent's id.
        fields: The daemon's message fields: message_id, part, text, interrupted.
        turn_id: The turn it answers, or None.
    """
    return (
        "message",
        {
            "id": message_id_for(agent, fields),
            "role": "claude",
            "kind": "chat",
            "agent": agent,
            "turnId": turn_id,
            "messageId": fields.get("message_id"),
            "part": fields.get("part"),
            "text": fields.get("text", ""),
            "interrupted": bool(fields.get("interrupted")),
            "at": _now(),
        },
    )


def message_id_for(agent: str, fields: dict[str, Any]) -> str:
    """The stable event id of an agent message (see the module docstring)."""
    api_id = fields.get("message_id")
    if api_id is None:
        # shortcut: two id-less messages with the same text share an id, so the page keeps
        # the first; agents almost always report an id. Key on seq if repeats go missing.
        digest = hashlib.sha256(str(fields.get("text", "")).encode()).hexdigest()
        key = f"text-{digest[:TEXT_DIGEST_CHARS]}"
    else:
        key = f"{api_id}:{fields.get('part')}"
    suffix = ":interrupted" if fields.get("interrupted") else ""
    return f"m:{agent}:{key}{suffix}"


def scrub_tree(tree: Any) -> dict[str, Any] | None:
    """The agent tree without local paths, or None when it isn't a tree.

    LOCAL_PATH_KEYS are dropped; a model named by its file keeps only the file's name.
    """
    if not isinstance(tree, dict):
        return None
    main = tree.get("main")
    managers = tree.get("managers")
    return {
        "main": _scrub_node(main) if isinstance(main, dict) else None,
        "managers": [_scrub_node(node) for node in managers if isinstance(node, dict)]
        if isinstance(managers, list)
        else [],
    }


def without_model_path(text: Any) -> Any:
    """A model string or label with a file's path cut to the file's name; others as given."""
    match = MODEL_PATH.fullmatch(text) if isinstance(text, str) else None
    if match is None:
        return text
    prefix, path, suffix = match.groups()
    name = re.split(r"[\\/]", path.rstrip("\\/"))[-1]
    return f"{prefix or ''}{name}{suffix or ''}"


def _scrub_node(node: dict[str, Any]) -> dict[str, Any]:
    kept = {key: value for key, value in node.items() if key not in LOCAL_PATH_KEYS}
    _scrub_model(kept)
    if isinstance(kept.get("subagents"), list):
        kept["subagents"] = [_scrub_subagent(sub) for sub in kept["subagents"]]
    return kept


def _scrub_subagent(sub: Any) -> Any:
    if not isinstance(sub, dict):
        return sub
    kept = dict(sub)
    _scrub_model(kept)
    return kept


def _scrub_model(node: dict[str, Any]) -> None:
    """Cut a file path out of a node's model fields, its reason included (in place)."""
    match = MODEL_PATH.fullmatch(node["model"]) if isinstance(node.get("model"), str) else None
    for key in ("model", "model_label"):
        if key in node:
            node[key] = without_model_path(node[key])
    why = node.get("model_why")
    if match is not None and isinstance(why, str):
        node["model_why"] = why.replace(match[2], without_model_path(match[2]))


def _snapshot(line: dict[str, Any]) -> list[Event]:
    tree = scrub_tree(line.get("tree"))
    return [("tree", {"tree": tree})] if tree is not None else []


def _history(line: dict[str, Any]) -> list[Event]:
    """An agent's recent messages, then the part it is streaming now (if any)."""
    agent = line["agent"]
    events = [message_event(agent, fields, None) for fields in line.get("messages") or []]
    streaming = line.get("streaming")
    if streaming:
        events.append(("streaming", {"id": _new_id(), "agent": agent, **_part(streaming)}))
    return events


def _delta(line: dict[str, Any]) -> list[Event]:
    data = {"id": _new_id(), "agent": line["agent"], "turnId": line.get("turn_id"), **_part(line)}
    if line.get("named") is True:
        data["isNamed"] = True  # A desktop shell gets these deltas, and no other agent's.
    return [("delta", data)]


def _message(line: dict[str, Any]) -> list[Event]:
    return [message_event(line["agent"], line, line.get("turn_id"))]


def _note(line: dict[str, Any]) -> list[Event]:
    data = {"id": _new_id(), "agent": line["agent"], "text": line.get("text", ""), "at": _now()}
    return [("note", data | {"priority": line.get("priority")})]


def _approval(line: dict[str, Any]) -> list[Event]:
    """A card to show; its id is the approval id the page answers with."""
    fields = ("route", "repo", "tool", "description")
    data = {"id": line["id"], "agent": line["agent"], "at": _asked_at(line)}
    # Only a True from the daemon counts; an older one sends none, and that reads as not whole.
    whole = {"isWhole": line.get("is_whole") is True}
    return [("approval", data | {field: line.get(field) for field in fields} | whole)]


def _approval_resolved(line: dict[str, Any]) -> list[Event]:
    data = {"id": _new_id(), "approvalId": line["id"], "agent": line["agent"]}
    return [
        ("approval_resolved", data | {"allow": line.get("allow"), "outcome": line.get("outcome")})
    ]


def _question(line: dict[str, Any]) -> list[Event]:
    """A question to show; its id is the question id the page answers with."""
    asked = line.get("questions")
    items = [item for item in asked if isinstance(item, dict)] if isinstance(asked, list) else []
    data = {"id": line["id"], "agent": line["agent"], "at": _asked_at(line)}
    data |= {field: line.get(field) for field in ("route", "asker", "repo")}
    # Set only when a room's agent asks; the page draws these, so anything but text is dropped.
    room = {"room": "room", "roomName": "room_name", "ask": "ask", "note": "note"}
    room |= {"askerId": "asker_id", "askerKey": "asker_key"}
    data |= {name: _text(line.get(field)) for name, field in room.items()}
    # Said apart from the texts, so a field of an odd type still marks a room question.
    data["fromRoom"] = any(line.get(field) not in (None, "") for field in room.values())
    return [("question", data | {"questions": [_question_fields(item) for item in items]})]


def _text(value: Any) -> str | None:
    return value if isinstance(value, str) else None


def _question_fields(item: dict[str, Any]) -> dict[str, Any]:
    """One question in the console's naming (`multi_select` becomes `multiSelect`)."""
    return {
        "question": item.get("question", ""),
        "header": item.get("header", ""),
        "options": item.get("options") or [],
        "multiSelect": bool(item.get("multi_select")),
        "recommended": item.get("recommended"),
    }


def _question_resolved(line: dict[str, Any]) -> list[Event]:
    data = {"id": _new_id(), "questionId": line["id"], "agent": line["agent"]}
    return [("question_resolved", data | {"outcome": line.get("outcome")})]


def _part(fields: dict[str, Any]) -> dict[str, Any]:
    """A text part's fields in the console's naming."""
    return {
        "messageId": fields.get("message_id"),
        "part": fields.get("part"),
        "text": fields.get("text", ""),
    }


def _new_id() -> str:
    return uuid.uuid4().hex


def _asked_at(line: dict[str, Any]) -> str:
    """When a request was asked: the daemon says so for one it sends again, else now."""
    return _text(line.get("asked_at")) or _now()


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


_TRANSLATORS: dict[str, Callable[[dict[str, Any]], list[Event]]] = {
    "snapshot": _snapshot,
    "history": _history,
    "delta": _delta,
    "message": _message,
    "tool_use": tool_events,
    "state": turn_end_events,
    "note": _note,
    "approval": _approval,
    "approval_resolved": _approval_resolved,
    "question": _question,
    "question_resolved": _question_resolved,
}
