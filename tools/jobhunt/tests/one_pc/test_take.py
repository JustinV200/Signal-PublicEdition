"""`runner take`: what it refuses and what it asks."""

import json

import pytest

from jobhunt_tool.cli.main import main
from jobhunt_tool.errors import Refused
from jobhunt_tool.one_pc import claim, take


def _fleet(repo, name, data):
    path = repo / "tools" / "fleet" / ".state" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


@pytest.mark.parametrize(
    ("arrival", "flag", "typed", "refusal"),
    [
        ("placed", False, claim.SENTENCE, None),
        ("done", False, claim.SENTENCE, None),
        ("placed", False, "yes", "didn't type"),
        ("done", True, "yes", "didn't type"),
        ("copying", True, "yes", "isn't finished"),
        (None, False, claim.SENTENCE, "--no-other-pc"),
        (None, True, "yes", "didn't type"),
        (None, True, claim.SENTENCE, None),
    ],
)
def test_take_asks_what_the_move_calls_for(tmp_path, monkeypatch, arrival, flag, typed, refusal):
    monkeypatch.setattr(claim, "machine_id", lambda: "me")
    state = tmp_path / "state"
    if arrival:
        _fleet(tmp_path, "arrival.json", {"phase": arrival})
    if refusal:
        with pytest.raises(Refused, match=refusal):
            take(tmp_path, state, flag, lambda _p: typed, "linux")
        assert not (state / "runner.json").exists()
    else:
        take(tmp_path, state, flag, lambda _p: typed, "linux")
        assert json.loads((state / "runner.json").read_text()) == {"v": 1, "machine": "me"}


@pytest.mark.parametrize(("other", "named"), [("oldpc", "from oldpc to this PC"), (None, None)])
def test_after_a_move_the_question_names_the_old_pc(tmp_path, monkeypatch, other, named):
    monkeypatch.setattr(claim, "machine_id", lambda: "me")
    _fleet(tmp_path, "arrival.json", {"phase": "done", **({"peer_name": other} if other else {})})
    asked = []

    take(tmp_path, tmp_path / "state", False, lambda p: asked.append(p) or claim.SENTENCE, "linux")

    assert (named or "A move to this PC finished") in asked[0]
    assert claim.SENTENCE in asked[0]


def test_take_is_refused_when_a_move_starts_while_it_asks(tmp_path, monkeypatch):
    monkeypatch.setattr(claim, "machine_id", lambda: "me")

    def ask(_prompt):
        _fleet(tmp_path, "away.json", {"other": "newpc"})
        return claim.SENTENCE

    with pytest.raises(Refused, match="newpc"):
        take(tmp_path, tmp_path / "state", True, ask, "linux")
    assert not (tmp_path / "state" / "runner.json").exists()


@pytest.mark.parametrize(("agent", "is_tty"), [("agent-1", True), (None, False)])
def test_take_is_only_for_the_owner_at_a_terminal(tmp_paths, monkeypatch, capsys, agent, is_tty):
    monkeypatch.setattr("sys.stdin.isatty", lambda: is_tty)
    if agent:
        monkeypatch.setenv("SIGNAL_AGENT_ID", agent)
    else:
        monkeypatch.delenv("SIGNAL_AGENT_ID", raising=False)
    monkeypatch.setattr("builtins.input", lambda _p: claim.SENTENCE)
    before = (tmp_paths / "state" / "runner.json").exists()

    assert main(["runner", "take", "--no-other-pc"]) == 1
    assert "own terminal" in capsys.readouterr().err
    assert (tmp_paths / "state" / "runner.json").exists() is before
