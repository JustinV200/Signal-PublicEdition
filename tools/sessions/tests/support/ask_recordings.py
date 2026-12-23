"""recorded_ask: s01's AskUserQuestion recordings as a tool input and the CLI's echo of the answer.

The `can_use_tool` calls aren't in the recorded stream, but their input
matches the tool_use block's (sdk-questions-commands.md, "Recordings").
"""

import json
from typing import Any

from support.fakes import RECORDINGS


def recorded_ask(name: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """An s01 ask recording's AskUserQuestion input and the CLI's tool_use_result for it.

    Args:
        name: "ask_answered" or "ask_skipped".

    Returns:
        (the tool_use block's input, the result echoing its questions and answers).
    """
    lines = (RECORDINGS / f"{name}.jsonl").read_text(encoding="utf-8").splitlines()
    messages = [json.loads(line) for line in lines]
    tool_input = next(
        block["input"]
        for message in messages
        if message["type"] == "assistant"
        for block in message["message"]["content"]
        if block.get("name") == "AskUserQuestion"
    )
    tool_result = next(m["tool_use_result"] for m in messages if "tool_use_result" in m)
    return tool_input, tool_result
