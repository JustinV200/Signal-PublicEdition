"""POST /api/question/answer: a checked body becomes one answer_question op; a bad one none."""

import pytest

from signal_console.agents import DaemonError, DaemonRefused
from signal_console.agents.client import DaemonNotRunning

QUESTION = "q-0123abcd"
URL = "/api/question/answer"
ANSWERS = {"1": "Yes", "Which colour?": "Blue"}


@pytest.mark.parametrize(
    ("body", "status", "expected"),
    [
        (
            {"id": QUESTION, "answers": ANSWERS},
            200,
            [("answer_question", {"id": QUESTION, "answers": ANSWERS})],
        ),
        (
            {"id": QUESTION, "skipped": True},
            200,
            [("answer_question", {"id": QUESTION, "skipped": True})],
        ),
        ({"id": "anything", "skipped": True}, 400, []),
        ({"id": QUESTION}, 400, []),  # neither answers nor skipped
        ({"id": QUESTION, "answers": {"1": "Yes"}, "skipped": True}, 400, []),  # both
        ({"id": QUESTION, "answers": {}}, 400, []),
        ({"id": QUESTION, "answers": {"1": "  "}}, 400, []),
        ({"id": QUESTION, "answers": {"1": 5}}, 400, []),
        ({"id": QUESTION, "skipped": "yes"}, 400, []),
    ],
)
async def test_answer_route_forwards_answers_and_skips(console, body, status, expected):
    response = await console.client.post(URL, json=body, headers=console.page_headers())
    assert response.status == status
    assert console.daemon.requests == expected
    if status == 200:
        assert await response.json() == {"answered": True}


@pytest.mark.parametrize(
    ("error", "status"),
    [
        (DaemonRefused("9 is not a question number"), 400),
        (DaemonNotRunning("down"), 502),
        # An internal error never shows its text (it can name local paths).
        (DaemonError("internal error: KeyError at C:/x"), 502),
    ],
)
async def test_refused_answer_is_a_400_and_an_unreachable_daemon_a_502(
    console, monkeypatch, error, status
):
    async def fail(*args, **kwargs):
        raise error

    monkeypatch.setattr(console.services.daemon, "answer_question", fail)
    body = {"id": QUESTION, "answers": {"9": "Yes"}}
    response = await console.client.post(URL, json=body, headers=console.page_headers())
    assert response.status == status
    assert (await response.json())["error"] == error.public_text()
