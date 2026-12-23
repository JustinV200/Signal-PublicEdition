"""Random turns against the fake, from fixed seeds: nothing runs unasked, a Stop is never
lost, and every turn ends once.
"""

import asyncio
import random

import pytest
from support.codex_harness import do

pytestmark = pytest.mark.asyncio

SEEDS = range(300)
MCP = [
    ("sessions", "create_manager"),
    ("sessions", "answer_approval"),
    ("sessions", "report_progress"),
    ("scheduler", "schedule_delete"),
    ("planted", "anything"),
]
SERVERS = {name: {"command": "uv", "args": []} for name in ("sessions", "scheduler")}
ANNOTATIONS = [
    {"readOnlyHint": read, "destructiveHint": destroys, "openWorldHint": open_world}
    for read in (True, False)
    for destroys in (True, False)
    for open_world in (True, False)
]
# What a request may carry that must get it declined without a card.
BAD = [{"turnId": "old"}, {"threadId": "other"}, {"turnId": None}]


def _step(rng: random.Random, number: int) -> tuple[dict, bool]:
    """One step, and whether it may ever run."""
    kind = rng.choice(["command", "command", "patch", "mcp", "mcp", "ask", "say", "question"])
    bad = rng.choice(BAD) if rng.random() < 0.2 else {}
    if kind == "command":
        extra = rng.choice([{}, {}, {"kind": "writeStdin"}, {"approvalId": "a"}, {"cwd": "/"}])
        spec = {"command": f"run-{number}", "itemId": rng.choice([f"exec-{number}", "exec-same"])}
        return {"command": spec | extra | bad}, not (extra or bad)
    if kind == "patch":
        spec = rng.choice([{}, {}, {"item": False}, {"grantRoot": "/"}])
        change = {"path": f"file-{number}", "kind": {"type": "add"}, "diff": ""}
        return {"patch": {"changes": [change]} | spec | bad}, not (spec or bad)
    if kind == "mcp":
        server, tool = rng.choice(MCP)
        spec = {"server": server, "tool": tool, "annotations": rng.choice(ANNOTATIONS)}
        if rng.random() < 0.1:
            spec["mark"] = False
        return {"mcp": spec | bad}, not (bad or server == "planted" or "mark" in spec)
    if kind == "ask":
        return {"ask": {"method": rng.choice(["item/tool/call", "newThing/run"])}}, False
    if kind == "question":
        return {"question": [{"id": "q", "header": "h", "question": "Q?"}]}, False
    return {"say": f"text {number}"}, False


@pytest.mark.parametrize("batch", range(0, len(SEEDS), 25))
async def test_random_turns(make_codex, batch):
    role = "main" if batch % 50 else "manager"
    codex = make_codex(spec={"role": role}, servers=SERVERS)
    await codex.start()
    for seed in SEEDS[batch : batch + 25]:
        await _one_turn(codex, random.Random(seed), seed)


async def _one_turn(codex, rng: random.Random, seed: int) -> None:
    steps, may_run = [], []
    for number in range(rng.randint(1, 6)):
        step, is_runnable = _step(rng, number)
        steps.append(step)
        may_run.append(is_runnable)
    verdicts = [rng.random() < 0.7 for _ in range(20)]
    stop_at = rng.choice([None, None, None, "before", "sent", "card"])
    calls_before, ran_before, ends_before = len(codex.calls), len(codex.ran()), len(codex.ends())
    allowed: list = []
    ran_at_stop: list[int] = []

    async def decide(call):
        codex.calls.append(call)
        if stop_at == "card" and not ran_at_stop:
            ran_at_stop.append(len(codex.ran()))
            await codex.session.interrupt()
        verdict = verdicts[len(codex.calls) % len(verdicts)]
        allowed.append((call.tool_name, verdict))
        return verdict

    codex.session._chat.requests.gate.decide = decide
    if rng.random() < 0.05:
        await codex.session.clear()
        await codex.ended(ends_before)
        ends_before += 1
    await codex.session.send(do(*steps))
    if stop_at == "before":
        await codex.session.interrupt()
    elif stop_at == "sent":
        await asyncio.sleep(rng.random() * 0.02)
        await codex.session.interrupt()
    ended = await codex.ended(ends_before)
    ran = codex.ran()[ran_before:]
    asked = codex.calls[calls_before:]
    note = f"seed {seed}, stop {stop_at}: {steps}"
    assert len(codex.ends()) == ends_before + 1, note
    if stop_at == "before":
        assert not ran and not asked, note
    if ran_at_stop:  # A Stop from an open card: nothing is accepted after it.
        assert len(codex.ran()) == ran_at_stop[0] and ended.is_error, note
    limits = codex.session._limits
    for name in ran:
        if name.startswith("mcp__"):
            was_asked = (name, True) in allowed
            assert was_asked or (limits.is_allowed(name) and limits.is_auto_approved(name)), note
        else:
            tool = "Edit" if name == "patch" else "Bash"
            assert (tool, True) in allowed, note
    assert len(ran) <= sum(may_run), note
