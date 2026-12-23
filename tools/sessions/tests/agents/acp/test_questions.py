"""AcpSession's questions: own answers, and a question nobody answered."""

from pathlib import Path

import pytest
from support.acp_harness import Run, only_new_processes

from claude_sessions.agents.acp.questions import answered, parse_questions
from claude_sessions.agents.acp.turn import INTERRUPTED, KEPT_ASKING, SKIPPED_PROMPT
from claude_sessions.daemon.questions.pending import PendingQuestions, QuestionRequest

pytestmark = pytest.mark.asyncio


@pytest.fixture(autouse=True)
def _own_processes(monkeypatch):
    only_new_processes(monkeypatch)


async def _skip(questions):
    return None


async def _time_out(questions):
    pending = PendingQuestions(lambda *_: None, timeout_s=0.05)
    request = QuestionRequest("a", "a", "Demo", questions)
    return await pending.wait(pending.open(request, "console"))


def _declines(run: Run) -> int:
    return sum((m.get("result") or {}).get("action") == "decline" for m in run.received())


@pytest.mark.parametrize("unanswered", [_skip, _time_out])
async def test_an_unanswered_question_gets_one_follow_up(tmp_path: Path, unanswered):
    async with Run(tmp_path) as run:
        run.session._chat._ask = unanswered
        end = await run.turn([{"question": True}, {"say": "never"}], [{"say": "went on"}])
        assert (end.is_error, end.final_text) == (False, "went on")
        assert (run.prompts()[1:], _declines(run)) == ([SKIPPED_PROMPT], 1)


async def test_questions_skipped_over_and_over_fail_the_turn(tmp_path: Path):
    async with Run(tmp_path) as run:
        run.session._chat._ask = _skip
        end = await run.turn(*[[{"question": True}]] * 5)
        assert (end.error_detail, len(run.prompts())) == (KEPT_ASKING, 4)


async def test_an_interrupt_beats_the_follow_up_to_a_skip(tmp_path: Path, monkeypatch):
    async with Run(tmp_path) as run:
        run.session._chat._ask = _skip
        monkeypatch.setattr(run.session._chat.watch, "settle", run.session.interrupt)
        end = await run.turn([{"question": True}], [{"say": "more work"}])
        assert (end.error_detail, len(run.prompts())) == (INTERRUPTED, 1)


@pytest.mark.parametrize(
    ("answers", "content"),
    [
        (("Blue", "Mon, Tue"), {"q0": "Blue", "q1": ["Mon", "Tue"]}),
        (("Green", "Fri"), {"q0_custom": "Green", "q1_custom": "Fri"}),
        (("Red", "Tue, Fri, late"), {"q0": "Red", "q1": ["Tue"], "q1_custom": "Fri, late"}),
    ],
)
async def test_own_answers_go_in_the_hidden_custom_property(
    tmp_path: Path, answers: tuple[str, str], content: dict
):
    shown = []

    async def ask(questions):
        shown.extend(questions)
        return {q.text: answer for q, answer in zip(questions, answers, strict=True)}

    async with Run(tmp_path) as run:
        run.session._chat._ask = ask
        await run.turn([{"question": True}])
        assert [q.text for q in shown] == ["Which colour?", "Which days?"]
        assert shown[0].options[0].description == "about Red"
        sent = [m["result"] for m in run.received() if "action" in (m.get("result") or {})]
        assert sent == [{"action": "accept", "content": content}]


async def test_a_label_holding_the_separator_is_picked_whole():
    labels = [{"const": "Yes, now"}, {"const": "Yes"}, {"const": "No"}]
    entry = {"type": "array", "title": "When?", "items": {"anyOf": labels}}
    properties = {"q0": entry, "q0_custom": {"type": "string", "title": "Other"}}
    form = parse_questions({"mode": "form", "requestedSchema": {"properties": properties}})
    reply = answered(form, {"When?": "No, Yes, now, Yes, later"})
    assert reply["content"] == {"q0": ["No", "Yes, now", "Yes"], "q0_custom": "later"}
