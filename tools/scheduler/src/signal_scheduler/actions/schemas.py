"""The schema of every action kind in spec 7.18: which fields it takes and their limits.

Running an action is a later task's module; this only says what a valid action looks like.
This is the only module that registers `KINDS`; runner modules export `RUNNERS`.
Who may use which action (message_agent only on its own agent's wait, allowed commands
only from the approved list) is checked by the tasks that add those runners.
"""

import re
from collections.abc import Callable
from functools import partial
from typing import Any

from signal_scheduler.actions.kind import ActionKind
from signal_scheduler.checks import Errors, check_bool, check_known_keys, check_text

MAX_PROMPT_CHARS = 4000
MAX_ARGS_CHARS = 2000
MAX_NOTE_CHARS = 1000
MAX_REPO_CHARS = 260
MAX_MODEL_CHARS = 40
NOTIFY_CHANNELS = ("phone", "voice", "brief")
# Names an item may point at: skills ("review", "plugin:skill"), allowed commands, agent ids.
NAME_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}")

# field -> (required, check returning error words or None)
FieldRules = dict[str, tuple[bool, Callable[[Any], str | None]]]


def _check_name(value: Any) -> str | None:
    if isinstance(value, str) and NAME_PATTERN.fullmatch(value):
        return None
    return "Use letters, digits, '-', '_', '.' or ':' (up to 80), starting with a letter or digit."


def _check_channels(value: Any) -> str | None:
    if isinstance(value, list) and value and all(c in NOTIFY_CHANNELS for c in value):
        return None
    return f"Pick one or more of: {', '.join(NOTIFY_CHANNELS)}."


def _text(max_chars: int) -> Callable[[Any], str | None]:
    return partial(check_text, max_chars=max_chars)


def _validator(rules: FieldRules) -> Callable[[dict], Errors]:
    def validate(action: dict) -> Errors:
        errors = check_known_keys(action, set(rules) | {"kind"})
        for field, (required, check) in rules.items():
            if field not in action:
                if required:
                    errors[field] = "Fill this in."
                continue
            error = check(action[field])
            if error:
                errors[field] = error
        return errors

    return validate


def _kind(name: str, rules: FieldRules, say: Callable[[dict], str]) -> ActionKind:
    return ActionKind(name=name, validate=_validator(rules), describe=say)


KINDS = {
    kind.name: kind
    for kind in [
        _kind(
            "prompt_main",
            {"prompt": (True, _text(MAX_PROMPT_CHARS))},
            lambda action: "prompt to main",
        ),
        _kind(
            "start_manager",
            {
                "prompt": (True, _text(MAX_PROMPT_CHARS)),
                "repo": (True, _text(MAX_REPO_CHARS)),
                "model": (False, _text(MAX_MODEL_CHARS)),
            },
            lambda action: "start a manager",
        ),
        _kind(
            "run_skill",
            {"name": (True, _check_name), "args": (False, _text(MAX_ARGS_CHARS))},
            lambda action: f"run the {action['name']} skill",
        ),
        _kind(
            "tool_command",
            {"command": (True, _check_name)},
            lambda action: f"run the allowed command {action['command']}",
        ),
        _kind(
            "notify",
            {
                "channels": (True, _check_channels),
                "text": (True, _text(MAX_NOTE_CHARS)),
                # Also hand the fired event to main, inside the untrusted frame.
                "hand_to_main": (False, check_bool),
            },
            lambda action: (
                f"notify by {' and '.join(action['channels'])}"
                + (", and hand the event to main" if action.get("hand_to_main") else "")
            ),
        ),
        _kind(
            "message_agent",
            {"agent": (True, _check_name), "text": (False, _text(MAX_ARGS_CHARS))},
            lambda action: f"message agent {action['agent']}",
        ),
    ]
}
