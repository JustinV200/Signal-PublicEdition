"""Usage-out mode: entered on UsageExhausted (one text), left on the next real model answer
(one text), never on triage's fallback."""

import asyncio

from trading_desk.agents.runtime import UsageExhausted, UsageOut
from trading_desk.agents.triage import TriageResult
from trading_desk.daemon.cycles import CycleRequest, run_decision, triage_batch
from trading_desk.daemon.cycles.usage_out import ENTER_TEXT, RESUME_TEXT


def test_usage_out_texts_once_on_entry_and_once_on_resume(make_desk):
    exhausted = UsageExhausted(UsageOut("rate_limit_event", None))
    desk = make_desk([exhausted, exhausted, [], []])
    modes = []

    async def run() -> None:
        for _ in range(4):
            await run_decision(desk, "aggressive", CycleRequest("premarket"))
            modes.append(desk.state.is_usage_out)

    asyncio.run(run())
    assert modes == [True, True, False, False]
    assert desk.notifier.texts == [ENTER_TEXT, RESUME_TEXT]


def test_triage_fallback_does_not_end_usage_out(make_desk):
    desk = make_desk()
    desk.state.is_usage_out = True
    answers = [TriageResult(is_fallback=True), TriageResult()]

    async def scripted_triage(flags, held) -> TriageResult:
        return answers.pop(0)

    desk.triage = scripted_triage
    asyncio.run(triage_batch(desk, ()))
    assert desk.state.is_usage_out and desk.notifier.texts == []
    asyncio.run(triage_batch(desk, ()))  # a real model answer
    assert not desk.state.is_usage_out and desk.notifier.texts == [RESUME_TEXT]
