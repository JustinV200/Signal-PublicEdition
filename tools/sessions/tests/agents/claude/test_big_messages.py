"""A message over the SDK's default 1 MB limit comes through and the session lives.

The real SDK client and transport read a real subprocess; only the CLI is a script.
"""

import sys
from pathlib import Path

import pytest
from claude_agent_sdk import AssistantMessage, ResultMessage
from claude_agent_sdk._internal.transport.subprocess_cli import SubprocessCLITransport

from claude_sessions.agents import LaunchSpec
from claude_sessions.agents.claude import build_options, create_sdk_client

BIG_TEXT_CHARS = 1_500_000
# Answers the initialize request, then each prompt with one big message and a result.
FAKE_CLI = f"""
import json, sys

def say(**message):
    print(json.dumps(message), flush=True)

for line in sys.stdin:
    request = json.loads(line)
    if request["type"] == "control_request":
        answer = {{"subtype": "success", "request_id": request["request_id"], "response": {{}}}}
        say(type="control_response", response=answer)
    elif request["type"] == "user":
        content = [{{"type": "text", "text": "x" * {BIG_TEXT_CHARS}}}]
        say(type="assistant", message={{"model": "haiku", "content": content}})
        say(type="result", subtype="success", duration_ms=1, duration_api_ms=1,
            is_error=False, num_turns=1, session_id="s")
"""


@pytest.mark.asyncio
async def test_a_message_over_1_mb_does_not_end_the_session(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    script = tmp_path / "fake_cli.py"
    script.write_text(FAKE_CLI, encoding="utf-8")
    monkeypatch.setattr(
        SubprocessCLITransport, "_build_command", lambda self: [sys.executable, str(script)]
    )
    monkeypatch.setenv("CLAUDE_AGENT_SDK_SKIP_VERSION_CHECK", "1")
    session_id = "11111111-1111-4111-8111-111111111111"
    spec = LaunchSpec(tmp_path, None, "default", session_id=session_id, agent_id="s-1")
    client = create_sdk_client(build_options(spec, None))
    await client.connect()
    try:
        # Twice: the session is still usable after the first big message.
        for prompt in ("one", "two"):
            await client.query(prompt)
            messages = []
            async for message in client.receive_messages():
                messages.append(message)
                if isinstance(message, ResultMessage):
                    break
            big = next(m for m in messages if isinstance(m, AssistantMessage))
            assert len(big.content[0].text) == BIG_TEXT_CHARS
    finally:
        await client.disconnect()
