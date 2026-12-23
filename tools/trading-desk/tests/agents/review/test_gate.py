"""decide_and_review: the reviewer gates every order, with one revise round (spec 7.16),
after any on-demand research rounds the decider asks for."""

import asyncio
import json
import re
from dataclasses import replace
from pathlib import Path

import pytest

from trading_desk.agents.decider import (
    RESEARCH_NUDGE,
    RESEARCH_PARAGRAPH,
    STANCES,
    STATUS_ANSWERED,
    CallConfig,
    DeciderConfig,
    ResearchAnswer,
)
from trading_desk.agents.review import ReviewSetup, decide_and_review
from trading_desk.agents.runtime import AgentFailed, DecisionLog, UsageExhausted, UsageOut

PRIVATE = "DECIDER-PRIVATE-NOTES"
RATIONALE = "volume spike on earnings beat"
FRAME = r"<(untrusted_\w+_content)>.*?</\1>"
APPROVED = r"<untrusted_approved_orders_content>(.*?)</untrusted_approved_orders_content>"
USAGE_OUT = UsageExhausted(UsageOut("rejected", None))


def _setup(runner, tmp_path: Path) -> ReviewSetup:
    log = DecisionLog(tmp_path, [])
    config = CallConfig("opus", 60, log, runner)
    return ReviewSetup(DeciderConfig(config), config)


def _answer(trades: list, **extra) -> dict:
    return {"trades": trades, "daily_summary": "", "notes": PRIVATE} | extra


def _verdict(approve: object, pid: str = "call1#0") -> dict:
    return {"proposal_id": pid, "approve": approve, "reason": "raw verdict"}


WITHDRAWN = ["decider", "day_reviewer", "decider"]


@pytest.mark.parametrize(
    ("revise_trades", "approvals", "approved_ids", "roles", "dropped_ids"),
    [
        # Approved first time: no revise round.
        (None, [[True]], ["call1#0"], ["decider", "day_reviewer"], []),
        # Rejected, revised, approved: the revision (a new id) is placed.
        ([{}], [[False], [True]], ["call3#0"], ["decider", "day_reviewer"] * 2, []),
        # Rejected twice: dropped.
        ([{}], [[False], [False]], [], ["decider", "day_reviewer"] * 2, [["call3#0"]]),
        # Rejected, then withdrawn: no second review.
        ([], [[False]], [], WITHDRAWN, [["call1#0"]]),
        # Fail closed: a missing, malformed or contradicted verdict is a rejection.
        ([], [[_verdict(True, "other")]], [], WITHDRAWN, [["call1#0"]]),
        ([], [[_verdict("yes")]], [], WITHDRAWN, [["call1#0"]]),
        ([], [[_verdict(True), _verdict(False)]], [], WITHDRAWN, [["call1#0"]]),
    ],
)
def test_review_loop(
    pack, trade_item, make_runner, tmp_path,
    revise_trades, approvals, approved_ids, roles, dropped_ids,
) -> None:  # fmt: skip
    answers = [_answer([trade_item()], daily_summary=PRIVATE)]
    if revise_trades is not None:
        answers.append(_answer([trade_item(qty=5) for _ in revise_trades]))
    runner = make_runner(answers, approvals)
    batch = asyncio.run(decide_and_review(pack, "pkt-1", _setup(runner, tmp_path)))
    assert [t.proposal.proposal_id for t in batch.approved] == approved_ids
    # Code tags every approved trade (XYZ has no flag of its own on this escalation).
    assert [t.source for t in batch.approved] == ["other"] * len(approved_ids)
    # Each approved trade carries the reviewer's reason for approving it.
    assert all(t.review_note == "ok" for t in batch.approved)
    assert [r.role for r in runner.requests] == roles
    assert [re.findall(r"call\d#\d", line) for line in batch.dropped] == dropped_ids
    for request in runner.requests:
        # The decider's words reach another call only inside an untrusted frame.
        assert RATIONALE not in re.sub(FRAME, "", request.user_content, flags=re.S)
        if request.role == "day_reviewer":
            # The reviewer sees the proposals, never the decider's raw answer beyond them.
            assert PRIVATE not in request.user_content
            assert RATIONALE in request.user_content


@pytest.mark.parametrize(
    ("revise_answer", "approvals", "approved_ids"),
    [
        (None, [USAGE_OUT], UsageExhausted),  # first review
        ("revised", [[True, False], USAGE_OUT], UsageExhausted),  # second review
        # A failed revise call keeps what the first review approved.
        (AgentFailed("overloaded", is_transient=True), [[True, False]], ["call1#0"]),
    ],
)
def test_call_failures(
    pack, trade_item, make_runner, tmp_path, revise_answer, approvals, approved_ids
) -> None:
    answers = [_answer([trade_item(), trade_item(symbol="ABC")])]
    if revise_answer is not None:
        is_revised = revise_answer == "revised"
        answers.append(_answer([trade_item(symbol="ABC")]) if is_revised else revise_answer)
    runner = make_runner(answers, approvals)
    run = decide_and_review(pack, "pkt-1", _setup(runner, tmp_path))
    if approved_ids is UsageExhausted:
        with pytest.raises(UsageExhausted):
            asyncio.run(run)
    else:
        batch = asyncio.run(run)
        assert [t.proposal.proposal_id for t in batch.approved] == approved_ids
    # Every revise-round call is shown the orders already approved, to catch duplicates.
    for request in runner.requests[2:]:
        frame = re.search(APPROVED, request.user_content, re.S)
        assert frame and "call1#0" in frame.group(1)


