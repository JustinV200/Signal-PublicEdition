"""The daemons a client starts by itself: stopped their own way, and part of the proof."""

import json
import socket
import threading
from contextlib import contextmanager

import pytest
from support.fake_machine import FakePc, make_paths

from signal_fleet.errors import StillRunning
from signal_fleet.machine import Machine, on_demand, proof
from signal_fleet.machine.windows_tasks import WindowsSwitches
from signal_fleet.move import WasOn
from signal_fleet.proc import Done

from .test_proof import proof_over


@contextmanager
def daemon():
    """A stand-in on a spare port: its port, what it was sent, and how to end it."""
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen()
    port, lines, stopped = listener.getsockname()[1], [], threading.Event()

    def serve():
        while not stopped.is_set():
            try:
                connection, _ = listener.accept()
            except OSError:
                return
            with connection:
                connection.settimeout(1)
                line = connection.recv(1024)
                if line:
                    lines.append(json.loads(line))
                    connection.sendall(b'{"ok": true}\n')
                    stopped.set()
        listener.close()

    def end():
        stopped.set()
        listener.close()

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    try:
        yield port, lines, end
    finally:
        end()
        thread.join(timeout=5)


def write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)


@pytest.mark.parametrize("stops", [True, False])
def test_turn_off_stops_what_no_task_holds(tmp_path, stops):
    pc = FakePc(make_paths(tmp_path))
    tools = pc.paths.repo_root / "tools"
    state = tools / "sleepmode" / ".state" / "state.json"
    write(state, '{"is_asleep": true}')
    ran = []
    with daemon() as (board_port, _, end_board), daemon() as (hub_port, heard, _):
        write(tools / "whiteboard" / ".state" / "daemon.json", json.dumps({"port": board_port}))
        write(tools / "audiohub" / ".cache" / "ipc-token", "secret")
        write(tools / "audiohub" / "audiohub.toml", f"[ipc]\nport = {hub_port}\n")

        def run(argv, **options):
            if argv[0] != "uv":
                return pc.run(argv, **options)
            ran.append(argv[-2:])
            if stops and argv[-1] == "wake":
                state.write_text('{"is_asleep": false}')
            if stops and argv[-1] == "stop":
                end_board()
            return Done(0, b"", "")

        machine = Machine(
            pc.paths, job_limit_s=0, switches=WindowsSwitches(pc.paths, pc.run), run=run, ports=()
        )
        if stops:
            machine.turn_off()
            assert on_demand.running(pc.paths) == []
            # Nothing starts these again by itself, so the end of a cancel says how.
            words = " | ".join(machine.turn_on(WasOn((), (), False, {})))
            for start in ("sleepmode sleep", "whiteboard serve", "Start voice"):
                assert start in words
            assert machine.turn_on(WasOn((), (), False, {})) == []  # said once
        else:
            on_demand.stop(pc.paths, run)
            with pytest.raises(StillRunning) as left:
                proof_over(pc).__enter__()
            assert "sleep mode" in str(left.value)
            assert "whiteboard" in str(left.value)
        assert ran == [["sleepmode", "wake"], ["whiteboard", "stop"]]
        assert heard == [{"token": "secret", "command": "shutdown"}]


def test_nothing_is_asked_of_what_is_down(tmp_path):
    pc = FakePc(make_paths(tmp_path))
    write(
        pc.paths.repo_root / "tools" / "sleepmode" / ".state" / "state.json", '{"is_asleep":false}'
    )

    on_demand.stop(pc.paths, pc.run)

    assert pc.calls == []
    with proof.Proof(pc.paths, WindowsSwitches(pc.paths, pc.run), ()):
        pass
