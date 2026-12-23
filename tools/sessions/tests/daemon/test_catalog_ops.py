"""The commands and set_model ops over IPC: unsupported session commands, and a model switch."""

import json
import subprocess
import sys
from pathlib import Path

import pytest
from support.fakes import UNKNOWN_MODEL
from support.local_kinds import LmStudio
from support.openai_server import StandIn

from claude_sessions.agents import NOT_INSTALLED_WORDS
from claude_sessions.ipc import DaemonRequestError
from claude_sessions.models import Source, catalog

pytestmark = pytest.mark.asyncio


async def test_an_adapter_without_context_lists_it_unsupported(
    fake_adapter_daemon, repo: Path
) -> None:
    main = await fake_adapter_daemon.call("ensure_main", repo=str(repo))

    reply = await fake_adapter_daemon.call("commands", agent=main["id"])

    rows = {row["name"]: row for row in reply["commands"]}
    assert (rows["context"]["kind"], rows["context"]["supported"]) == ("session", False)
    assert "/context" in rows["context"]["reason"]
    assert rows["clear"]["supported"]


async def test_list_models_answers_with_a_dead_local_server(
    fake_adapter_daemon, model_settings: Path
) -> None:
    model_settings.write_text(
        '{"version": 1, "local": {"base_url": "http://127.0.0.1:1"}}', encoding="utf-8"
    )

    reply = await fake_adapter_daemon.call("list_models")

    rows = {row["source"]: row for row in reply["sources"]}
    # This daemon has no local adapter, which outlasts what the server says.
    assert rows["local"]["problem"] == NOT_INSTALLED_WORDS[Source.LOCAL]
    assert rows["claude"]["is_installed"] and rows["claude"]["models"]


async def test_an_install_that_has_not_synced_loses_only_list_models(
    fake_adapter_daemon, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Every op module still loads in a fresh process (the MCP server does just this).
    script = (
        "import sys; sys.modules['signal_modelchoice'] = None; "
        "from claude_sessions.ipc.ops.registry import op_registry; "
        "assert 'list_models' in op_registry()"
    )
    result = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    monkeypatch.setitem(sys.modules, "signal_modelchoice", None)

    with pytest.raises(DaemonRequestError, match="Run `uv sync` for tools/sessions"):
        await fake_adapter_daemon.call("list_models")


async def test_set_model_switches_main_and_the_record_keeps_it(daemon, repo: Path) -> None:
    main = await daemon.call("ensure_main", repo=str(repo))
    await daemon.wait_for_state(main["id"], "idle")

    await daemon.call("set_model", agent=main["id"], model="sonnet")
    # An unknown model is refused and changes nothing (s01 item 6).
    with pytest.raises(DaemonRequestError, match="not found"):
        await daemon.call("set_model", agent=main["id"], model=UNKNOWN_MODEL)

    tree = await daemon.call("tree")
    assert tree["main"]["model"] == "sonnet"
    assert daemon.factory.clients[0].models == ["sonnet"]
    saved = json.loads(daemon.records_file.read_text(encoding="utf-8"))
    assert [record["model"] for record in saved["agents"]] == ["sonnet"]


async def test_set_model_refuses_a_stopped_agent_and_keeps_its_model(daemon, repo: Path) -> None:
    main = await daemon.call("ensure_main", repo=str(repo))
    await daemon.wait_for_state(main["id"], "idle")
    await daemon.call("stop", id=main["id"])

    # Only the live agent can check the name, so nothing unchecked is stored (d01 review).
    with pytest.raises(DaemonRequestError, match="isn't running"):
        await daemon.call("set_model", agent=main["id"], model=UNKNOWN_MODEL)

    assert (await daemon.call("tree"))["main"]["model"] is None


async def test_check_url_reply_shape(fake_adapter_daemon) -> None:
    with StandIn(["a", "b"], kind=LmStudio()) as server:
        answers = await fake_adapter_daemon.call("list_models", check_url=server.url)
    silent = await fake_adapter_daemon.call("list_models", check_url="http://127.0.0.1:1")
    off_pc = await fake_adapter_daemon.call("list_models", check_url="http://10.0.0.1:1234")
    no_port = await fake_adapter_daemon.call("list_models", check_url="http://127.0.0.1")

    assert answers == {
        "check": {
            "state": "answers",
            "words": "LM Studio answers there with 2 models.",
            "server": "lm_studio",
            "count": 2,
        }
    }
    assert (silent["check"]["state"], silent["check"]["words"]) == (
        "silent",
        "Nothing answers at 127.0.0.1:1.",
    )
    assert off_pc["check"]["state"] == no_port["check"]["state"] == "refused"


async def test_check_url_leaves_the_cache_alone(fake_adapter_daemon, model_settings: Path) -> None:
    catalog._seen.clear()
    with StandIn(["m"]) as server:
        model_settings.write_text(
            json.dumps({"version": 1, "local": {"base_url": server.url}}), encoding="utf-8"
        )
        await fake_adapter_daemon.call("list_models")
        seen = dict(catalog._seen)
        await fake_adapter_daemon.call("list_models", check_url=server.url)
        assert catalog._seen == seen

        asked = len(server.requests)
        await fake_adapter_daemon.call("list_models")
        assert len(server.requests) == asked
        server.models.append("later")
        fresh = await fake_adapter_daemon.call("list_models", fresh=True)

    local = next(row for row in fresh["sources"] if row["source"] == "local")
    assert [model["ref"] for model in local["models"]] == ["local/m", "local/later"]
