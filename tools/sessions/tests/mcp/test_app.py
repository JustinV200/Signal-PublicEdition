"""Tests for the sessions MCP server through an in-process mcp.Client, with a fake daemon."""

import json
from pathlib import Path
from typing import Any

import pytest
from mcp import Client

from claude_sessions.config import Settings
from claude_sessions.ipc import DaemonRequestError
from claude_sessions.mcp import SERVER_NAME, build_server

pytestmark = pytest.mark.asyncio

EXPECTED_TOOLS = (
    "list_repos",
    "list_sessions",
    "start_session",
    "send_to_session",
    "session_status",
    "resume_session",
    "stop_session",
    "list_managed_sessions",
    "list_tree",
    "create_manager",
    "message_agent",
    "stop_and_send",
    "compact_agent",
    "clear_agent",
    "remove_manager",
    "list_live_sessions",
    "adopt_session",
    "answer_approval",
    "answer_question",
    "report_progress",
    "wait_for",
    "cancel_wait",
)
# Main's relays of the owner's answers: the same guards, one row set for both (plan D8).
OWNER_ANSWER_CALLS = [
    ("answer_approval", {"approval_id": "a-0123abcd", "allow": True}),
    ("answer_question", {"question_id": "q-0123abcd", "answers": {"Which?": "Red"}}),
    ("answer_question", {"question_id": "q-0123abcd", "skipped": True}),
]


