"""The one tool-less Haiku turn behind brief triage (Claude Agent SDK).

No tools, no MCP, no settings, one turn, so the model can only emit text; the caller parses
it as JSON and checks every ref. Copied from tools/audiohub's sdk_session (tools stay
standalone). The SDK is imported inside the function so `brief show`, `brief mcp` and the
prompt hook never pay its import time.
"""

import asyncio
import os
import tempfile

from brief_tool.triage.prompt import SYSTEM_PROMPT

TRIAGE_MODEL = "haiku"
MODEL_TIMEOUT_S = 120
# With this set the CLI would bill the API instead of the owner's plan, so the turn never sees it.
API_KEY_VAR = "ANTHROPIC_API_KEY"


class TriageModelError(RuntimeError):
    """The model turn failed; the message is words (an error type or a timeout), not model text."""


def ask_triage_model(user_text: str) -> str:
    """Run one tool-less Haiku turn with SYSTEM_PROMPT and return its text.

    The process's ANTHROPIC_API_KEY is hidden for the turn (and restored after), so the SDK's
    child never bills the API.

    Raises:
        TriageModelError: any SDK error, an error result, or MODEL_TIMEOUT_S passing.
    """
    saved = os.environ.pop(API_KEY_VAR, None)
    try:
        return asyncio.run(asyncio.wait_for(_ask(user_text), MODEL_TIMEOUT_S))
    except TriageModelError:
        raise
    except TimeoutError as error:
        raise TriageModelError(f"timed out after {MODEL_TIMEOUT_S} s") from error
    except Exception as error:
        # Any SDK failure (a missing CLI, a dropped connection) means rules-only, never a crash.
        raise TriageModelError(type(error).__name__) from error
    finally:
        if saved is not None:
            os.environ[API_KEY_VAR] = saved


async def _ask(user_text: str) -> str:
    from claude_agent_sdk import (  # lazy: see the module docstring
        AssistantMessage,
        ClaudeAgentOptions,
        ClaudeSDKClient,
        ResultMessage,
        TextBlock,
    )

    options = ClaudeAgentOptions(
        model=TRIAGE_MODEL,
        system_prompt=SYSTEM_PROMPT,
        tools=[],  # no built-in tools at all
        setting_sources=[],  # no user or project settings or CLAUDE.md
        strict_mcp_config=True,  # ignore .mcp.json and user MCP servers
        max_turns=1,
        thinking={"type": "disabled"},
        verbatim_prompts=True,  # never expand @file mentions in the wait text
        cwd=tempfile.gettempdir(),  # a neutral cwd so nothing project-specific is found
        extra_args={"no-session-persistence": None},  # don't litter ~/.claude/projects
    )
    parts: list[str] = []
    async with ClaudeSDKClient(options=options) as client:
        await client.query(user_text)
        async for message in client.receive_response():
            if isinstance(message, AssistantMessage):
                if message.error:
                    raise TriageModelError(f"assistant error {message.error}")
                parts.extend(b.text for b in message.content if isinstance(b, TextBlock))
            elif isinstance(message, ResultMessage) and message.is_error:
                raise TriageModelError(f"turn failed {message.subtype}")
    return "".join(parts)
