"""The page's reads: history and preview reach the CLI with checked input and no token."""

import json

import pytest

from signal_console.server.tool_pages.comms._shared.mail_accounts import MAIL_UNREADABLE

TRIGGER = {"kind": "time", "schedule": "daily", "time": "08:00"}
TEST_ID = "test:r-0123456789ab"


@pytest.mark.parametrize(
    ("query", "status", "argv"),
    [
        ("item=s-1a2b3c4d&limit=40", 200, ["history", "--item", "s-1a2b3c4d", "--limit", "40"]),
        (f"item={TEST_ID}", 200, ["history", "--item", TEST_ID, "--limit", "20"]),
        ("item=-x", 400, None),
        ("item=s-1a2b3c4d&limit=501", 400, None),
    ],
)
async def test_history_reaches_the_cli_with_a_checked_item(sched, query, status, argv):
    sched.cli.canned("history", {"ok": True, "runs": []})

    response = await sched.get(f"/api/scheduler/history?{query}")

    assert response.status == status
    calls = sched.cli.calls("history")
    if argv is None:
        assert not calls
    else:
        assert calls[0]["argv"] == [*argv, "--json"] and calls[0]["token"] is None


@pytest.mark.parametrize(("trigger", "status"), [(TRIGGER, 200), ("x", 400)])
async def test_preview_sends_the_trigger_on_stdin(sched, trigger, status):
    sched.cli.canned("preview", {"ok": True, "describe": "Every day"})

    response = await sched.post("/api/scheduler/preview", {"trigger": trigger})

    assert response.status == status
    if status == 200:
        call = sched.cli.calls("preview")[0]
        assert json.loads(call["stdin"]) == TRIGGER
        assert call["argv"] == ["preview", "--count", "3", "--json"] and call["token"] is None
    else:
        assert not sched.cli.calls("preview")


@pytest.mark.parametrize(
    ("canned", "status", "body"),
    [
        (
            {
                "answer": [
                    {"alias": "personal", "email": "a@x", "status": "ok"},
                    {"email": "no-alias"},
                    {"alias": "school", "email": None, "status": "offline", "detail": "x"},
                ]
            },
            200,
            {"accounts": [{"alias": "personal", "email": "a@x"}, {"alias": "school", "email": ""}]},
        ),
        ({"exit_code": 1, "stderr": "mail: error: not signed in"}, 502, {"error": "not signed in"}),
        ({"answer": "nope"}, 502, {"error": MAIL_UNREADABLE}),
    ],
)
async def test_mail_accounts_reach_the_cli_and_keep_only_alias_and_email(
    sched, canned, status, body
):
    sched.cli.canned("mail-accounts", **canned)

    response = await sched.get("/api/scheduler/mail-accounts")

    assert response.status == status and await response.json() == body
    call = sched.cli.calls("mail-accounts")[0]
    assert call["argv"] == ["mail", "accounts", "--json"] and call["token"] is None


@pytest.mark.parametrize(
    ("canned", "status", "body"),
    [
        (
            {"answer": [{"name": "Signal", "path": "C:/r/Signal"}, {"path": "no-name"}]},
            200,
            {"repos": [{"name": "Signal", "path": "C:/r/Signal"}]},
        ),
        (
            {"exit_code": 1, "stderr": "sessions: error: no repo roots"},
            502,
            {"error": "no repo roots"},
        ),
    ],
)
async def test_repos_reach_the_cli_and_keep_only_name_and_path(sched, canned, status, body):
    sched.cli.canned("sessions-repos", **canned)

    response = await sched.get("/api/scheduler/repos")

    assert response.status == status and await response.json() == body
    assert sched.cli.calls("sessions-repos")[0]["argv"] == ["sessions", "repos", "--json"]
