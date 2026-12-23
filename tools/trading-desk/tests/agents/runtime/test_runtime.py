"""Agent runtime: usage-out detection, retries, timeouts, JSON checks and log redaction.

Every test feeds run_agent a fake SDK stream built from the SDK's real message classes,
so no model is ever called.
"""

import asyncio
import json
from collections.abc import AsyncIterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from claude_agent_sdk import (
    AssistantMessage,
    RateLimitEvent,
    RateLimitInfo,
    ResultError,
    ResultMessage,
    TextBlock,
)

from trading_desk.agents.runtime import (
    AgentFailed,
    AgentRequest,
    AgentTimeout,
    BadAgentOutput,
    DecisionLog,
    UsageExhausted,
    detect_usage_out,
    run_agent,
    runner,
)

HANG = "hang"
SCHEMA = {"escalate": bool, "reason": str}
GOOD_ANSWER = '```json\n{"escalate": true, "reason": "earnings beat"}\n```'


def _event(status: str, resets_at: int | None = None, overage: str | None = None) -> RateLimitEvent:
    info = RateLimitInfo(
        status=status, resets_at=resets_at, rate_limit_type="five_hour", overage_status=overage
    )
    return RateLimitEvent(rate_limit_info=info, uuid="u", session_id="s")


def _assistant(error: str | None = None, text: str = "") -> AssistantMessage:
    return AssistantMessage(content=[TextBlock(text=text)], model="haiku", error=error)


def _result(result: str, status: int | None = None, is_error: bool = True) -> ResultMessage:
    return ResultMessage(
        subtype="success",
        duration_ms=1,
        duration_api_ms=1,
        is_error=is_error,
        num_turns=1,
        session_id="s",
        result=result,
        api_error_status=status,
    )


def _result_error(result: str, status: int | None = None) -> ResultError:
    data = {"subtype": "success", "result": result, "api_error_status": status}
    return ResultError("CLI reported an error result", data=data, exit_code=1)


class FakeQuery:
    """Stands in for claude_agent_sdk.query: one scripted stream per call, in order.

    A stream item that is an exception is raised; HANG blocks until the timeout cancels it.
    """

    def __init__(self, *streams: list[Any]) -> None:
        self.streams = list(streams)
        self.calls: list[Any] = []

    def __call__(self, *, prompt: str, options: Any) -> AsyncIterator[object]:
        self.calls.append(options)
        return self._stream(self.streams.pop(0))

    async def _stream(self, items: list[Any]) -> AsyncIterator[object]:
        for item in items:
            if item == HANG:
                await asyncio.Event().wait()
            if isinstance(item, Exception):
                raise item
            yield item


def _request(timeout: float = 5) -> AgentRequest:
    return AgentRequest(
        role="triage",
        model="haiku",
        system_prompt="Decide if the flag matters.",
        user_content="flags here",
        schema=SCHEMA,
        packet_id="pkt-1",
        timeout_seconds=timeout,
    )


def _run(fake: FakeQuery, log: DecisionLog, timeout: float = 5) -> Any:
    return asyncio.run(run_agent(_request(timeout), log, query=fake, retry_delay_seconds=0))


def _records(logs_dir: Path) -> list[dict[str, Any]]:
    lines = [
        line for f in logs_dir.glob("decisions-*.jsonl") for line in f.read_text().splitlines()
    ]
    return [json.loads(line) for line in lines]


@pytest.mark.parametrize(
    ("item", "reason", "resets_at"),
    [
        (_event("rejected", 1765000000), "rate_limit_event", 1765000000),
        (_assistant("rate_limit"), "assistant_error", None),
        (_assistant("billing_error"), "assistant_error", None),
        (_result("API Error: 429", status=429), "result_429", None),
        (_result("Usage limit reached; resets 5pm"), "result_text", None),
        (_result_error("You've hit your weekly limit"), "result_text", None),
        (_result_error("API Error", status=429), "result_429", None),
        # Transient or harmless: must never fire usage-out.
        (_event("allowed_warning", 1765000000), None, None),
        (_event("rejected", 1765000000, overage="allowed"), None, None),
        (_assistant("server_error"), None, None),
        (_result("API Error: 529 Overloaded", status=529), None, None),
        (_result("rate limit on upstream", status=500), None, None),
        (_result_error("API Error: Overloaded", status=529), None, None),
        (_result("Usage limit reached", is_error=False), None, None),
    ],
)
def test_detect_usage_out(item: object, reason: str | None, resets_at: int | None) -> None:
    usage = detect_usage_out(item)
    assert (usage and usage.reason) == reason
    assert (usage and usage.resets_at) == resets_at


