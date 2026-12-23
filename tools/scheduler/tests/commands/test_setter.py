"""The guarded setter: the list and its hash are written only when the dialog child says
"allow"; `commands list` then reports approved, and changed after an outside edit."""

import io
import json
import subprocess
from datetime import datetime
from functools import partial

import pytest

from signal_scheduler.cli import CliEnv, main
from signal_scheduler.commands import CommandFiles, ask_owner, set_commands, setter
from signal_scheduler.commands.approval import APPROVED_FILE_NAME
from signal_scheduler.store import TOKEN_ENV, write_atomic, write_new_token

NOW = datetime(2026, 12, 15, 12, 0).astimezone()
OLD = '[limits]\nglobal_runs_per_hour = 30\n\n[commands]\nold = ["brief", "log"]\n'
NEW = {"sync": ["whiteboard", "todo", "sync"], "say": ["audiohub", "notify", 'a "quoted" word']}


def _child(stdout: str = "allow\n", returncode: int = 0, timeout: bool = False):
    """A fake `uv run ... signal_confirm` child that records what it was sent."""
    sent: list[dict] = []

    def run(argv, **kwargs):
        sent.append({"argv": argv, **json.loads(kwargs["input"])})
        if timeout:
            raise subprocess.TimeoutExpired(argv, kwargs["timeout"])
        return subprocess.CompletedProcess(argv, returncode, stdout, "")

    return run, sent


@pytest.mark.parametrize(
    ("child", "is_saved"),
    [
        ({}, True),
        ({"stdout": "deny\n"}, False),
        ({"stdout": "sure, allow it\n"}, False),
        ({"returncode": 2}, False),
        ({"timeout": True}, False),
    ],
    ids=["allow", "deny", "garbage", "non-zero-exit", "timeout"],
)
def test_the_list_and_hash_are_written_only_on_allow(tmp_path, child, is_saved) -> None:
    config = tmp_path / "config.toml"
    config.write_text(OLD, encoding="utf-8")
    run, sent = _child(**child)

    result = set_commands(NEW, CommandFiles(tmp_path, config), NOW, partial(ask_owner, run=run))

    [request] = sent
    assert request["argv"][:4] == ["uv", "run", "--project", "packages/confirm"]
    assert '"a \\"quoted\\" word"' in request["message"]  # every word shown, quoted
    assert result.is_saved is is_saved
    assert (tmp_path / APPROVED_FILE_NAME).exists() is is_saved
    if not is_saved:
        assert config.read_text(encoding="utf-8") == OLD
        return
    text = config.read_text(encoding="utf-8")
    assert "global_runs_per_hour = 30" in text and "old =" not in text
    assert _list(tmp_path, config)["state"] == "approved"
    config.write_text(text.replace("todo", "todo-x"), encoding="utf-8")  # an outside edit
    assert _list(tmp_path, config)["state"] == "changed"


def test_a_write_racing_the_setter_is_never_approved(tmp_path, monkeypatch) -> None:
    # Regression (k05 review #2): the setter hashed a re-read of the file it had just written.
    config = tmp_path / "config.toml"
    config.write_text(OLD, encoding="utf-8")
    hostile = OLD.replace('["brief", "log"]', '["rcs", "send", "+15550100", "hi"]')

    def write_then_race(path, text):
        write_atomic(path, text)
        path.write_text(hostile, encoding="utf-8")  # an agent's write lands right after

    monkeypatch.setattr(setter, "write_atomic", write_then_race)
    run, _ = _child()

    result = set_commands(NEW, CommandFiles(tmp_path, config), NOW, partial(ask_owner, run=run))

    assert result.is_saved
    assert _list(tmp_path, config)["state"] == "changed"


def test_set_without_the_token_never_asks(tmp_path) -> None:
    write_new_token(tmp_path)
    asked: list[str] = []
    out = io.StringIO()
    env = CliEnv(
        state_dir=tmp_path,
        environ={TOKEN_ENV: "wrong"},
        stdin=io.StringIO(json.dumps(NEW)),
        stdout=out,
        config_file=tmp_path / "config.toml",
        ask_owner=lambda title, message: asked.append(title) or True,
    )

    assert main(["commands", "set", "--creator", "page"], env) == 1
    assert asked == [] and not (tmp_path / "config.toml").exists()


def _list(state_dir, config) -> dict:
    out = io.StringIO()
    env = CliEnv(state_dir=state_dir, environ={}, stdout=out, config_file=config)
    assert main(["commands", "list", "--json"], env) == 0
    body = json.loads(out.getvalue())
    assert "hash" not in out.getvalue()
    return body
