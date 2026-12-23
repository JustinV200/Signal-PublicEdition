"""What the phone's event stream leaves out of agent errors and daemon notes.

The daemon words failures as `<what failed>: <exception text>`, which can name local paths.
The desktop page keeps the detail; the phone gets a generic line and the detail
stays on the PC (the daemon's log). Used by `remote_event` in handlers.py.
"""

import re
from typing import Any

from signal_console.server.private_events import without_private

# Shown in place of a tree node's `error`.
GENERIC_ERROR = "This agent hit an error (the details are on the PC)."
# Daemon notes word failures "<what failed>: <exception text>" (e.g. "Couldn't
# compact the context: ...", "<repo> session hit an error: ..."). This fails closed:
# a phone note is cut at its first ": " unless it starts like one of these known notes,
# whose tail is fixed wording or the model's own reply, never an exception. A new
# note with a colon is cut until it is added here.
_SAFE_NOTE = re.compile(
    r"^(Context compacted|Main stopped:|[^:\n]+ session finished:"
    r"|Moved to [^\n]+\. The old conversation is kept: [\w-]+\.$)"
)
_CUT_AT = ": "
# Why an agent runs on its model (`model_why`, `moved_why`) is cut the same way: a move off a
# local model words it "Moved from <model>: <error text>.". These are the fixed words with a
# colon that sessions writes there (models/abliterated, daemon/helpers, models/picks).
_FIXED_WHY = (
    "Normal version: ",
    " style: ",
    "Local first: ",
    "was skipped: it isn't offered right now.",
    "was skipped: the rules don't allow it now.",
)
_WHY_FIELDS = ("model_why", "moved_why")
_DETAILS_ON_PC = "(the details are on the PC)"
# A failed task's `you` line: "Failed, look at it: <exception text>".
_FAILED_YOU = "Failed, look at it:"
_TASK_GROUPS = ("active", "queued", "done")


def redact_event(name: str, data: dict[str, Any]) -> dict[str, Any]:
    """The `tree`, `note` or `tasks` event's data without exception text; others pass as given."""
    if name == "tree":
        return {"tree": _redact_tree(without_private(data.get("tree")))}
    if name == "tasks":
        return _redact_tasks(data)
    if name == "note" and isinstance(data.get("text"), str):
        text = data["text"]
        if _CUT_AT in text and not _SAFE_NOTE.match(text):
            return data | {"text": f"{text.split(_CUT_AT, 1)[0]} {_DETAILS_ON_PC}."}
    return data


def _redact_tree(tree: Any) -> Any:
    if not isinstance(tree, dict):
        return tree
    managers = tree.get("managers")
    return {
        "main": _redact_node(tree.get("main")),
        "managers": [_redact_node(node) for node in managers] if isinstance(managers, list) else [],
    }


def _redact_node(node: Any) -> Any:
    if not isinstance(node, dict):
        return node
    if node.get("error"):
        node = node | {"error": GENERIC_ERROR}
    # A failed switch's line carries the reason; progress and called-off lines are fixed words.
    switch = node.get("model_switch")
    if isinstance(switch, dict) and switch.get("state") == "failed":
        text = f"Couldn't switch to {switch.get('to_label')} {_DETAILS_ON_PC}."
        node = node | {"model_switch": switch | {"text": text}}
    for field in _WHY_FIELDS:
        if isinstance(node.get(field), str):
            node = node | {field: _redact_why(node[field])}
    return node


def _redact_why(why: str) -> str:
    rest = why
    for words in _FIXED_WHY:
        rest = rest.replace(words, "")
    if _CUT_AT not in rest:
        return why
    return f"{why.split(_CUT_AT, 1)[0]} {_DETAILS_ON_PC}."


def _redact_tasks(data: dict[str, Any]) -> dict[str, Any]:
    out = dict(data)
    for group in _TASK_GROUPS:
        tasks = data.get(group)
        if isinstance(tasks, list):
            out[group] = [_redact_task(task) for task in tasks]
    return out


def _redact_task(task: Any) -> Any:
    if isinstance(task, dict) and str(task.get("you", "")).startswith(_FAILED_YOU):
        return task | {"you": "Failed, look at it (the details are on the PC)."}
    return task
