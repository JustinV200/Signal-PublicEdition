"""run_agent: one Agent SDK call with a timeout, a JSON answer and a log record (5xx retried once).

Every role (triage, decider, reviewer, research) calls models through here, so usage-out
detection (spec 7.11), the decision log (7.14) and the CLI isolation live in one place.
"""

import asyncio
import hashlib
import json
import logging
from collections.abc import AsyncIterator, Callable
from contextlib import aclosing
from pathlib import Path
from typing import Any
from uuid import uuid4

from claude_agent_sdk import ClaudeAgentOptions
from claude_agent_sdk import query as sdk_query

from trading_desk.agents.runtime.decision_log import DecisionLog
from trading_desk.agents.runtime.errors import AgentError, AgentFailed, AgentTimeout
from trading_desk.agents.runtime.model_ceiling import Capped, cap_model, ceiling_file_for
from trading_desk.agents.runtime.output import json_instruction, parse_output
from trading_desk.agents.runtime.request import AgentRequest, AgentResult
from trading_desk.agents.runtime.stream import read_answer
from trading_desk.agents.runtime.untrusted import UNTRUSTED_RULE

type QueryFn = Callable[..., AsyncIterator[object]]

logger = logging.getLogger(__name__)

# The owner's model ceiling, in the main checkout (tests monkeypatch this).
CEILING_FILE = ceiling_file_for(Path(__file__))

MAX_ATTEMPTS = 2
RETRY_DELAY_SECONDS = 5.0
# Passed as --settings (the highest user-controlled layer). The CLI defaults this to on,
# which can make a call wait hours for a usage limit to reset instead of failing
# (spikes.md section 5). TODO: confirm with one live call that headless mode honours it;
# the wall-clock timeout is the backstop either way.
CLI_SETTINGS = json.dumps({"autoContinueAtUsageLimit": False})


async def run_agent(
    request: AgentRequest,
    log: DecisionLog,
    *,
    query: QueryFn = sdk_query,
    retry_delay_seconds: float = RETRY_DELAY_SECONDS,
) -> AgentResult:
    """Run one model call; retry once on a transient (5xx/529/server_error) error.

    Each attempt gets its own decision-log record, success or not. Timeouts aren't retried:
    a CLI silently waiting out a usage limit would otherwise hold the desk twice as long.

    Args:
        request: The call.
        log: Where the record goes.
        query: claude_agent_sdk.query; tests pass a fake stream.
        retry_delay_seconds: Wait before the retry.

    Returns:
        The parsed, schema-checked answer and its call id.

    Raises:
        UsageExhausted: Usage is out; never retried (the caller runs spec 7.11).
        AgentTimeout: The call passed request.timeout_seconds; not retried.
        AgentFailed: A non-transient error, or a transient one twice.
        BadAgentOutput: The answer wasn't JSON matching request.schema; not retried.
        OSError: The decision log couldn't be written.
    """
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            return await _attempt(request, log, query, attempt)
        except AgentFailed as error:
            if attempt == MAX_ATTEMPTS or not error.is_transient:
                raise
        await asyncio.sleep(retry_delay_seconds)
    raise AssertionError("unreachable: the last attempt returns or raises")


async def _attempt(
    request: AgentRequest, log: DecisionLog, query: QueryFn, attempt: int
) -> AgentResult:
    """One SDK call under the wall-clock timeout, logged whatever happens."""
    # Read at each call, so a lowered ceiling applies to the next call.
    capped = cap_model(request.model, CEILING_FILE)
    if capped.words:
        logger.info("%s: %s", request.role, capped.words)
    options = _options(request, capped.model)
    record = _base_record(request, options, attempt, capped)
    try:
        async with asyncio.timeout(request.timeout_seconds):
            # aclosing stops the CLI as soon as we have the result or give up on it.
            async with aclosing(query(prompt=request.user_content, options=options)) as stream:
                text = await read_answer(stream)
        output = parse_output(text, request.schema)
    except TimeoutError as error:
        # A rejected rate-limit event would already have raised UsageExhausted, so a
        # timeout here is a plain timeout, not usage-out.
        log.log_call(record | {"output": None, "error": "AgentTimeout"})
        raise AgentTimeout(f"no answer within {request.timeout_seconds} s") from error
    except AgentError as error:
        raw = getattr(error, "text", None)
        log.log_call(record | {"output": raw, "error": f"{type(error).__name__}: {error}"})
        raise
    log.log_call(record | {"output": output, "error": None})
    return AgentResult(output=output, call_id=record["call_id"])


def _options(request: AgentRequest, model: str | None) -> ClaudeAgentOptions:
    """SDK options: the (capped) model, a JSON-only system prompt, only the allowed tools, no MCP
    servers or settings files (so user hooks, CLAUDE.md and the repo's config can't leak
    into a trading call)."""
    system = "\n\n".join([request.system_prompt, UNTRUSTED_RULE, json_instruction(request.schema)])
    tools = list(request.allowed_tools)
    return ClaudeAgentOptions(
        model=model,
        system_prompt=system,
        tools=tools,
        allowed_tools=tools,
        setting_sources=[],
        # news, web and filing text is in user_content: no `@path` expansion or the like.
        verbatim_prompts=True,
        # No MCP servers at all: not the repo's .mcp.json, ~/.claude.json or connectors.
        strict_mcp_config=True,
        settings=CLI_SETTINGS,
    )


def _base_record(
    request: AgentRequest, options: ClaudeAgentOptions, attempt: int, capped: Capped
) -> dict[str, Any]:
    """The log fields known before the call. The prompt is digested, not stored."""
    prompt = f"{options.system_prompt}\n\n{request.user_content}"
    return {
        "call_id": uuid4().hex,
        "packet_id": request.packet_id,
        "role": request.role,
        "model": capped.model or "default",
        "model_capped": capped.words,
        "attempt": attempt,
        "prompt_sha256": hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
        "prompt_chars": len(prompt),
    }