class FakeDaemon:
    """Records (op, args) and returns `reply`, or raises `error`."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.reply: Any = {"id": "s-1", "state": "working"}
        self.error: Exception | None = None

    async def __call__(self, op: str, args: dict[str, Any]) -> Any:
        self.calls.append((op, args))
        if self.error is not None:
            raise self.error
        return self.reply


@pytest.fixture
def fake_daemon() -> FakeDaemon:
    return FakeDaemon()


@pytest.fixture
def server(tmp_path: Path, fake_daemon: FakeDaemon, monkeypatch: pytest.MonkeyPatch):
    # Keep repo discovery away from the real ~/.claude/projects.
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "no-claude"))
    (tmp_path / "Projects" / "KeyForge" / ".git").mkdir(parents=True)
    settings = Settings(repo_roots=(tmp_path,), max_depth=3)
    return build_server(settings, fake_daemon)


def _text(result) -> str:
    return "".join(block.text for block in result.content)


async def test_lists_every_tool_and_points_live_sessions_at_send_message(server) -> None:
    async with Client(server) as client:
        assert client.server_info.name == SERVER_NAME == "sessions"
        tools = {tool.name: tool for tool in (await client.list_tools()).tools}

    assert tuple(tools) == EXPECTED_TOOLS
    for name in ("start_session", "send_to_session", "resume_session", "list_sessions"):
        assert "SendMessage" in tools[name].description
    modes = tools["start_session"].input_schema["properties"]["permission_mode"]["enum"]
    assert modes == ["default", "acceptEdits", "plan"]


async def test_start_session_resolves_a_repo_name_before_calling_the_daemon(
    server, fake_daemon: FakeDaemon, tmp_path: Path
) -> None:
    async with Client(server) as client:
        result = await client.call_tool(
            "start_session", {"repo": "keyforge", "prompt": "Run the tests.", "model": "sonnet"}
        )

    assert not result.is_error and '"s-1"' in _text(result)
    assert fake_daemon.calls == [
        (
            "start",
            {
                "repo": str((tmp_path / "Projects" / "KeyForge").resolve()),
                "prompt": "Run the tests.",
                "permission_mode": "default",
                "model": "sonnet",
            },
        )
    ]


async def test_failures_become_error_results_the_model_can_read(
    server, fake_daemon: FakeDaemon
) -> None:
    fake_daemon.error = DaemonRequestError("Session s-9 is working; wait until it's idle.")
    async with Client(server) as client:
        busy = await client.call_tool("send_to_session", {"id": "s-9", "prompt": "hi"})
        unknown = await client.call_tool("start_session", {"repo": "nope", "prompt": "hi"})

    assert busy.is_error and "wait until it's idle" in _text(busy)
    assert unknown.is_error and "No repo name matches 'nope'" in _text(unknown)


@pytest.mark.parametrize(("tool", "args"), OWNER_ANSWER_CALLS)
@pytest.mark.parametrize(
    ("role", "user_said"),
    [
        ("main", "  "),
        ("main", "x" * 201),
        # Only main's MCP server answers: managers' and plain sessions' are refused.
        ("manager", "yes"),
        (None, "yes"),
    ],
)
async def test_owner_answers_need_main_and_a_short_owner_quote(
    server,
    fake_daemon: FakeDaemon,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    tool: str,
    args: dict[str, Any],
    role: str | None,
    user_said: str,
) -> None:
    if role is None:
        monkeypatch.delenv("SIGNAL_AGENT_ROLE", raising=False)
    else:
        monkeypatch.setenv("SIGNAL_AGENT_ROLE", role)
    async with Client(server) as client:
        result = await client.call_tool(tool, {**args, "user_said": user_said})

    assert result.is_error and fake_daemon.calls == []
    # The refusal is logged for the audit too.
    [record] = [r for r in caplog.records if "-> refused:" in r.getMessage()]
    assert record.levelname == "WARNING"


@pytest.mark.parametrize(
    ("tool", "args", "sent"),
    [
        (*OWNER_ANSWER_CALLS[0], ("approve", {"id": "a-0123abcd", "allow": True})),
        (
            *OWNER_ANSWER_CALLS[1],
            ("answer_question", {"id": "q-0123abcd", "answers": {"Which?": "Red"}}),
        ),
        (*OWNER_ANSWER_CALLS[2], ("answer_question", {"id": "q-0123abcd", "skipped": True})),
    ],
)
async def test_mains_owner_answer_reaches_the_daemon_and_is_logged(
    server,
    fake_daemon: FakeDaemon,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    tool: str,
    args: dict[str, Any],
    sent: tuple[str, dict[str, Any]],
) -> None:
    monkeypatch.setenv("SIGNAL_AGENT_ROLE", "main")
    async with Client(server) as client:
        result = await client.call_tool(tool, {**args, "user_said": "red, please"})

    assert not result.is_error and fake_daemon.calls == [sent]
    [record] = [r for r in caplog.records if "user_said='red, please'" in r.getMessage()]
    assert record.levelname == "WARNING" and sent[0] in record.getMessage()


@pytest.mark.parametrize(
    ("role", "agent_id", "target", "sent_id"),
    [
        ("manager", "s-m1", "", "s-m1"),  # a manager reports for itself
        ("main", "s-main", "s-m2", "s-m2"),  # main may name a manager
        ("manager", "s-m1", "s-m2", None),  # nobody else may
        (None, "", "", None),  # a plain session has no progress
    ],
)
async def test_report_progress_is_for_the_calling_agent_unless_main_names_one(
    server,
    fake_daemon: FakeDaemon,
    monkeypatch: pytest.MonkeyPatch,
    role: str | None,
    agent_id: str,
    target: str,
    sent_id: str | None,
) -> None:
    monkeypatch.setenv("SIGNAL_AGENT_ROLE", role or "none")
    monkeypatch.setenv("SIGNAL_AGENT_ID", agent_id)
    async with Client(server) as client:
        result = await client.call_tool("report_progress", {"pct": 30, "next": "x", "id": target})

    if sent_id is None:
        assert result.is_error and fake_daemon.calls == []
    else:
        assert fake_daemon.calls == [("report_progress", {"id": sent_id, "pct": 30, "next": "x"})]


async def test_report_progress_refuses_a_flag_it_does_not_have(
    server, fake_daemon: FakeDaemon, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SIGNAL_AGENT_ROLE", "manager")
    monkeypatch.setenv("SIGNAL_AGENT_ID", "s-m1")
    async with Client(server) as client:
        result = await client.call_tool("report_progress", {"pct": 30, "needs_alex": True})

    assert result.is_error and "needs_owner" in _text(result)
    assert fake_daemon.calls == []


@pytest.mark.parametrize(
    ("role", "agent_id", "tool", "args", "sent"),
    [
        # A wait is always the caller's own, whatever the model passes.
        ("manager", "s-m1", "wait_for", {"what": "CI", "in_minutes": 5},
         ("add_wait", {"agent": "s-m1", "what": "CI", "in_minutes": 5})),
        ("manager", "s-m1", "cancel_wait", {"wait_id": "w-0123abcd"},
         ("cancel_wait", {"id": "w-0123abcd", "agent": "s-m1"})),
        # Main may cancel any agent's wait.
        ("main", "s-main", "cancel_wait", {"wait_id": "w-0123abcd"},
         ("cancel_wait", {"id": "w-0123abcd"})),
        # A session the daemon doesn't run has no waits.
        (None, "", "wait_for", {"what": "CI", "in_minutes": 5}, None),
        (None, "", "cancel_wait", {"wait_id": "w-0123abcd"}, None),
    ],
)  # fmt: skip
async def test_wait_tools_act_for_the_calling_agent(
    server,
    fake_daemon: FakeDaemon,
    monkeypatch: pytest.MonkeyPatch,
    role: str | None,
    agent_id: str,
    tool: str,
    args: dict[str, Any],
    sent: tuple[str, dict[str, Any]] | None,
) -> None:
    monkeypatch.setenv("SIGNAL_AGENT_ROLE", role or "none")
    monkeypatch.setenv("SIGNAL_AGENT_ID", agent_id)
    async with Client(server) as client:
        result = await client.call_tool(tool, args)

    assert fake_daemon.calls == ([sent] if sent else [])
    assert result.is_error is (sent is None)


async def test_create_manager_passes_the_size_and_preference_on(
    server, fake_daemon: FakeDaemon
) -> None:
    async with Client(server) as client:
        asked = {"repo": "KeyForge", "prompt": "a"}
        await client.call_tool("create_manager", asked)
        await client.call_tool("create_manager", {**asked, "size": "small", "prefer": "local"})

    plain, sized = (args for _, args in fake_daemon.calls)
    assert not {"size", "prefer", "why"} & set(plain)
    assert (sized["size"], sized["prefer"]) == ("small", "local")


async def test_list_tree_marks_a_named_manager_as_the_owners_own(
    server, fake_daemon: FakeDaemon
) -> None:
    fake_daemon.reply = {
        "main": {"id": "m-0"},
        "managers": [
            {"id": "a-1", "name": "Mine", "named": "Mine"},
            {"id": "a-2", "name": "Ordinary", "named": None},
        ],
    }
    async with Client(server) as client:
        tree = json.loads(_text(await client.call_tool("list_tree", {})))
        fake_daemon.reply = {"id": "a-1", "named": "Mine", "state": "idle"}
        status = json.loads(_text(await client.call_tool("session_status", {"id": "a-1"})))

    named, ordinary = tree["managers"]
    assert named["owners_own"] is True
    assert "owners_own" not in ordinary
    assert status["owners_own"] is True
