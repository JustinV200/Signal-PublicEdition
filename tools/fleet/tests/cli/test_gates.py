"""What the commands refuse, and what `migrate --check` leaves untouched."""

import os
import socket
import subprocess

import pytest
from support.guard import RealCall

from signal_fleet.cli import new_side, old_side, undo
from signal_fleet.cli.main import build_parser, run_command
from signal_fleet.errors import Refused
from signal_fleet.move import OATH

OWNER_COMMANDS = ["migrate", "cancel", "take-back", "finish-alone", "checklist"]


def fleet(side, *argv: str) -> int:
    return run_command(side.ctx, build_parser().parse_args(argv))


@pytest.mark.parametrize("command", OWNER_COMMANDS)
def test_managed_session_is_refused(pair, command):
    pair.old.ctx.env = {"SIGNAL_AGENT_ID": "a1"}
    with pytest.raises(Refused, match="your own terminal"):
        fleet(pair.old, command)
    assert not pair.old.ctx.paths.state.exists()


def test_without_a_terminal_it_is_refused(pair):
    pair.old.ctx.is_terminal = lambda: False
    with pytest.raises(Refused, match="terminal"):
        fleet(pair.old, "cancel")


def files_of(root):
    return {
        path: (path.read_bytes(), path.stat().st_mtime_ns)
        for path in root.rglob("*")
        if path.is_file()
    }


def test_check_changes_nothing(pair, tmp_path):
    before = files_of(tmp_path)
    assert fleet(pair.old, "migrate", "--check") == 0
    assert files_of(tmp_path) == before
    assert not pair.old.programs.calls  # no task, unit or process was touched
    said = pair.old.text
    assert "Couldn't check" not in said, said
    assert "Unrelated" in said and "rooms" in said
    assert "made-up" not in said


def test_status_says_one_next_command(pair):
    assert fleet(pair.old, "status") == 0
    assert "No move is under way" in pair.old.text


def test_sources_shape_change_stops_before_the_switch_off(pair):
    pair.old.programs.sources_text = '{"v": 2}'
    thread = pair.start_new(new_side.migrate_new)
    with pytest.raises(Refused, match="backup sources"):
        old_side.migrate_old(pair.old.ctx)
    assert not pair.old.programs.calls
    assert not pair.old.ctx.paths.away.exists()
    assert not pair.old.ctx.paths.departure.exists()
    assert thread.is_alive()  # still waiting for a move


@pytest.mark.parametrize(
    "name, sentence", [("gamma", OATH), ("beta", "it will never run again"), ("", "")]
)
def test_overrides_need_the_name_and_the_sentence(pair, name, sentence):
    pair.old.answers["Hand over now"] = "no"
    pair.start_new(new_side.migrate_new)
    old_side.migrate_old(pair.old.ctx)
    pair.old.answers["Type the other PC's name"] = name
    pair.old.answers["Type exactly"] = sentence
    with pytest.raises(Refused, match="type the name beta"):
        undo.take_back_here(pair.old.ctx)
    assert pair.old.ctx.paths.departure.exists()
    pair.old.answers["Type the other PC's name"] = "beta"
    pair.old.answers["Type exactly"] = OATH
    undo.take_back_here(pair.old.ctx)
    assert "is your Signal again" in pair.old.text
    assert not pair.old.ctx.paths.departure.exists()
    assert (pair.old.pc.root / "tools/rooms/.state/restore-hold.json").is_file()


@pytest.mark.parametrize(
    "call",
    [
        lambda: subprocess.Popen(["schtasks", "/query"]),
        lambda: subprocess.run(["systemctl", "--user", "stop", "signal-rooms"], check=False),
        lambda: subprocess.Popen("git status", shell=True),
        lambda: os.system("taskkill /PID 1"),
        lambda: os.kill(1, 9),
        lambda: socket.create_connection(("127.0.0.1", 8766), timeout=1),
    ],
)
def test_the_guard_refuses_the_live_system(call, real_calls):
    with pytest.raises(RealCall):
        call()
    real_calls.clear()
