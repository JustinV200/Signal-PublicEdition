"""Turn, on every order of up to four events."""

from itertools import product

from claude_sessions.agents.acp.turn import (
    INTERRUPTED,
    MAX_EXTRA_PROMPTS,
    OVERRUN_PROMPT,
    REFUSED_PROMPT,
    SKIPPED_PROMPT,
    Turn,
)
from claude_sessions.agents.jsonrpc import PeerClosed

REPLIES = {
    "end": {"stopReason": "end_turn"},
    "cancelled": {"stopReason": "cancelled"},
    "tokens": {"stopReason": "max_tokens"},
    "junk": {},
    "error": {"error": {"message": "boom"}},
    "closed": PeerClosed("gone"),
}
EVENTS = ("refusal", "skip", "overrun", "interrupt", *REPLIES)


def test_every_order_of_up_to_four_events():
    for length in range(1, 5):
        for order in product(EVENTS, repeat=length):
            _check(order)


def _check(order: tuple[str, ...]) -> None:
    turn, extra = Turn("s"), 0
    refused = skipped = overran = False
    for event in order:
        if event == "refusal":
            turn.note_refusal()
            refused = True
        elif event == "skip":
            turn.note_skip()
            skipped = True
        elif event == "overrun":
            turn.note_overrun()
            overran = True
        elif event == "interrupt":
            turn.is_interrupted = True
        else:
            step = turn.on_reply(REPLIES[event])
            assert (step.prompt is None) != (step.ended is None), order
            if step.ended is not None:
                unanswered = (refused or skipped) and event == "cancelled"
                _check_end(order, event, turn, step.ended, unanswered, overran)
                return
            assert not turn.is_interrupted and event not in ("error", "closed"), order
            is_refused = refused and event == "cancelled"
            is_skipped = skipped and event == "cancelled"
            expected = OVERRUN_PROMPT if overran else None
            expected = SKIPPED_PROMPT if is_skipped else expected
            expected = REFUSED_PROMPT if is_refused else expected
            assert step.prompt == expected, order
            extra += 1
            assert extra <= MAX_EXTRA_PROMPTS, order
            refused = skipped = overran = False


def _check_end(order, event, turn, ended, unanswered, overran) -> None:
    assert ended.is_error == (ended.error_detail is not None), order
    assert ended.session_id == "s", order
    if event == "closed":
        assert ended.error_detail == "gone", order
    elif event == "error":
        assert ended.error_detail == "boom", order
    elif turn.is_interrupted:
        assert ended.error_detail == INTERRUPTED, order
    else:
        # A refusal is never called an interrupt, and only a clean end_turn succeeds.
        assert ended.error_detail != INTERRUPTED and not unanswered and not overran, order
        assert ended.is_error == (event != "end"), order


def test_fourth_follow_up_is_refused_and_the_last_text_is_kept():
    turn = Turn("s")
    for _ in range(MAX_EXTRA_PROMPTS):
        turn.note_overrun()
        assert turn.on_reply(REPLIES["end"]).prompt == OVERRUN_PROMPT
    turn.note_overrun()
    assert "time limit" in turn.on_reply(REPLIES["end"]).ended.error_detail
    spoke = Turn("s")
    spoke.note_text("first")
    spoke.note_refusal()
    spoke.on_reply(REPLIES["cancelled"])
    assert spoke.on_reply(REPLIES["end"]).ended.final_text == "first"


def test_the_reason_for_a_refusal_reaches_the_next_prompt() -> None:
    turn = Turn("s")
    turn.note_refusal("Why.")
    turn.note_refusal()
    assert turn.on_reply({"stopReason": "cancelled"}).prompt == f"Why. {REFUSED_PROMPT}"
    turn.note_refusal()
    assert turn.on_reply({"stopReason": "cancelled"}).prompt == REFUSED_PROMPT
