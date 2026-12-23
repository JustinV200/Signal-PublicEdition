"""The page's item writes: token and creator, owner forced by the server, checked ids."""

import json

import pytest

ITEM = {
    "name": "Brief",
    "owner": "main",
    "trigger": {"kind": "time", "schedule": "daily", "time": "08:00"},
    "action": {"kind": "prompt_main", "prompt": "brief me"},
    "conditions": None,
    "limits": {},
}
SAVED = {"ok": True, "item": {"id": "s-1a2b3c4d", "name": "Brief"}}
QUEUED = {"ok": True, "request": "r-0123456789ab"}
ID = "s-1a2b3c4d"
# (id, path, body, canned key, canned reply, argv before the flags, activity (kind, text))
WRITES = [
    (
        "save-add",
        "save",
        {"item": ITEM, "summary": "Every day at 8"},
        "add",
        SAVED,
        ["add"],
        ("saved", "Brief: Every day at 8"),
    ),
    (
        "save-edit",
        "save",
        {"id": ID, "item": ITEM},
        "edit",
        SAVED,
        ["edit", ID],
        ("saved", "Brief: saved from this page"),
    ),
    (
        "save-add-unnamed",
        "save",
        {"item": ITEM, "summary": "Every day at 8"},
        "add",
        {"ok": True, "item": {"id": ID, "name": ""}},
        ["add"],
        ("saved", "Every day at 8"),
    ),
    ("pause", "pause", {"id": ID}, "pause", SAVED, ["pause", ID], ("paused", "Brief")),
    ("resume", "resume", {"id": ID}, "resume", SAVED, ["resume", ID], ("resumed", "Brief")),
    ("delete", "delete", {"id": ID}, "delete", SAVED, ["delete", ID], ("deleted", "Brief")),
    (
        "pause-unnamed",
        "pause",
        {"id": ID, "label": "Every day at 08:00"},
        "pause",
        {"ok": True, "item": {"id": ID, "name": ""}},
        ["pause", ID],
        ("paused", "Every day at 08:00"),
    ),
    (
        "delete-unnamed-no-label",
        "delete",
        {"id": ID},
        "delete",
        {"ok": True, "item": {"id": ID, "name": ""}},
        ["delete", ID],
        ("deleted", "a schedule with no name"),
    ),
    (
        "run",
        "run",
        {"id": ID, "label": "Brief"},
        "run",
        QUEUED,
        ["run", ID],
        ("run now", "Brief queued"),
    ),
    (
        "test-run",
        "test-run",
        {"item": ITEM},
        "run",
        QUEUED,
        ["run", "--item-json", "-"],
        ("test run", "queued; the daemon runs it through its guards"),
    ),
]


@pytest.mark.parametrize(
    ("path", "body", "key", "reply", "argv", "row"),
    [w[1:] for w in WRITES],
    ids=[w[0] for w in WRITES],
)
async def test_writes_carry_the_token_and_creator_page(sched, path, body, key, reply, argv, row):
    sched.cli.canned(key, reply)

    response = await sched.post(f"/api/scheduler/{path}", body)

    text = await response.text()
    call = sched.cli.calls(key)[0]
    assert response.status == 200 and json.loads(text) == reply and "tok-123" not in text
    assert call["argv"] == [*argv, "--json", "--creator", "page"] and call["token"] == "tok-123"
    assert (sched.activity()[0]["kind"], sched.activity()[0]["text"]) == row
    if "item" in body:
        sent = json.loads(call["stdin"])
        is_edit = argv[0] == "edit"
        assert ("owner" not in sent) if is_edit else sent["owner"] == "owner"
        assert ("conditions" in sent) == is_edit  # edit keeps a null: it removes the field


async def test_save_passes_the_field_errors_through(sched):
    errors = {"ok": False, "errors": {"trigger.cron": "That is not a cron time."}}
    sched.cli.canned("add", errors, exit_code=1)

    response = await sched.post("/api/scheduler/save", {"item": ITEM})

    assert response.status == 200 and await response.json() == errors
    assert not sched.activity()


@pytest.mark.parametrize(
    ("path", "body"),
    [
        ("pause", {"id": "../x"}),
        ("pause", {"id": "--json"}),
        ("delete", {"id": "s-ZZZZZZZZ"}),
        ("run", {"id": 5}),
        ("pause", {"id": ID, "label": 5}),
        ("save", {}),
        ("save", {"item": [1]}),
        ("save", {"item": {"x": "y" * 33_000}}),
        ("save", {"id": "-x", "item": ITEM}),
        ("test-run", {"item": "text"}),
    ],
)
async def test_writes_refuse_bad_ids_and_bodies(sched, path, body):
    response = await sched.post(f"/api/scheduler/{path}", body)

    assert response.status == 400
    assert sched.cli.was_never_run()


async def test_a_write_with_no_token_file_lets_the_cli_refuse(sched):
    (sched.cli.folder / "token").unlink()
    refusal = {"ok": False, "error": "Refused: the scheduler daemon has not started yet."}
    sched.cli.canned("pause", refusal, exit_code=1)

    response = await sched.post("/api/scheduler/pause", {"id": ID})

    assert response.status == 200 and await response.json() == refusal
    assert sched.cli.calls("pause")[0]["token"] is None