@pytest.mark.parametrize(
    ("preset", "stance_preset"),
    [("conservative", "conservative"), ("aggressive", "aggressive"), ("custom", "balanced")],
)
def test_every_call_carries_the_books_stance(
    pack, trade_item, make_runner, tmp_path, preset, stance_preset
) -> None:
    # A full loop (reject, revise, approve), so all four calls are checked.
    answers = [_answer([trade_item()]), _answer([trade_item(qty=5)])]
    runner = make_runner(answers, [[False], [True]])
    book_pack = replace(pack, preset=preset)
    asyncio.run(decide_and_review(book_pack, "pkt-1", _setup(runner, tmp_path)))
    others = [text for name, text in STANCES.items() if name != stance_preset]
    assert len(runner.requests) == 4
    for request in runner.requests:
        assert STANCES[stance_preset] in request.system_prompt
        assert not any(text in request.system_prompt for text in others)


class FakeLookup:
    """Stands in for the daemon's research lookup: answers every question, records rounds."""

    def __init__(self) -> None:
        self.rounds: list[list[str]] = []

    async def __call__(self, book: str, requests: tuple, packet_id: str) -> tuple:
        self.rounds.append([r.question for r in requests])
        return tuple(
            ResearchAnswer(r, STATUS_ANSWERED, f"FOUND-{r.question}", ("https://x.example/",))
            for r in requests
        )


def _ask(*questions: str) -> list[dict]:
    return [{"symbol": "NVDA", "question": q} for q in questions]


def _logged_rounds(tmp_path: Path) -> list[dict]:
    lines = [json.loads(line) for f in tmp_path.glob("*.jsonl") for line in f.open()]
    return [line for line in lines if line["kind"] == "research"]


def test_research_rounds_accumulate_findings_and_reuse_repeats(
    pack, trade_item, make_runner, tmp_path
) -> None:
    answers = [
        # The in-answer duplicate is dropped before the lookup, like a repeat across rounds.
        _answer([trade_item()], research=_ask("Why down?", "Guidance?", " WHY down? ")),
        _answer([], research=_ask("why   DOWN?", "Sector news?")),  # one repeat, one new
        _answer([trade_item(qty=5)], reason=" guidance held;\n dip bought "),  # decides
    ]
    runner, lookup = make_runner(answers, [[True]]), FakeLookup()
    setup = replace(_setup(runner, tmp_path), lookup=lookup)
    batch = asyncio.run(decide_and_review(pack, "pkt-1", setup))
    # The asking answer's trade was ignored; the final answer's trade was reviewed.
    assert [t.proposal.proposal_id for t in batch.approved] == ["call3#0"]
    assert batch.reason == "guidance held; dip bought"  # the final answer's, on one line
    assert any("trades ignored" in line for line in batch.dropped)
    assert lookup.rounds == [["Why down?", "Guidance?"], ["Sector news?"]]
    final, reviewer = runner.requests[2], runner.requests[3]
    for found in ("FOUND-Why down?", "FOUND-Guidance?", "FOUND-Sector news?"):
        assert found in final.user_content and found in reviewer.user_content
        assert found not in re.sub(FRAME, "", final.user_content, flags=re.S)
    assert "why   DOWN?" in final.user_content  # reported back as a repeat
    assert RESEARCH_PARAGRAPH in final.system_prompt  # the offer stands after a new question
    assert RESEARCH_PARAGRAPH not in reviewer.system_prompt
    assert [r["round"] for r in _logged_rounds(tmp_path)] == [1, 2]


@pytest.mark.parametrize("has_lookup", [True, False])
def test_research_offer_ends_on_repeats_and_is_absent_without_a_lookup(
    pack, trade_item, make_runner, tmp_path, has_lookup
) -> None:
    answers = [_answer([trade_item()], research=_ask("Why down?"))]
    if has_lookup:
        answers += [
            _answer([], research=_ask("Why down?")),  # only a repeat: the offer ends
            _answer([trade_item(qty=5)], research=_ask("More?")),  # ignored: no offer
        ]
    runner, lookup = make_runner(answers, [[True]]), FakeLookup()
    setup = replace(_setup(runner, tmp_path), lookup=lookup if has_lookup else None)
    batch = asyncio.run(decide_and_review(pack, "pkt-1", setup))
    assert len(batch.approved) == 1
    decider_calls = [r for r in runner.requests if r.role == "decider"]
    assert (RESEARCH_PARAGRAPH in decider_calls[0].system_prompt) is has_lookup
    assert (RESEARCH_NUDGE in decider_calls[0].user_content) is has_lookup
    assert lookup.rounds == ([["Why down?"]] if has_lookup else [])
    if has_lookup:
        assert RESEARCH_PARAGRAPH not in decider_calls[-1].system_prompt
        assert RESEARCH_NUDGE not in decider_calls[-1].user_content
        assert "decide now, no more research" in decider_calls[-1].user_content
