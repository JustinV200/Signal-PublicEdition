import pytest

from claude_sessions.agents.codex.words import WRITES_OUTSIDE
from claude_sessions.approvals import describe_tool_call

pytestmark = pytest.mark.asyncio

ACCEPT, DECLINE = {"decision": "accept"}, {"decision": "decline"}


def _update(path: str, move: str | None = None) -> dict:
    return {"path": path, "kind": {"type": "update", "move_path": move}, "diff": ""}


async def test_every_command_card_says_it_may_write_outside(codex):
    long_reason = "Because\n/bin/true " + "x" * 400
    await codex.turn({"command": {"reason": long_reason}}, {"command": {}})
    assert codex.replies() == [ACCEPT, ACCEPT]
    for call in codex.calls:
        assert call.tool_name == "Bash"
        card = describe_tool_call(call.tool_name, call.tool_input, call.title)
        headline, command = card.split("\n", 1)
        assert headline.endswith(WRITES_OUTSIDE)  # Never cut off by a long reason.
        assert command == "/bin/bash -lc 'ls'"


async def test_a_refused_command_does_not_run_and_the_turn_goes_on(codex):
    codex.verdict = False
    ended = await codex.turn({"command": {}}, {"say": "carried on"})
    assert codex.replies() == [DECLINE] and codex.ran() == []
    assert (ended.is_error, ended.final_text) == (False, "carried on")


async def test_file_change_uses_item_paths_and_moves(codex):
    changes = [_update("a.py", "../moved.py"), _update("/etc/hosts")]
    await codex.turn({"patch": {"changes": changes}})
    (call,) = codex.calls
    assert call.tool_name == "Edit"
    listed = call.tool_input["file_path"].split(", ")
    assert sorted(listed) == ["../moved.py", "/etc/hosts", "a.py"]
    assert listed[-1] == "a.py"  # What leaves the folder comes first.
    assert call.title == "Change 3 files"


async def test_file_change_without_item_declined(codex):
    await codex.turn(
        {"patch": {"item": False}},
        {"patch": {"changes": []}},
        {"patch": {"grantRoot": "/"}},
    )
    assert codex.replies() == [DECLINE] * 3 and not codex.calls and not codex.ran()


async def test_elicitation_without_mark_declined(codex):
    await codex.turn({"mcp": {"mark": False}}, {"mcp": {"server": "planted"}}, {"mcp": {}})
    assert [r["action"] for r in codex.replies()] == ["decline", "decline", "accept"]
    assert all("_meta" not in r for r in codex.replies())
    assert codex.ran() == ["mcp__sessions__list_tree"]


async def test_other_turn_or_thread_declined(codex):
    await codex.turn({"say": "first"})
    await codex.turn(
        {"command": {"turnId": "old"}},
        {"command": {"threadId": "other"}},
        {"mcp": {"turnId": "old"}},
        {"patch": {"turnId": None}},
    )
    assert not codex.calls and not codex.ran()
    assert codex.replies() == [DECLINE, DECLINE, {"action": "decline"}, DECLINE]


async def test_write_stdin_and_retry_declined(codex):
    await codex.turn(
        {"command": {"kind": "writeStdin"}},
        {"command": {"approvalId": "sub-1"}},
        {"command": {"cwd": "/"}},
        {"command": {"command": None}},
        {"command": {"additionalPermissions": {"fileSystem": {}}}},
        {"command": {"itemId": "exec-1"}},
        {"command": {"itemId": "exec-1", "reason": "retry without sandbox?"}},
    )
    assert codex.replies() == [DECLINE] * 5 + [ACCEPT, DECLINE]
    assert len(codex.calls) == 1


async def test_a_repeated_request_id_is_declined(codex):
    await codex.turn({"command": {"__id__": 7}}, {"command": {"__id__": 7}})
    assert codex.replies() == [ACCEPT, DECLINE]


async def test_unknown_request_refused(codex):
    await codex.turn(
        {"ask": {"method": "item/tool/call"}},
        {"ask": {"method": "account/chatgptAuthTokens/refresh"}},
        {"ask": {"method": "item/permissions/requestApproval"}},
    )
    unknown, refresh, permissions = codex.replies()
    assert unknown["code"] == refresh["code"] == -32601
    assert permissions == {"permissions": {}}
    assert not codex.calls


async def test_a_gate_that_raises_declines(codex):
    async def broken(call):
        raise RuntimeError("no")

    codex.session._chat.requests.gate.decide = broken
    ended = await codex.turn({"command": {}})
    assert codex.replies() == [DECLINE] and not ended.is_error


async def test_roles_own_tools_run_without_a_card(make_codex):
    main = make_codex(
        spec={"role": "main"},
        servers={name: {"command": "uv", "args": []} for name in ("sessions", "scheduler", "mail")},
    )
    await main.start()
    await main.turn(
        {"mcp": {"tool": "create_manager"}},  # Auto-approved for main.
        {"mcp": {"tool": "answer_approval"}},  # An ask rule beats every allow rule.
        {"mcp": {"server": "scheduler", "tool": "schedule_delete"}},  # The same.
        {"mcp": {"server": "mail", "tool": "mail_send_draft"}},  # Not main's at all.
        {"command": {}},  # Main runs no commands.
    )
    assert [c.tool_name for c in main.calls] == [
        "mcp__sessions__answer_approval",
        "mcp__scheduler__schedule_delete",
    ]
    assert main.ran() == [
        "mcp__sessions__create_manager",
        "mcp__sessions__answer_approval",
        "mcp__scheduler__schedule_delete",
    ]
    rules = main.received("thread/start")[0]["config"]["permissions.signal.filesystem"]
    assert rules[":project_roots"]["."] == "read"


async def test_a_manager_is_asked_for_all_but_its_card_free_tools(codex):
    await codex.turn({"mcp": {"tool": "report_progress"}}, {"mcp": {"tool": "create_manager"}})
    assert [c.tool_name for c in codex.calls] == ["mcp__sessions__create_manager"]
