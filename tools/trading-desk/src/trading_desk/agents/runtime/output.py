"""JSON answers: the instruction that asks for one, and the parser that checks it.

A schema is a mapping of required key -> accepted type(s), e.g. {"escalate": bool,
"reason": str}. Extra keys are allowed; nested shapes are the caller's to check.
"""

import json
from collections.abc import Mapping
from typing import Any

from trading_desk.agents.runtime.errors import BadAgentOutput

type OutputSchema = Mapping[str, type | tuple[type, ...]]

# Models often wrap JSON in ``` fences or add a sentence around it; take the outermost object.
OBJECT_START, OBJECT_END = "{", "}"


# How each accepted Python type is named to the model. Without the type, a model asked for
# "answer" replies with prose ("Yes, 2 is even") where a boolean was wanted.
JSON_TYPE_NAMES: dict[type, str] = {
    bool: "boolean",
    str: "string",
    int: "number",
    float: "number",
    list: "array",
    dict: "object",
}


def json_instruction(schema: OutputSchema) -> str:
    """The line appended to a system prompt asking for one JSON object with these typed keys.

    Raises:
        KeyError: The schema uses a type with no JSON name (see JSON_TYPE_NAMES).
    """
    keys = ", ".join(f"{key} ({_type_name(accepted)})" for key, accepted in schema.items())
    return f"Reply with one JSON object and nothing else. Required keys: {keys}."


def _type_name(accepted: type | tuple[type, ...]) -> str:
    """ "boolean", or "string or number" for a tuple (int and float both say number once)."""
    kinds = accepted if isinstance(accepted, tuple) else (accepted,)
    return " or ".join(dict.fromkeys(JSON_TYPE_NAMES[kind] for kind in kinds))


def parse_output(text: str, schema: OutputSchema) -> dict[str, Any]:
    """Parse the model's answer and check every required key has an accepted type.

    Args:
        text: The model's final answer.
        schema: Required key -> type or tuple of types.

    Returns:
        The parsed object.

    Raises:
        BadAgentOutput: No JSON object, invalid JSON, a missing key or a wrong type.
    """
    start, end = text.find(OBJECT_START), text.rfind(OBJECT_END)
    if start < 0 or end < start:
        raise BadAgentOutput("answer has no JSON object", text)
    try:
        parsed = json.loads(text[start : end + 1])
    # ValueError covers JSONDecodeError and >4300-digit ints; RecursionError is deep nesting.
    except (ValueError, RecursionError) as error:
        raise BadAgentOutput(f"answer isn't valid JSON: {error}", text) from error
    if not isinstance(parsed, dict):
        raise BadAgentOutput("answer isn't a JSON object", text)
    for key, accepted in schema.items():
        if key not in parsed:
            raise BadAgentOutput(f"answer is missing key {key!r}", text)
        if not _has_type(parsed[key], accepted):
            raise BadAgentOutput(f"answer key {key!r} has the wrong type", text)
    return parsed


def _has_type(value: object, accepted: type | tuple[type, ...]) -> bool:
    """isinstance, except a bool never passes for int/float (JSON true isn't a number)."""
    kinds = accepted if isinstance(accepted, tuple) else (accepted,)
    if isinstance(value, bool) and bool not in kinds:
        return False
    return isinstance(value, kinds)
