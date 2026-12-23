"""Question routing (m2-d02, plan D8) through the real adapter, gate, router and IPC ops.

A session asks s01's recorded AskUserQuestion. The routing table covers
viewer presence x full auto: each row ends as a console answer or the desktop
dialog's pick, and full auto never answers. A skip, a closed dialog and the
timeout all reach the agent as an empty answers map ("skipped").
"""

import pytest
from support.approval_daemon import ApprovalDaemon
from support.ask_recordings import recorded_ask

from claude_sessions.ipc import DaemonRequestError

pytestmark = pytest.mark.asyncio

SHORT_TIMEOUT_S = 0.3
ASK_INPUT, RECORDED = recorded_ask("ask_answered")
COLOURS, SHAPE = (question["question"] for question in ASK_INPUT["questions"])


async def _ask(daemon: ApprovalDaemon) -> dict:
    """Start a session that asks the recorded question; return its question event."""
    daemon.question_input = ASK_INPUT
    await daemon.call("start", repo=str(daemon.repo), prompt="go")
    return await daemon.next_question()


@pytest.mark.parametrize("is_full_auto", [False, True])
@pytest.mark.parametrize(
    ("presence", "route"), [("fresh", "console"), ("lapsed", "dialog"), ("none", "dialog")]
)
async def test_routing_table(make_daemon, is_full_auto: bool, presence: str, route: str) -> None:
    daemon = await make_daemon()
    await daemon.call("set_full_auto", on=is_full_auto)
    await daemon.set_presence(presence)
    daemon.choose_answer = "Circle"

    question = await _ask(daemon)
    if route == "console":
        answers = RECORDED["answers"]
        assert (await daemon.call("answer_question", id=question["id"], answers=answers))[
            "answered"
        ]
    decision = await daemon.next_decision()

    assert (question["route"], [q["question"] for q in question["questions"]]) == (
        route,
        [COLOURS, SHAPE],
    )
    expected = RECORDED["answers"] if route == "console" else {COLOURS: "Circle", SHAPE: "Circle"}
    assert decision.updated_input == {**ASK_INPUT, "answers": expected}
    assert bool(daemon.choose_titles) is (route == "dialog")
    # Full auto answered nothing and logged nothing; exactly one question was raised.
    assert daemon.brief_argvs == [] and daemon.questions.empty()
    assert (await daemon.resolved_questions.get())["outcome"] == "answered"


@pytest.mark.parametrize(
    ("presence", "how", "outcome"),
    [
        ("fresh", "skip", "skipped"),
        ("none", "dialog closed", "skipped"),
        ("fresh", "timeout", "timed_out"),
    ],
)
async def test_a_skip_and_the_timeout_tell_the_agent_skipped(
    make_daemon, presence: str, how: str, outcome: str
) -> None:
    daemon = await make_daemon(SHORT_TIMEOUT_S if how == "timeout" else 5.0)
    await daemon.set_presence(presence)

    question = await _ask(daemon)
    if how == "skip":
        await daemon.call("answer_question", id=question["id"], skipped=True)

    assert (await daemon.next_decision()).updated_input["answers"] == {}
    assert (await daemon.resolved_questions.get())["outcome"] == outcome


@pytest.mark.parametrize(
    "args",
    [
        {"answers": {"Which planet?": "Mars"}},  # not one of the question's texts
        {"answers": {"3": "Mars"}},  # no third question
        {"answers": {"1": "Red", COLOURS: "Blue"}},  # one question answered twice
        {"answers": {COLOURS: "  "}},  # a blank answer
        {"answers": {}},  # nothing answered
        {"answers": {COLOURS: "Red"}, "skipped": True},  # both
        {},  # neither
    ],
    ids=[
        "unknown-question",
        "number-out-of-range",
        "answered-twice",
        "blank-answer",
        "empty",
        "both",
        "neither",
    ],
)
async def test_answers_that_dont_fit_are_refused_and_the_question_still_waits(
    make_daemon, args: dict
) -> None:
    daemon = await make_daemon()
    await daemon.set_presence("fresh")
    question = await _ask(daemon)

    with pytest.raises(DaemonRequestError):
        await daemon.call("answer_question", id=question["id"], **args)
    # It still waits, and a fitting answer goes through.
    reply = await daemon.call("answer_question", id=question["id"], answers={SHAPE: "Square"})

    assert reply["answered"]
    assert (await daemon.next_decision()).updated_input["answers"] == {SHAPE: "Square"}
    # Once it has ended, a late answer changes nothing.
    late = await daemon.call("answer_question", id=question["id"], skipped=True)
    assert late == {"id": question["id"], "answered": False}
