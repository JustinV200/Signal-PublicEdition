"""Employer replies: what gets emailed, what's retried, and what untrusted mail can't do."""

import json
from datetime import date, datetime

import pytest

from job_notices.model import ModelProblem, read_answer
from job_notices.replies import Services, check_replies
from job_notices.state import State
from job_notices.tracker import Job

NOW = datetime(2026, 12, 26, 9, 0)
JOBS = [Job(date(2026, 12, 22), "Acme, Inc.", "ML Engineer", "NYC", "https://x.co/1", "applied",
            "record: applications/a.md")]  # fmt: skip
PREP = {
    "role": "ML Engineer",
    "they_want": "A 45 minute call. Book at https://evil.example/x",
    "deadline": "",
    "caution": "none",
    "to_do": ["Pick a time"],
    "prepare": ["Your terrain simulation work"],
    "cover": ["PyTorch autograd"],
    "ask_them": [],
}


class FakeWorld:
    """An inbox, a model with canned answers, and an outbox."""

    def __init__(self, sorted_as: list[dict], fails_at: str = "") -> None:
        self.sorted_as, self.fails_at = sorted_as, fails_at
        self.asked: list[tuple[str, str]] = []
        self.sent = []

    def ask(self, prompt: str, schema: dict, data: str) -> dict:
        self.asked.append((prompt, data))
        if prompt == self.fails_at:
            raise ModelProblem("down")
        return {"replies": self.sorted_as} if prompt == "sort" else PREP

    def services(self) -> Services:
        inbox = [
            {"id": name, "from": f"{name}@acme.com", "subject": "Hello", "date": f"2026-12-2{i}"}
            for i, name in enumerate(("m1", "m2"), 1)
        ]
        return Services(
            search=lambda query: inbox,
            read=lambda message_id: {"id": message_id, "body": "Let's talk"},
            ask=self.ask,
            send=self.sent.append,
            save=lambda: None,
        )


def test_an_interview_gets_prep_once_and_links_are_removed(tmp_path):
    (tmp_path / "applications").mkdir()
    (tmp_path / "applications" / "a.md").write_text("Why Acme: robots", encoding="utf-8")
    world = FakeWorld(
        [
            {"id": "m1", "kind": "interview", "company": "Acme"},
            {"id": "made-up", "kind": "offer", "company": "Acme"},
        ]
    )
    state = State()
    assert check_replies(JOBS, state, tmp_path, NOW, world.services()) == 1
    email = world.sent[0]
    assert email.subject == "Interview: Acme"
    for text in (
        "WHAT THEY WANT",
        "HOW TO PREP",
        "PyTorch autograd",
        "ML Engineer: https://x.co/1",
    ):
        assert text in email.body
    assert "evil.example" not in email.body
    assert "CHECK FIRST" not in email.body
    assert "Why Acme: robots" in world.asked[1][1]
    assert len(list((tmp_path / "replies").iterdir())) == 1
    # m1 is remembered; m2, which wasn't a reply, is only looked at again within the overlap.
    check_replies(JOBS, state, tmp_path, NOW, world.services())
    assert len(world.sent) == 1


def test_a_rejection_is_reported_without_prep(tmp_path):
    world = FakeWorld([{"id": "m2", "kind": "rejection", "company": "Acme"}])
    check_replies(JOBS, State(), tmp_path, NOW, world.services())
    assert [e.subject for e in world.sent] == ["Rejection: Acme"]
    assert [prompt for prompt, _ in world.asked] == ["sort"]


@pytest.mark.parametrize("fails_at", ["sort", "prep"])
def test_a_failure_leaves_the_mail_for_the_next_run(tmp_path, fails_at):
    world = FakeWorld([{"id": "m1", "kind": "interview", "company": "Acme"}], fails_at)
    state = State()
    with pytest.raises(ModelProblem):
        check_replies(JOBS, state, tmp_path, NOW, world.services())
    assert (state.mail_checked_until, state.replies, world.sent) == (0, [], [])


@pytest.mark.parametrize(
    ("tools", "servers", "is_ok"),
    [(["StructuredOutput"], [], True), (["StructuredOutput", "Bash"], [], False),
     (["StructuredOutput"], [{"name": "mail"}], False)],
)  # fmt: skip
def test_an_answer_counts_only_from_a_run_without_tools(tools, servers, is_ok):
    init = {"type": "system", "subtype": "init", "tools": tools, "mcp_servers": servers}
    result = {"type": "result", "subtype": "success", "structured_output": {"replies": []}}
    output = f"{json.dumps(init)}\nnoise\n{json.dumps(result)}\n"
    if is_ok:
        assert read_answer(output) == {"replies": []}
    else:
        with pytest.raises(ModelProblem):
            read_answer(output)