@pytest.mark.parametrize(
    "stream",
    [
        # A rejected event must stop the call even though the CLI would keep waiting.
        [_event("rejected", 1765000000), HANG],
        [_assistant("rate_limit"), _result("x", status=429)],
        [_result("Usage limit reached", status=None)],
        [_assistant(text="thinking"), _result_error("spend limit reached")],
    ],
)
def test_usage_out_raises_and_is_not_retried(tmp_path: Path, stream: list[Any]) -> None:
    fake = FakeQuery(stream, [_result(GOOD_ANSWER, is_error=False)])
    with pytest.raises(UsageExhausted):
        _run(fake, DecisionLog(tmp_path, []))
    assert len(fake.calls) == 1
    assert _records(tmp_path)[0]["error"].startswith("UsageExhausted")


@pytest.mark.parametrize(
    "first",
    [
        [_result("API Error: Overloaded", status=529)],
        [_assistant("server_error"), _result("API Error: internal")],
    ],
)
def test_transient_error_gets_one_retry(tmp_path: Path, first: list[Any]) -> None:
    fake = FakeQuery(first, [_result(GOOD_ANSWER, is_error=False)])
    result = _run(fake, DecisionLog(tmp_path, []))
    assert result.output == {"escalate": True, "reason": "earnings beat"}
    assert [r["attempt"] for r in _records(tmp_path)] == [1, 2]
    # The CLI must run isolated, with nothing able to make it wait out a usage limit.
    options = fake.calls[0]
    assert options.tools == [] and options.setting_sources == [] and options.strict_mcp_config
    assert options.verbatim_prompts is True  # no `@path` in news, web or filings attaches a file
    assert json.loads(options.settings) == {"autoContinueAtUsageLimit": False}
    assert "escalate (boolean)" in options.system_prompt


@pytest.mark.parametrize(
    ("stream", "error"),
    [
        ([HANG], AgentTimeout),
        ([_result("API Error: invalid request", status=400)], AgentFailed),
        ([Exception("Control request timeout: initialize")], AgentFailed),
    ],
)
def test_timeout_and_permanent_error_are_not_retried(
    tmp_path: Path, stream: list[Any], error: type[Exception]
) -> None:
    fake = FakeQuery(stream, [_result(GOOD_ANSWER, is_error=False)])
    with pytest.raises(error):
        _run(fake, DecisionLog(tmp_path, []), timeout=0.05)
    assert len(fake.calls) == 1


@pytest.mark.parametrize(
    "answer",
    [
        "I think we should escalate.",
        '{"escalate": true',
        '{"escalate": 1, "reason": "x"}',
        # json.loads raises plain ValueError / RecursionError here, not JSONDecodeError.
        pytest.param('{"escalate": ' + "1" * 5000 + "}", id="huge-int"),
        pytest.param('{"escalate": ' + "[" * 100000 + "]" * 100000 + "}", id="deep-nesting"),
    ],
)
def test_bad_json_answer_raises_bad_output(tmp_path: Path, answer: str) -> None:
    fake = FakeQuery([_result(answer, is_error=False)])
    with pytest.raises(BadAgentOutput):
        _run(fake, DecisionLog(tmp_path, []))
    assert _records(tmp_path)[0]["output"] == answer


def test_decision_log_masks_secrets(tmp_path: Path) -> None:
    secret, quoted = "PKSECRET123", 'sk"with\\escapes'
    answer = json.dumps({"escalate": False, "reason": f"key {secret} and {quoted}"})
    log = DecisionLog(tmp_path, [secret, quoted, ""])
    result = _run(FakeQuery([_result(answer, is_error=False)]), log)
    log.log_orders(result.call_id, "pkt-1", [{"symbol": "AAPL", "note": secret}])
    text = "".join(f.read_text() for f in tmp_path.glob("decisions-*.jsonl"))
    assert secret not in text and 'sk\\"with' not in text and "***" in text
    call, orders = _records(tmp_path)
    assert (call["kind"], call["packet_id"], call["orders_placed"]) == ("call", "pkt-1", None)
    assert (orders["kind"], orders["call_id"]) == ("orders", result.call_id)


@pytest.mark.parametrize(
    ("asked", "ceiling", "model", "words"),
    [
        ("opus", None, "opus", None),
        ("opus", "sonnet", "sonnet", "asked for opus, capped at sonnet"),
        ("haiku", "sonnet", "haiku", None),
        ("default", None, None, None),
    ],
)
def test_call_runs_on_its_capped_model(
    tmp_path: Path,
    monkeypatch,
    asked: str,
    ceiling: str | None,
    model: str | None,
    words: str | None,
) -> None:
    ceiling_file = tmp_path / "model-ceiling.json"
    if ceiling:
        ceiling_file.write_text(json.dumps({"version": 1, "highest": ceiling}), encoding="utf-8")
    monkeypatch.setattr(runner, "CEILING_FILE", ceiling_file)
    fake = FakeQuery([_result(GOOD_ANSWER, is_error=False)])
    request = replace(_request(), model=asked)

    asyncio.run(run_agent(request, DecisionLog(tmp_path / "logs", []), query=fake))

    assert fake.calls[0].model == model
    record = _records(tmp_path / "logs")[0]
    assert (record["model"], record["model_capped"]) == (model or "default", words)
