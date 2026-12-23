"""cap_model_command: a "/model" prompt can't pick a model above the ceiling."""

import asyncio

import pytest

from claude_sessions.agents.claude.adapter import ClaudeSession
from claude_sessions.models import cap_model_command


def _set_ceiling(model_files, highest: str | None) -> None:
    """Write the ceiling file (None leaves it missing, which means no limit)."""
    if highest is not None:
        model_files[1].write_text(f'{{"version": 1, "highest": "{highest}"}}', encoding="utf-8")


@pytest.mark.parametrize(
    ("prompt", "ceiling", "result"),
    [
        ("/model fable", "opus", "/model opus"),
        ("  /MODEL claude-fable-1 now", "opus", "/model opus"),
        ("/model fable\nmore", "opus", "/model opus"),
        ("/model default", "opus", "/model opus"),
        ("/model sonnet", "opus", "/model sonnet"),
        ("/model", "opus", "/model"),
        ("/models fable", "opus", "/models fable"),
        ("please /model fable", "opus", "please /model fable"),
        ("/model fable", None, "/model fable"),
    ],
)
def test_model_command_is_capped(model_files, prompt, ceiling, result) -> None:
    _set_ceiling(model_files, ceiling)

    assert cap_model_command(prompt) == result


def test_send_caps_a_model_command(model_files) -> None:
    _set_ceiling(model_files, "opus")
    sent: list[str] = []

    class FakeClient:
        async def query(self, prompt: str) -> None:
            sent.append(prompt)

    asyncio.run(ClaudeSession(FakeClient()).send("/model fable"))  # type: ignore[arg-type]

    assert sent == ["/model opus"]
