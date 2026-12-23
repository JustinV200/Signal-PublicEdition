"""Tests for the engine: hash refusal, forced read-only, fixed error messages, record parsing."""

import json

import pytest
from support.fakes import FIXTURES, FakeGmcli, fake_config, fixture, make_paths

from rcs_tool.engine import (
    MESSAGES,
    READ_ONLY_FLAG,
    Engine,
    EngineError,
    EngineErrorKind,
    parse_conversations,
    parse_doctor,
    parse_messages,
)
from rcs_tool.service import ReadService

STDERR_SECRET = "C:\\Users\\someone\\gmcli\\session.json"


def test_hash_mismatch_refuses_to_run(monkeypatch, tmp_path) -> None:
    gmcli = FakeGmcli(monkeypatch, tmp_path, {"chats list": fixture("chats_list.json")})
    engine = Engine(fake_config(sha256="0" * 64).engine, make_paths(tmp_path))

    with pytest.raises(EngineError) as raised:
        engine.run_json(["chats", "list"])

    assert raised.value.kind is EngineErrorKind.HASH_MISMATCH
    assert gmcli.calls() == []


# Security table: user text reaches gmcli only after "--" or not at all, and the
# forced read-only flag always comes before the subcommand.
@pytest.mark.parametrize(
    ("operation", "user_text"),
    [
        ("read", "--read-only=false"),
        ("read", "-h"),
        ("read", ""),
        ("read", "17 --read-only=false"),
        ("read", "17\n--json"),
        ("search", "--read-only=false"),
        ("search", "-- --read-only=false"),
    ],
)
def test_user_text_can_never_turn_off_read_only(monkeypatch, tmp_path, operation, user_text):
    responses = {
        "chats show": fixture("chats_show.json"),
        "chats list": fixture("chats_list.json"),
        "messages list": fixture("messages_list.json"),
        "messages search": fixture("messages_search.json"),
    }
    gmcli = FakeGmcli(monkeypatch, tmp_path, responses)
    paths = make_paths(tmp_path)
    reads = ReadService(Engine(fake_config().engine, paths), paths)

    if operation == "read":
        with pytest.raises(ValueError):
            reads.read(user_text)
        assert gmcli.calls() == []
        return
    reads.search(user_text)
    for argv in gmcli.calls():
        options = argv[: argv.index("--")] if "--" in argv else argv
        assert READ_ONLY_FLAG in options[: options.index("--json") + 1]
        assert not any(arg.startswith("--read-only") and arg != READ_ONLY_FLAG for arg in options)
    search_argv = gmcli.calls()[0]
    assert search_argv[search_argv.index("--") + 1 :] == [user_text]


@pytest.mark.parametrize(
    ("response", "kind"),
    [
        ({"sleep": 5, "stdout": "[]"}, EngineErrorKind.TIMEOUT),
        ({"stdout": "not json at all"}, EngineErrorKind.BAD_OUTPUT),
        ({"stdout": [{"conversation_id": 17}]}, EngineErrorKind.BAD_OUTPUT),
        (
            {
                "exit": 1,
                "stderr": f"gmcli: session {STDERR_SECRET} has no paired device; "
                "run `gmcli auth` first",
            },
            EngineErrorKind.NOT_PAIRED,
        ),
        (
            {"exit": 1, "stderr": "gmcli: phone reports logged-out state; re-run `gmcli auth`"},
            EngineErrorKind.NEEDS_REPAIR,
        ),
        (
            {"exit": 1, "stderr": "gmcli: paired phone is not responding"},
            EngineErrorKind.PHONE_OFFLINE,
        ),
        ({"exit": 1, "stderr": "gmcli: no conversation with id 99"}, EngineErrorKind.NOT_FOUND),
        ({"exit": 2, "stderr": "gmcli: --order must be asc or desc"}, EngineErrorKind.BAD_REQUEST),
        (
            {"exit": 1, "stderr": f"gmcli: open store {STDERR_SECRET}: locked"},
            EngineErrorKind.FAILED,
        ),
    ],
)
def test_failures_become_fixed_messages(monkeypatch, tmp_path, response, kind) -> None:
    FakeGmcli(monkeypatch, tmp_path, {"chats list": response})
    engine = Engine(fake_config(timeout_s=1).engine, make_paths(tmp_path))

    with pytest.raises(EngineError) as raised:
        parse_conversations(engine.run_json(["chats", "list"]))

    assert raised.value.kind is kind
    assert str(raised.value) == MESSAGES[kind]
    assert STDERR_SECRET not in str(raised.value)


def test_json_parses_into_records(monkeypatch, tmp_path) -> None:
    responses = {
        "chats list": fixture("chats_list.json"),
        "messages list": fixture("messages_list.json"),
    }
    FakeGmcli(monkeypatch, tmp_path, responses)
    engine = Engine(fake_config().engine, make_paths(tmp_path))

    conversations = parse_conversations(engine.run_json(["chats", "list"]))
    messages = parse_messages(engine.run_json(["messages", "list"]))

    group = conversations[1]
    assert (group.id, group.is_group, len(group.participants)) == ("23", True, 3)
    assert [p.name for p in conversations[0].participants if not p.is_me] == ["Sam Rivera"]
    assert conversations[0].participants[1].is_me
    media, coded = messages[1], messages[2]
    assert (media.body, media.mime_type) == ("", "image/jpeg")
    assert coded.body.startswith("Your code is 482913")
    assert [(r.emoji, r.count) for r in coded.reactions] == [("\U0001f44d", 1)]
    doctor = json.loads((FIXTURES / "doctor_paired.json").read_text(encoding="utf-8"))
    assert parse_doctor(doctor).last_sync_ms == doctor["health"]["data_evidence_ms"]
    never = doctor | {"health": doctor["health"] | {"data_evidence_ms": 0}}
    assert parse_doctor(never).last_sync_ms is None
