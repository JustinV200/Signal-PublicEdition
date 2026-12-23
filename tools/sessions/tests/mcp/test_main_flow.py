"""Main's MCP tools end to end (m1-d06b): a real daemon over a fake SDK, driven through mcp.Client.

Main creates a manager in a worktree, messages it, sees the reply on the
event stream, then relays the owner's Allow for the manager's tool call; and
main relays the owner's answer to a manager's question (m2-d02).
"""

import asyncio
import json
from pathlib import Path

import pytest
from mcp import Client
from support.approval_daemon import HOST, WAIT_S, ApprovalDaemon
from support.ask_recordings import recorded_ask
from support.fakes import FakeClient, reply_with_echo
from support.git_repos import git, isolate_git, make_repo

from claude_sessions.config import Settings
from claude_sessions.ipc import DaemonEndpoint, subscribe
from claude_sessions.mcp import build_server
from claude_sessions.tokens import read_token

pytestmark = pytest.mark.asyncio


class MainFlowDaemon(ApprovalDaemon):
    """Its managers ask for approval only on prompts mentioning "push"; others echo."""

    async def _ask_once(self, client: FakeClient, prompt: str) -> None:
        if "push" in prompt:
            await super()._ask_once(client, prompt)
        else:
            await reply_with_echo(client, prompt)


async def _next_event(stream, kind: str, **fields: str) -> dict:
    """The stream's next event of this kind whose fields match."""
    async with asyncio.timeout(WAIT_S):
        async for event in stream:
            if event["type"] == kind and all(event.get(k) == v for k, v in fields.items()):
                return event
    pytest.fail(f"stream ended before a {kind} event")


async def _call(client: Client, tool: str, **args) -> dict:
    result = await client.call_tool(tool, args)
    text = "".join(block.text for block in result.content)
    assert not result.is_error, text
    return json.loads(text)


async def test_main_creates_messages_and_relays_an_approval_for_a_manager(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    isolate_git(monkeypatch, tmp_path)
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "no-claude"))
    monkeypatch.setenv("SIGNAL_AGENT_ROLE", "main")  # As the daemon launches main's CLI.
    make_repo(tmp_path, "Proj")
    daemon = MainFlowDaemon(tmp_path)
    daemon.is_dialog_held = True  # The owner answers in the chat, not the PC dialog.
    await daemon.start()
    endpoint = DaemonEndpoint(HOST, daemon.server.port, read_token(tmp_path / ".state" / "token"))
    server = build_server(
        Settings(repo_roots=(tmp_path,), max_depth=2), lambda op, args: daemon.call(op, **args)
    )
    stream = subscribe(endpoint, "console")
    try:
        await anext(stream)  # The snapshot: the stream is connected before anything happens.
        async with Client(server) as client:
            manager = await _call(client, "create_manager", repo="proj", prompt="start", name="job")
            tree = await _call(client, "list_tree")
            sent = await _call(client, "message_agent", id=manager["id"], prompt="hello")
            reply = await _next_event(stream, "message", turn_id=sent["turn_id"])
            await _call(client, "message_agent", id=manager["id"], prompt="push it")
            approval = await _next_event(stream, "approval", agent=manager["id"])
            answered = await _call(
                client,
                "answer_approval",
                approval_id=approval["id"],
                allow=True,
                user_said="yes, let it push",
            )
            decision = await daemon.next_decision()
    finally:
        await stream.aclose()
        await daemon.close()

    # A manager on its own branch in its own worktree, listed in the tree.
    assert git(Path(manager["worktree"]), "branch", "--show-current") == manager["branch"]
    assert [m["id"] for m in tree["managers"]] == [manager["id"]]
    assert (reply["agent"], reply["text"]) == (manager["id"], "echo: hello")
    assert answered == {"id": approval["id"], "answered": True}
    assert decision.behavior == "allow"


async def test_main_answers_a_managers_question_from_the_owners_reply(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SIGNAL_AGENT_ROLE", "main")
    ask_input, recorded = recorded_ask("ask_answered")
    daemon = MainFlowDaemon(tmp_path)
    daemon.question_input = ask_input
    await daemon.start()
    server = build_server(
        Settings(repo_roots=(tmp_path,), max_depth=2), lambda op, args: daemon.call(op, **args)
    )
    daemon.is_dialog_held = True  # The owner answers main by text, not in the PC dialog.
    try:
        await daemon.call("start", repo=str(daemon.repo), prompt="push it")
        question = await daemon.next_question()
        async with Client(server) as client:
            answered = await _call(
                client,
                "answer_question",
                question_id=question["id"],
                answers=recorded["answers"],
                user_said="red and blue, and green for the shape",
            )
        decision = await daemon.next_decision()
    finally:
        await daemon.close()

    assert answered == {"id": question["id"], "answered": True}
    assert decision.updated_input == recorded
    await asyncio.wait_for(daemon.dialog_closed.wait(), WAIT_S)  # Main's answer closed it.
